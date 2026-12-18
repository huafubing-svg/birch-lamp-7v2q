"""v5.1.0 tests for academic-slide-editor: XY scatter chart point dual-sync, chart title edit, and grouped shape text edit."""

from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

try:
    from pptx import Presentation
    from pptx.chart.data import XyChartData
    from pptx.enum.chart import XL_CHART_TYPE
    from pptx.util import Inches
    HAS_PPTX = True
except ImportError:
    HAS_PPTX = False

SKILL_DIR = pathlib.Path(__file__).resolve().parent.parent
ENGINE = SKILL_DIR / "scripts" / "ppt_engine.py"


@unittest.skipUnless(HAS_PPTX, "python-pptx not installed")
class TestV51EditorUpgrades(unittest.TestCase):
    def test_scatter_point_sync_chart_title_and_group_text_preserve_untouched_slide(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            inp = root / "in"
            work = root / "work"
            out = root / "out"
            inp.mkdir()

            prs = Presentation()
            prs.slide_width = Inches(13.333)
            prs.slide_height = Inches(7.5)

            # Slide 1: Scatter chart with title + axis title + grouped textbox
            s1 = prs.slides.add_slide(prs.slide_layouts[5])
            s1.shapes.title.text = "Reaction Rate vs Temperature"
            xy = XyChartData()
            ser = xy.add_series("Catalyst-A")
            ser.add_data_point(300, 1.25)
            ser.add_data_point(350, 2.80)
            ser.add_data_point(400, 4.95)
            ch_shape = s1.shapes.add_chart(
                XL_CHART_TYPE.XY_SCATTER_LINES, Inches(0.8), Inches(1.8), Inches(7.5), Inches(4.5), xy
            )
            ch_shape.chart.has_title = True
            ch_shape.chart.chart_title.text_frame.text = "Draft Arrhenius Curve"
            ch_shape.chart.value_axis.has_title = True
            ch_shape.chart.value_axis.axis_title.text_frame.text = "Rate (mmol/s)"

            grp = s1.shapes.add_group_shape()
            gtb = grp.shapes.add_textbox(Inches(8.8), Inches(2.2), Inches(3.5), Inches(1.5))
            gtb.text_frame.text = "Peak rate at 400 K: 4.95 mmol/s"

            # Slide 2: Untouched slide
            s2 = prs.slides.add_slide(prs.slide_layouts[1])
            s2.shapes.title.text = "Untouched Conclusions"
            s2.placeholders[1].text = "Keep this slide byte-exact."

            prs.save(str(inp / "starting_deck.pptx"))
            (inp / "case.json").write_text(
                json.dumps({"case_id": "V51-EDIT-XY", "output_contract": {"required_files": ["result.json"]}}),
                encoding="utf-8",
            )

            r_init = subprocess.run(
                [sys.executable, "-B", str(ENGINE), "init", "--case", str(inp / "case.json"),
                 "--input", str(inp), "--work", str(work), "--output", str(out)],
                capture_output=True, text=True, stdin=subprocess.DEVNULL,
            )
            self.assertEqual(r_init.returncode, 0, r_init.stdout + r_init.stderr)

            inv = json.loads((work / "pptx-inventory.json").read_text(encoding="utf-8"))
            s1_objs = inv["pptx_files"][0]["slides"][0]["objects"]
            chart_obj = next(o for o in s1_objs if "chart" in o)
            self.assertEqual(chart_obj["chart"]["chart_type"], "scatter")
            grp_obj = next(o for o in s1_objs if "children" in o)
            gtb_id = grp_obj["children"][0]["id"]

            spec = {
                "case_id": "V51-EDIT-XY",
                "mode": "edit_existing",
                "starting_deck_rel": "starting_deck.pptx",
                "slides": [
                    {
                        "slide_number": 1,
                        "edit_reason": "Update 400 K scatter point, chart title, and grouped callout",
                        "source_anchors": [{"source_rel": "starting_deck.pptx", "locator": "slide 1", "quote": "4.95"}],
                        "patches": [
                            {
                                "shape_id": chart_obj["id"],
                                "operation": "update_chart_point",
                                "series": "Catalyst-A",
                                "category": "400",
                                "old": 4.95,
                                "new": 5.42,
                            },
                            {
                                "shape_id": chart_obj["id"],
                                "operation": "update_chart_title",
                                "target": "chart_title",
                                "old": "Draft Arrhenius Curve",
                                "new": "Verified Arrhenius Curve",
                            },
                            {
                                "shape_id": gtb_id,
                                "operation": "replace_text",
                                "old": "4.95 mmol/s",
                                "new": "5.42 mmol/s",
                            },
                        ],
                    }
                ],
            }
            sp = work / "deck-spec.json"
            sp.write_text(json.dumps(spec, indent=2), encoding="utf-8")

            r_build = subprocess.run(
                [sys.executable, "-B", str(ENGINE), "build", "--spec", str(sp),
                 "--index", str(work / "material-index.json"), "--case", str(inp / "case.json"),
                 "--input", str(inp), "--work", str(work), "--output", str(out), "--no-preview"],
                capture_output=True, text=True, stdin=subprocess.DEVNULL,
            )
            self.assertEqual(r_build.returncode, 0, r_build.stdout + r_build.stderr)

            ledger = json.loads((out / "slide-diff-ledger.json").read_text(encoding="utf-8"))
            self.assertTrue(ledger[0]["reopened_verified"], ledger)
            ops = {op["operation"]: op for op in ledger[0]["operations"]}
            self.assertTrue(ops["update_chart_point"]["workbook_verified"])
            self.assertTrue(ops["update_chart_point"]["reopened_match"])
            self.assertTrue(ops["update_chart_title"]["workbook_unchanged"])
            self.assertTrue(ops["update_chart_title"]["reopened_match"])
            self.assertTrue(ops["replace_text"]["reopened_match"])

            res = json.loads((out / "result.json").read_text(encoding="utf-8"))
            self.assertEqual(res["status"], "completed")
            self.assertEqual(res["untouched_pages"], [2])


if __name__ == "__main__":
    unittest.main()
