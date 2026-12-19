#!/usr/bin/env python3
"""v7.0 upgrade tests for figure-series-style-unifier:
1. Untagged <text> tier harmonization (title/label/caption) + <tspan> font unification + nested typography dict
2. Implicit stroke-width & sharp-vs-rounded card corner_radius harmonization + missing canvas background insertion
3. Split-<tspan> terminology unification + extended terms.csv header aliases
4. Card-safe asset binding preserving outer card <rect> and placing <use> cleanly above inner <text>
5. Non-blocking text_overflow_by_panel audit in consistency_audit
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


class TestSeriesV7Upgrades(unittest.TestCase):
    def test_untagged_text_tiers_implicit_stroke_card_radius_bg_and_split_tspan_terms(self):
        svg_no_bg = (
            '<svg xmlns="http://www.w3.org/2000/svg" width="600" height="300" viewBox="0 0 600 300">'
            '<text x="30" y="34" font-weight="bold" font-size="24" font-family="Times">Assay Overview</text>'
            '<rect id="card_sharp" x="40" y="90" width="160" height="70" fill="#dbeafe" stroke="#1e3a8a"/>'
            '<text x="120" y="130" text-anchor="middle" font-size="11" font-family="Georgia">'
            '<tspan font-family="Comic Sans MS" font-size="11">PBS </tspan>'
            '<tspan font-family="Times" font-size="11">wash</tspan>'
            '</text>'
            '<text x="30" y="282" font-size="9" font-family="Times">Note: 5 mW</text>'
            '</svg>'
        )
        style = {
            "font_family": "DejaVu Sans",
            "typography": {"title_size": 20, "label_size": 14, "caption_size": 10},
            "palette": {"primary": "#2F5D8A", "secondary": "#D9822B"},
            "background": "#FFFFFF",
            "stroke_width": "2.0",
            "corner_radius": "8",
        }
        terms = {"PBS wash": "PBS rinse"}
        changes: list[tuple[str, str]] = []
        out = m.harmonize(svg_no_bg, style, {}, terms, changes_out=changes)
        # panel_check must pass even with auto-inserted series_canvas_bg!
        m.panel_check(svg_no_bg, out, [])

        root = ET.fromstring(out)
        by_id = {el.get("id"): el for el in root.iter() if el.get("id")}
        # Missing background rect auto-inserted
        self.assertIn("series_canvas_bg", by_id)
        self.assertEqual(by_id["series_canvas_bg"].get("fill"), "#ffffff")
        # Sharp card rect received corner_radius & implicit stroke_width
        self.assertEqual(by_id["card_sharp"].get("rx"), "8")
        self.assertEqual(by_id["card_sharp"].get("ry"), "8")
        self.assertEqual(by_id["card_sharp"].get("stroke-width"), "2.0")
        # Split-<tspan> term replaced cleanly
        self.assertIn("PBS rinse", out)
        self.assertNotIn("PBS wash", out)
        # Untagged texts unified by tier: title=20, label=14, caption=10
        texts = [el for el in root.iter() if el.tag.split("}")[-1] == "text"]
        self.assertEqual([t.get("font-size") for t in texts], ["20", "14", "10"])
        self.assertTrue(all(t.get("font-family") == "DejaVu Sans" for t in texts))

    def test_card_safe_asset_binding_preserves_outer_card_above_text(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inp, work, out = root / "in", root / "work", root / "out"
            sdir = inp / "inputs" / "series"
            sdir.mkdir(parents=True)
            (sdir / "sample_tube.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 80">'
                '<rect x="8" y="10" width="24" height="60" rx="6" fill="#2F5D8A" stroke="#1E3A5F" stroke-width="2"/>'
                '</svg>',
                encoding="utf-8",
            )
            (sdir / "style.json").write_text(
                json.dumps({
                    "font_family": "DejaVu Sans",
                    "font_sizes": {"title": 18, "label": 13},
                    "palette": {"primary": "#2F5D8A", "surface": "#F8FAFC"},
                    "background": "#FFFFFF",
                    "stroke_width": "2",
                    "corner_radius": "10",
                }),
                encoding="utf-8",
            )
            (sdir / "assets_map.json").write_text(
                json.dumps({"assets": {"sample_tube": {"file": "sample_tube.svg", "required_counts": {"series_a": 1}}}}),
                encoding="utf-8",
            )
            # Card <rect> enclosing an inner placeholder circle AND a bottom <text> label
            (sdir / "series_a.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" width="500" height="240" viewBox="0 0 500 240">'
                '<g id="sample_tube" transform="translate(40,40)">'
                '  <rect id="stage_card" x="0" y="0" width="140" height="130" fill="#f8fafc" stroke="#2F5D8A"/>'
                '  <circle id="old_icon" cx="70" cy="48" r="24" fill="#ff0000"/>'
                '  <text x="70" y="114" text-anchor="middle" font-size="11">Sample Tube</text>'
                '</g>'
                '</svg>',
                encoding="utf-8",
            )
            (inp / "case.json").write_text(json.dumps({"case_id": "01-03-CARD"}), encoding="utf-8")

            r1 = subprocess.run(
                [sys.executable, "-B", str(ENGINE), "init", "--case", str(inp / "case.json"), "--input", str(inp), "--work", str(work), "--output", str(out)],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(r1.returncode, 0, r1.stdout + r1.stderr)
            sp = work / "series-spec.json"
            sp.write_text((work / "series-spec.starter.json").read_text(encoding="utf-8"), encoding="utf-8")

            r2 = subprocess.run(
                [sys.executable, "-B", str(ENGINE), "build", "--spec", str(sp), "--case", str(inp / "case.json"), "--input", str(inp), "--work", str(work), "--output", str(out), "--strict"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
            doc = ET.fromstring((out / "series_a.svg").read_text(encoding="utf-8"))
            by_id = {el.get("id"): el for el in doc.iter() if el.get("id")}
            # Outer card preserved & corner_radius + stroke_width unified; old circle removed; <use> injected above text!
            self.assertIn("stage_card", by_id)
            self.assertEqual(by_id["stage_card"].get("rx"), "10")
            self.assertEqual(by_id["stage_card"].get("stroke-width"), "2")
            self.assertNotIn("old_icon", by_id)
            tube_g = by_id["sample_tube"]
            tags = [ch.tag.split("}")[-1] for ch in list(tube_g)]
            self.assertEqual(tags, ["rect", "use", "text"])
            # Audit confirms text_overflow_by_panel is tracked cleanly
            cfg = json.loads((out / "style_config.json").read_text(encoding="utf-8"))
            self.assertIn("text_overflow_by_panel", cfg["consistency_audit"])


if __name__ == "__main__":
    unittest.main()
