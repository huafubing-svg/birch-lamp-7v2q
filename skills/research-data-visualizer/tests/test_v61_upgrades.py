#!/usr/bin/env python3
"""v6.1.0 regression & feature tests for research-data-visualizer:
1) Zero Matplotlib PendingDeprecationWarning on heatmap cmap bad-value handling.
2) SQLite numeric group_order equivalence ("1" <-> "1.0") + low-cardinality integer
   group-code detection in init (class / cultivar).
3) Strictly advisory post-render 2px PNG edge-ink clipping audit + auto-pad retry
   recorded in validation.json (edge_clip_warning) without blocking/demoting status.
4) Explicit error-bar definitions (SD/SE/95% CI/IQR) & per-group exact n in both
   figure-captions.md and figure-descriptions.md while preserving zero-value categories.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import json
import pathlib
import sqlite3
import subprocess
import tempfile
import unittest
import warnings

SKILL_DIR = pathlib.Path(__file__).resolve().parents[1]
ENGINE = SKILL_DIR / "scripts" / "viz_engine.py"
sys.path.insert(0, str(SKILL_DIR / "scripts"))
import viz_engine as ve


class TestVizV61Upgrades(unittest.TestCase):
    def test_no_matplotlib_pending_deprecation_warning_on_heatmap(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out = pathlib.Path(td)
            rows = [
                {"a": 1.0, "b": 2.0, "c": 5.0},
                {"a": 2.0, "b": 4.1, "c": 5.0},
                {"a": 3.0, "b": 5.9, "c": 5.0},
                {"a": 4.0, "b": 8.2, "c": 5.0},
            ]
            chart = {
                "chart_id": "HM_WARN",
                "basename": "hm_warn",
                "chart_type": "heatmap_corr",
                "columns": ["a", "b", "c"],
                "title": "Correlation Matrix with Constant Column",
                "x_label": "Features",
                "y_label": "Features",
                "error_bar_definition": "none",
            }
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                res = ve._render_chart(chart, rows, out)
            self.assertTrue(res["exported"], res)
            dep_warns = [
                w for w in caught
                if issubclass(w.category, (PendingDeprecationWarning, DeprecationWarning))
                and "set_bad" in str(w.message)
            ]
            self.assertEqual(dep_warns, [], [str(w.message) for w in dep_warns])

    def test_sqlite_numeric_group_order_equivalence_and_int_group_init(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            inp, work, out = root / "in", root / "work", root / "out"
            inp.mkdir()
            db_p = inp / "wine.sqlite"
            con = sqlite3.connect(str(db_p))
            try:
                con.execute("CREATE TABLE wine (cultivar REAL, alcohol REAL, proline REAL)")
                for g in (1.0, 2.0, 3.0):
                    for i in range(6):
                        con.execute(
                            "INSERT INTO wine VALUES (?, ?, ?)",
                            (g, 11.5 + g * 0.8 + i * 0.1, 400.0 + g * 220.0 + i * 15.0),
                        )
                con.execute("CREATE TABLE paired_exp (subj TEXT, stage REAL, val REAL)")
                for i in range(1, 7):
                    con.execute("INSERT INTO paired_exp VALUES (?, ?, ?)", (f"S{i}", 0.0, 10.0 + i))
                    con.execute("INSERT INTO paired_exp VALUES (?, ?, ?)", (f"S{i}", 1.0, 14.5 + i))
                con.commit()
            finally:
                con.close()
            (inp / "case.json").write_text(json.dumps({"case_id": "V61_SQLITE_GRP"}), encoding="utf-8")

            r1 = subprocess.run(
                [sys.executable, "-B", str(ENGINE), "init", "--case", str(inp / "case.json"),
                 "--input", str(inp), "--work", str(work), "--output", str(out)],
                capture_output=True, text=True,
            )
            self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
            prof = json.loads((work / "data-profile.json").read_text(encoding="utf-8"))
            wine_p = next(p for p in prof["profiles"] if p["table_name"] == "wine")
            self.assertIn("cultivar", wine_p["roles"]["group_cols"])
            cult_col = next(c for c in wine_p["columns"] if c["column"] == "cultivar")
            self.assertTrue(cult_col["is_int_group_code"])

            spec = {
                "case_id": "V61_SQLITE_GRP",
                "status": "answered",
                "executive_summary": "SQLite numeric group order equivalence verification.",
                "cleaning_rules": [{"rule_id": "V1", "policy": "Retain all rows."}],
                "charts": [
                    {
                        "chart_id": "F1", "basename": "wine_bar", "chart_type": "bar_with_error",
                        "source_rel": "wine.sqlite", "table_name": "wine", "reported_n": 18,
                        "x_col": "cultivar", "y_col": "proline", "group_order": ["3", "1", "2"],
                        "error_bar_definition": "ci95", "truncated_baseline": False, "colorblind_safe_palette": True,
                        "title": "Proline by Cultivar", "x_label": "Cultivar", "y_label": "Proline (mg/L)",
                        "figure_caption": "Cultivars ordered 3, 1, 2 despite SQLite REAL storage (1.0, 2.0, 3.0).",
                    },
                    {
                        "chart_id": "F2", "basename": "wine_scatter", "chart_type": "scatter",
                        "source_rel": "wine.sqlite", "table_name": "wine", "reported_n": 18,
                        "x_col": "alcohol", "y_col": "proline", "group_col": "cultivar", "group_order": [2, 3, 1],
                        "error_bar_definition": "none", "colorblind_safe_palette": True,
                        "title": "Proline vs Alcohol", "x_label": "Alcohol (%)", "y_label": "Proline (mg/L)",
                        "figure_caption": "Scatter stratified by integer cultivar codes.",
                    },
                    {
                        "chart_id": "F3", "basename": "paired_num", "chart_type": "paired",
                        "source_rel": "wine.sqlite", "table_name": "paired_exp", "reported_n": 12,
                        "pair_id": "subj", "x_col": "stage", "y_col": "val", "group_order": ["0", "1"],
                        "error_bar_definition": "none", "colorblind_safe_palette": True,
                        "title": "Pre vs Post Response", "x_label": "Stage", "y_label": "Value (u)",
                        "figure_caption": "Paired trajectories matching 0/1 to SQLite 0.0/1.0.",
                    },
                ],
            }
            sp = work / "spec.json"
            sp.write_text(json.dumps(spec, indent=2), encoding="utf-8")
            r2 = subprocess.run(
                [sys.executable, "-B", str(ENGINE), "build", "--spec", str(sp), "--case", str(inp / "case.json"),
                 "--input", str(inp), "--index", str(work / "material-index.json"), "--work", str(work), "--output", str(out), "--strict"],
                capture_output=True, text=True,
            )
            self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
            aud = json.loads((out / "data-provenance-audit.json").read_text(encoding="utf-8"))
            f1 = next(c for c in aud["chart_audits"] if c["chart_id"] == "F1")
            f2 = next(c for c in aud["chart_audits"] if c["chart_id"] == "F2")
            f3 = next(c for c in aud["chart_audits"] if c["chart_id"] == "F3")
            self.assertEqual([d["group"] for d in f1["export_result"]["plot_data"]], ["3.0", "1.0", "2.0"])
            self.assertEqual([d["group"] for d in f2["export_result"]["plot_data"]], ["2.0", "3.0", "1.0"])
            self.assertEqual(f3["export_result"]["paired_summary"]["n_pairs"], 6)
            repro = subprocess.run([sys.executable, "-B", str(out / "plot_repro.py"), str(inp), str(root / "repro")], capture_output=True, text=True)
            self.assertEqual(repro.returncode, 0, repro.stdout + repro.stderr)

    def test_advisory_png_edge_clip_audit_and_captions_with_zero_group(self) -> None:
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow required for PNG edge-clip test")

        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            # Unit check for _audit_png_edge_clip
            clean_p, clip_p = root / "clean.png", root / "clip.png"
            Image.new("RGB", (60, 40), "white").save(clean_p)
            im_c = Image.new("RGB", (60, 40), "white")
            for x in range(10, 20):
                im_c.putpixel((x, 0), (20, 30, 40))
            im_c.save(clip_p)
            self.assertFalse(ve._audit_png_edge_clip(clean_p)["clipped"])
            c_res = ve._audit_png_edge_clip(clip_p)
            self.assertTrue(c_res["clipped"])
            self.assertIn("top", c_res["edges"])

            # End-to-end check: explicit error-bar defs + per-group n + zero-value category preserved + advisory edge_clip_warning
            inp, work, out = root / "in", root / "work", root / "out"
            inp.mkdir()
            rows = ["grp,day,val"]
            for d in (1, 2):
                for _ in range(4):
                    rows.append(f"ZeroCtrl,{d},0.0")
                for k in range(5):
                    rows.append(f"Treated,{d},{6.0 + d * 2.0 + k * 0.5}")
            (inp / "exp.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
            (inp / "case.json").write_text(json.dumps({"case_id": "V61_CAP_CLIP"}), encoding="utf-8")

            r1 = subprocess.run(
                [sys.executable, "-B", str(ENGINE), "init", "--case", str(inp / "case.json"),
                 "--input", str(inp), "--work", str(work), "--output", str(out)],
                capture_output=True, text=True,
            )
            self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
            spec = {
                "case_id": "V61_CAP_CLIP",
                "status": "answered",
                "executive_summary": "Caption and edge-clip audit test.",
                "cleaning_rules": [{"rule_id": "V1", "policy": "Preserve measured zero values."}],
                "charts": [
                    {
                        "chart_id": "C_BAR", "basename": "c_bar", "chart_type": "bar_with_error",
                        "source_rel": "exp.csv", "reported_n": 18, "x_col": "grp", "y_col": "val",
                        "error_bar_definition": "sd", "truncated_baseline": False, "colorblind_safe_palette": True,
                        "title": "Signal by Group", "x_label": "Group", "y_label": "Signal (mV)",
                        "figure_caption": "Group comparison retaining ZeroCtrl=0.",
                    },
                    {
                        "chart_id": "C_BOX", "basename": "c_box", "chart_type": "box",
                        "source_rel": "exp.csv", "reported_n": 18, "x_col": "grp", "y_col": "val",
                        "error_bar_definition": "iqr", "colorblind_safe_palette": True,
                        "title": "Distribution by Group", "x_label": "Group", "y_label": "Signal (mV)",
                        "figure_caption": "Boxplot of Signal across groups.",
                    },
                    {
                        "chart_id": "C_LINE", "basename": "c_line", "chart_type": "line",
                        "source_rel": "exp.csv", "reported_n": 18, "x_col": "day", "y_col": "val", "group_col": "grp",
                        "replicates": "mean", "error_bar_definition": "se", "colorblind_safe_palette": True,
                        "title": "Trend over Day", "x_label": "Day", "y_label": "Signal (mV)",
                        "figure_caption": "Mean +/- SE trajectory across days.",
                    },
                ],
            }
            sp = work / "spec.json"
            sp.write_text(json.dumps(spec, indent=2), encoding="utf-8")
            r2 = subprocess.run(
                [sys.executable, "-B", str(ENGINE), "build", "--spec", str(sp), "--case", str(inp / "case.json"),
                 "--input", str(inp), "--index", str(work / "material-index.json"), "--work", str(work), "--output", str(out), "--strict"],
                capture_output=True, text=True,
            )
            self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)

            val = json.loads((out / "validation.json").read_text(encoding="utf-8"))
            res = json.loads((out / "result.json").read_text(encoding="utf-8"))
            self.assertTrue(val["passed"])
            self.assertEqual(res["status"], "answered")
            self.assertIn("edge_clip_warning", val)
            self.assertIsInstance(val["edge_clip_warning"], list)

            caps = (out / "figure-captions.md").read_text(encoding="utf-8")
            descs = (out / "figure-descriptions.md").read_text(encoding="utf-8")
            for txt in (caps, descs):
                self.assertIn("±1 SD", txt)
                self.assertIn("±1 SE", txt)
                self.assertIn("IQR", txt)
                self.assertIn("ZeroCtrl (n=8)", txt)
                self.assertIn("Treated (n=10)", txt)
            self.assertIn("ZeroCtrl   0 (n=8)", descs)

            ver = subprocess.run([sys.executable, "-B", str(out / "verify_data_viz.py"), "--output-dir", str(out), "--input-dir", str(inp)], capture_output=True, text=True)
            self.assertEqual(ver.returncode, 0, ver.stdout + ver.stderr)


if __name__ == "__main__":
    unittest.main()
