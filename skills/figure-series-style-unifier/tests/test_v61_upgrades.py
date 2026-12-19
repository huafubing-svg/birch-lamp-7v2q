#!/usr/bin/env python3
"""v6.1 upgrade tests for figure-series-style-unifier:
- Full 148 CSS named colors, exact SVG alpha*opacity multiplication, and <defs><marker> arrowhead alignment
- 01-03-like assets_map.json + reusable icons preserving z-order, host transform/opacity, nested <text>, and connector arrows
- 01-04-like terms.csv cross-SVG unification (whitespace/case normalization + auto-load + audit) while protecting units
- Cross-panel typography role font sizes (title/axis/label/legend/caption) and stroke-width harmonization
"""
from __future__ import annotations

import sys
sys.dont_write_bytecode = True

import json
from pathlib import Path
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

SKILL_DIR = Path(__file__).resolve().parent.parent
ENGINE = SKILL_DIR / "scripts" / "series_style_engine.py"
sys.path.insert(0, str(SKILL_DIR / "scripts"))
import series_style_engine as m


TUBE_WITH_GRAD_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 80">'
    '<defs><linearGradient id="g1"><stop offset="0%" stop-color="rgba(47, 93, 138, 0.5)" stop-opacity="0.5"/></linearGradient></defs>'
    '<rect x="8" y="14" width="24" height="58" rx="8" fill="url(\'#g1\')" stroke="#1c4587" stroke-width="2"/>'
    '</svg>'
)
INCUBATOR_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 60">'
    '<rect x="4" y="6" width="72" height="48" rx="6" fill="#f6b26b" stroke="#b45f06" stroke-width="2"/>'
    '</svg>'
)
PLATE_READER_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 60">'
    '<rect x="4" y="10" width="72" height="40" rx="6" fill="#93c47d" stroke="#38761d" stroke-width="2"/>'
    '</svg>'
)


class TestSeriesV61Upgrades(unittest.TestCase):
    def test_svg_opacity_multiplication_marker_arrowhead_and_148_css_colors(self):
        self.assertEqual(len(m.CSS_NAMED_COLORS), 148)
        for name in ("rebeccapurple", "mediumslateblue", "lightcoral", "turquoise", "palegoldenrod"):
            self.assertIn(name, m.CSS_NAMED_COLORS)

        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" width="400" height="200" viewBox="0 0 400 200">'
            '<defs>'
            '  <marker id="arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto">'
            '    <path id="mk_head" d="M 0 0 L 10 5 L 0 10 z" fill="#ff0000"/>'
            '    <path id="mk_hollow" d="M 0 0 L 10 5" fill="none" stroke="#000000"/>'
            '  </marker>'
            '  <linearGradient id="lg1">'
            '    <stop id="st1" offset="0%" stop-color="rgba(0, 0, 255, 0.4)" stop-opacity="0.5"/>'
            '  </linearGradient>'
            '</defs>'
            '<rect id="r1" x="10" y="10" width="80" height="40" fill="rgba(255, 0, 0, 0.5)" fill-opacity="0.5" stroke="rebeccapurple" stroke-width="3"/>'
            '<rect id="r2" x="110" y="10" width="80" height="40" style="stroke:#00ff0080;stroke-opacity:0.5;fill:lightcoral"/>'
            '<path id="conn1" d="M 90 30 L 110 30" fill="none" stroke="#999999" marker-end="url(#arr)"/>'
            '</svg>'
        )
        style = {
            "font_family": "DejaVu Sans",
            "palette": {"primary": "#2F5D8A", "secondary": "#D9822B", "accent": "#3F8F73"},
            "connector_color": "#4B5563",
            "connector_width": "2.5",
            "stroke_width": "2",
        }
        out = m.harmonize(svg, style, {}, {})
        root = ET.fromstring(out)
        by_id = {el.get("id"): el for el in root.iter() if el.get("id")}

        # Exact opacity multiplication: 0.5 * 0.5 = 0.25; 0.4 * 0.5 = 0.2
        self.assertEqual(by_id["r1"].get("fill-opacity"), "0.25")
        self.assertEqual(by_id["st1"].get("stop-opacity"), "0.2")
        r2_decls = dict(m._parse_style_decls(by_id["r2"].get("style", "")))
        self.assertAlmostEqual(float(r2_decls["stroke-opacity"]), (128 / 255.0) * 0.5, places=4)
        self.assertNotIn("lightcoral", out)
        self.assertNotIn("rebeccapurple", out)

        # <defs><marker> arrowhead fill & stroke aligned to connector_color while fill="none" preserved
        self.assertEqual(by_id["mk_head"].get("fill"), "#4b5563")
        self.assertEqual(by_id["mk_hollow"].get("fill"), "none")
        self.assertEqual(by_id["mk_hollow"].get("stroke"), "#4b5563")
        # Connector lacking explicit stroke-width received connector_width
        self.assertEqual(by_id["conn1"].get("stroke-width"), "2.5")

    def test_case_0103_inplace_icon_zorder_transform_nested_text_and_arrows(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inp, work, out = root / "in", root / "work", root / "out"
            series_dir = inp / "inputs" / "series"
            series_dir.mkdir(parents=True)
            (series_dir / "sample_tube.svg").write_text(TUBE_WITH_GRAD_SVG, encoding="utf-8")
            (series_dir / "incubator.svg").write_text(INCUBATOR_SVG, encoding="utf-8")
            (series_dir / "plate_reader.svg").write_text(PLATE_READER_SVG, encoding="utf-8")
            (series_dir / "style.json").write_text(
                json.dumps({
                    "font_family": "DejaVu Sans",
                    "palette": {"primary": "#2F5D8A", "secondary": "#D9822B", "accent": "#3F8F73"},
                    "background": "#FFFFFF",
                    "connector_color": "#374151",
                    "stroke_width": "2",
                }),
                encoding="utf-8",
            )
            (series_dir / "assets_map.json").write_text(
                json.dumps({
                    "assets": {
                        "sample_tube": {"file": "sample_tube.svg", "required_counts": {"series_a": 1, "series_b": 1}},
                        "incubator": {"file": "incubator.svg", "required_counts": {"series_a": 1}},
                        "plate_reader": {"file": "plate_reader.svg", "required_counts": {"series_b": 1}},
                    }
                }),
                encoding="utf-8",
            )
            # Untagged <g> with incoming arrow BEFORE icon, nested <g class="label-wrap"><text>, and outgoing arrow AFTER icon!
            (series_dir / "series_a.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" width="700" height="280" viewBox="0 0 700 280">'
                '<defs><marker id="arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto">'
                '<path d="M0 0 L10 5 L0 10 z" fill="#ff0000"/></marker></defs>'
                '<rect id="bg" width="700" height="280" fill="#ffffff"/>'
                '<g transform="translate(60,60)" opacity="0.95">'
                '  <path id="in_arrow" d="M -40 40 L 0 40" fill="none" stroke="#888" marker-end="url(#arr)"/>'
                '  <rect x="0" y="0" width="40" height="80" fill="rebeccapurple"/>'
                '  <g class="label-wrap"><text x="20" y="102" text-anchor="middle" font-family="Times">Sample Tube</text></g>'
                '  <path id="out_arrow" class="connector" d="M 40 40 L 140 40" fill="none" stroke="#888" marker-end="url(#arr)"/>'
                '</g>'
                '<g id="incubator" transform="translate(260,60)">'
                '  <rect x="0" y="10" width="80" height="60" fill="mediumslateblue"/>'
                '  <text x="40" y="102" text-anchor="middle" font-family="Arial">Incubator</text>'
                '</g>'
                '</svg>',
                encoding="utf-8",
            )
            (series_dir / "series_b.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" width="700" height="280" viewBox="0 0 700 280">'
                '<rect id="bg" width="700" height="280" fill="#ffffff"/>'
                '<g id="sample_tube" transform="translate(60,60)"><rect x="0" y="0" width="40" height="80" fill="#6fa8dc"/><text x="20" y="102">Sample Tube</text></g>'
                '<g id="plate_reader" transform="translate(260,60)"><rect x="0" y="10" width="80" height="60" fill="#93c47d"/><text x="40" y="102">Plate Reader</text></g>'
                '</svg>',
                encoding="utf-8",
            )
            (inp / "case.json").write_text(json.dumps({"case_id": "01-03"}), encoding="utf-8")

            r_init = subprocess.run(
                [sys.executable, "-B", str(ENGINE), "init", "--case", str(inp / "case.json"), "--input", str(inp), "--work", str(work), "--output", str(out)],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(r_init.returncode, 0, r_init.stdout + r_init.stderr)
            starter = json.loads((work / "series-spec.starter.json").read_text(encoding="utf-8"))
            sp = work / "series-spec.json"
            sp.write_text(json.dumps(starter, indent=2), encoding="utf-8")

            r_build = subprocess.run(
                [sys.executable, "-B", str(ENGINE), "build", "--spec", str(sp), "--case", str(inp / "case.json"), "--input", str(inp), "--work", str(work), "--output", str(out), "--strict"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(r_build.returncode, 0, r_build.stdout + r_build.stderr)
            self.assertEqual(json.loads((out / "result.json").read_text(encoding="utf-8"))["status"], "completed")

            svg_a = ET.fromstring((out / "series_a.svg").read_text(encoding="utf-8"))
            tube_g = next(el for el in svg_a.iter() if el.get("data-asset") == "sample_tube")
            self.assertEqual(tube_g.get("transform"), "translate(60,60)")
            self.assertEqual(tube_g.get("opacity"), "0.95")
            child_sig = [(ch.tag.split("}")[-1], ch.get("id") or ch.get("class") or ch.get("href")) for ch in list(tube_g)]
            self.assertEqual(
                child_sig,
                [
                    ("path", "in_arrow"),
                    ("use", "#sym_sample_tube"),
                    ("g", "label-wrap"),
                    ("path", "out_arrow"),
                ],
            )
            # Quoted url('#g1') in tube icon rewritten cleanly to sym_sample_tube_g1
            self.assertIn("sym_sample_tube_g1", (out / "series_a.svg").read_text(encoding="utf-8"))
            # Verify icon fit excluded the arrows: matrix translation should be (0, 0) for 40x80 icon in 40x80 slot!
            use_el = list(tube_g)[1]
            self.assertIn("matrix(1 0 0 1 0 0)", use_el.get("transform", ""))

            rv = subprocess.run([sys.executable, "-B", str(out / "verify_series_style.py"), str(out)], capture_output=True, text=True)
            self.assertEqual(rv.returncode, 0, rv.stdout + rv.stderr)

    def test_case_0104_terms_csv_unification_audit_and_typography_roles(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inp, work, out = root / "in", root / "work", root / "out"
            series_dir = inp / "inputs" / "series"
            series_dir.mkdir(parents=True)
            (series_dir / "style.json").write_text(
                json.dumps({
                    "font_family": "DejaVu Sans",
                    "font_sizes": {"title": 18, "axis": 12, "legend": 11, "label": 13, "caption": 10},
                    "palette": {"primary": "#2F5D8A", "secondary": "#D9822B"},
                    "stroke_width": "2",
                }),
                encoding="utf-8",
            )
            (series_dir / "terms.csv").write_text(
                "raw_term,canonical_term\nPBS wash,PBS rinse\nplate reader,Microplate reader\n",
                encoding="utf-8",
            )
            (series_dir / "series_a.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" width="500" height="240" viewBox="0 0 500 240">'
                '<rect width="500" height="240" fill="#ffffff"/>'
                '<text id="fig_title" x="20" y="30" style="font-size:24px;font-family:Times">PBS  Wash Assay (5 mW)</text>'
                '<text class="axis-x" x="20" y="90" font-size="9" font-family="Times">Time (min)</text>'
                '<text class="legend-item" x="20" y="140" font-size="15" font-family="Arial">Plate Reader</text>'
                '</svg>',
                encoding="utf-8",
            )
            (series_dir / "series_b.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" width="500" height="240" viewBox="0 0 500 240">'
                '<rect width="500" height="240" fill="#ffffff"/>'
                '<text id="fig_title" x="20" y="30" font-size="14" font-family="Comic Sans MS">pbs wash Control (10 mW)</text>'
                '<text class="axis-x" x="20" y="90" font-size="16" font-family="Arial">Time (min)</text>'
                '<text class="legend-item" x="20" y="140" font-size="8" font-family="Georgia">plate reader</text>'
                '</svg>',
                encoding="utf-8",
            )
            (inp / "case.json").write_text(json.dumps({"case_id": "01-04"}), encoding="utf-8")

            r_init = subprocess.run(
                [sys.executable, "-B", str(ENGINE), "init", "--case", str(inp / "case.json"), "--input", str(inp), "--work", str(work), "--output", str(out)],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(r_init.returncode, 0, r_init.stdout + r_init.stderr)
            starter = json.loads((work / "series-spec.starter.json").read_text(encoding="utf-8"))
            self.assertEqual(starter["term_replacements"], {"PBS wash": "PBS rinse", "plate reader": "Microplate reader"})
            # Deliberately clear term_replacements in spec to verify build auto-loads terms.csv from material-index/input
            starter["term_replacements"] = {}
            sp = work / "series-spec.json"
            sp.write_text(json.dumps(starter, indent=2), encoding="utf-8")

            r_build = subprocess.run(
                [sys.executable, "-B", str(ENGINE), "build", "--spec", str(sp), "--case", str(inp / "case.json"), "--input", str(inp), "--work", str(work), "--output", str(out), "--strict"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(r_build.returncode, 0, r_build.stdout + r_build.stderr)
            res = json.loads((out / "result.json").read_text(encoding="utf-8"))
            self.assertEqual(res["status"], "completed")

            a_txt = (out / "series_a.svg").read_text(encoding="utf-8")
            b_txt = (out / "series_b.svg").read_text(encoding="utf-8")
            self.assertIn("PBS rinse Assay (5 mW)", a_txt)
            self.assertIn("PBS rinse Control (10 mW)", b_txt)
            self.assertIn("Microplate reader", a_txt)
            self.assertIn("Microplate reader", b_txt)

            # Verify identical role font sizes across BOTH panels (including inline style override!)
            for txt in (a_txt, b_txt):
                doc = ET.fromstring(txt)
                texts = [el for el in doc.iter() if el.tag.split("}")[-1] == "text"]
                self.assertEqual(texts[0].get("font-size"), "18")
                self.assertEqual(texts[1].get("font-size"), "12")
                self.assertEqual(texts[2].get("font-size"), "11")
                if texts[0].get("style"):
                    self.assertEqual(dict(m._parse_style_decls(texts[0].get("style", ""))).get("font-size"), "18")

            cfg = json.loads((out / "style_config.json").read_text(encoding="utf-8"))
            audit = cfg["consistency_audit"]
            self.assertEqual(audit["remaining_source_terms"], {})
            self.assertTrue(audit["terms_audit"]["all_canonical_uniform"])
            self.assertGreaterEqual(audit["terms_audit"]["replacements_applied"], 4)
            self.assertEqual(audit["font_sizes_by_panel"]["series_a.svg"], audit["font_sizes_by_panel"]["series_b.svg"])


if __name__ == "__main__":
    unittest.main()
