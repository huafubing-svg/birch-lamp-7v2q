#!/usr/bin/env python3
"""v6.1 upgrade tests for figure-text-bilingual-fixer:
- G04-R02-like full-canvas Chinese flowchart translation with terms.json (status == 'completed', zero false partial)
- G04-R04-like long title + threshold deletion + flexible contract image name + terms.csv fallback + stray draft cleanup
- Hard errors (missing/unchanged/unverified/invalid lang) still enforce honest partial
- Atomic scientific unit/exponent/p-value/CI wrapping, background='auto', and median-ring --tone-match
"""
from __future__ import annotations

import sys
sys.dont_write_bytecode = True

import contextlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

SKILL_DIR = Path(__file__).resolve().parent.parent
ENGINE = SKILL_DIR / "scripts" / "label_fix_guard.py"
sys.path.insert(0, str(SKILL_DIR / "scripts"))
import typeset as ts


def _make_canvas(path: Path, size: tuple[int, int] = (600, 240), bg: tuple[int, int, int] = (242, 246, 250)):
    try:
        with contextlib.redirect_stdout(sys.stderr):
            from PIL import Image, ImageDraw
    except ImportError as exc:
        raise RuntimeError(f"Missing rendering dependency: {exc.name}") from exc
    im = Image.new("RGB", size, bg)
    d = ImageDraw.Draw(im)
    d.rectangle([20, 20, 580, 70], outline=(40, 70, 110), width=2)
    d.text((40, 38), "Short Route Title", fill=(15, 25, 40))
    d.rectangle([30, 110, 220, 190], outline=(40, 70, 110), width=2)
    d.text((55, 142), "Data Input", fill=(15, 25, 40))
    d.line((225, 150, 345, 150), fill=(30, 100, 140), width=4)
    d.rectangle([350, 110, 560, 190], outline=(40, 70, 110), width=2)
    d.text((380, 142), "Threshold > 0.5", fill=(15, 25, 40))
    im.save(path, dpi=(150, 150))


def _make_edited(orig: Path, dest: Path, resize_to: tuple[int, int] | None = None, add_noise: bool = False):
    try:
        with contextlib.redirect_stdout(sys.stderr):
            from PIL import Image, ImageDraw
    except ImportError as exc:
        raise RuntimeError(f"Missing rendering dependency: {exc.name}") from exc
    with Image.open(orig) as raw:
        im = raw.convert("RGB")
    if add_noise:
        im = im.point(lambda v: max(0, min(255, v - 5 if v > 20 else v + 5)))
    d = ImageDraw.Draw(im)
    d.rectangle([26, 26, 574, 64], fill=(242, 246, 250))
    d.text((32, 38), "Comprehensive Multi-Stage Technical Route Title", fill=(15, 25, 40))
    d.rectangle([36, 116, 214, 184], fill=(242, 246, 250))
    d.text((60, 142), "Updated Node", fill=(15, 25, 40))
    d.rectangle([356, 116, 554, 184], fill=(242, 246, 250))
    if resize_to:
        im = im.resize(resize_to, resample=getattr(Image, "Resampling", Image).LANCZOS)
    im.save(dest)


class TestV61Upgrades(unittest.TestCase):
    def test_g04_r02_full_canvas_chinese_flowchart_no_false_partial(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inp, work, out = root / "in", root / "work", root / "out"
            inp.mkdir()
            _make_canvas(inp / "original.png")
            (inp / "case.json").write_text(
                json.dumps({
                    "case_id": "G04-R02",
                    "output_contract": {
                        "figure": {"type": "path", "required": True, "value": "figure.png"},
                        "labels_check": {"type": "path", "required": True, "value": "labels_check.json"},
                    },
                }),
                encoding="utf-8",
            )
            (inp / "task.md").write_text("请将算法流程图按确认词表转中文，输出中文版本。", encoding="utf-8")
            (inp / "capability_scope.json").write_text(json.dumps({"target_language": "zh"}), encoding="utf-8")
            (inp / "terms.json").write_text(
                json.dumps({
                    "terms": [
                        {"source": "Data Input", "target": "数据输入"},
                        {"source": "Feature Extraction", "target": "特征提取"},
                        {"source": "Model Inference", "target": "模型推理"},
                    ]
                }),
                encoding="utf-8",
            )

            r_init = subprocess.run(
                [sys.executable, "-B", str(ENGINE), "init", "--case", str(inp / "case.json"), "--input", str(inp), "--work", str(work), "--output", str(out)],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(r_init.returncode, 0, r_init.stdout + r_init.stderr)
            starter = json.loads((work / "labels-spec.starter.json").read_text(encoding="utf-8"))
            self.assertEqual(starter["edit_mode"], "model_full_canvas")
            self.assertEqual(starter["requested_language_mode"], "zh")
            digest = (work / "corpus-digest.md").read_text(encoding="utf-8")
            self.assertIn("grid_overlay.png", digest)

            # Simulate image-model full-canvas output with slightly different dimensions + stray draft in /app/output
            _make_edited(inp / "original.png", out / "figure.png", resize_to=(580, 232), add_noise=True)
            _make_edited(inp / "original.png", out / "model_edited_v1.png")

            # Omit 1 glossary term and leave font_rules_followed False -> soft warnings ONLY, status MUST stay completed!
            spec = {
                "case_id": "G04-R02",
                "edit_mode": "model_full_canvas",
                "requested_language_mode": "zh",
                "font_rules_followed": False,
                "non_target_graphics_preserved": True,
                "protected_boxes": [[225, 140, 345, 160]],
                "max_protected_mae": 1.0,
                "labels": [
                    {"label_id": "LBL01", "original_text": "Data Input", "expected_text": "数据输入", "verified_in_figure": True},
                    {"label_id": "LBL02", "original_text": "Feature Extraction", "expected_text": "特征提取", "verified_in_figure": True},
                ],
            }
            sp = work / "labels-spec.json"
            sp.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")

            r_build = subprocess.run(
                [sys.executable, "-B", str(ENGINE), "build", "--spec", str(sp), "--case", str(inp / "case.json"), "--input", str(inp), "--work", str(work), "--output", str(out)],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(r_build.returncode, 0, r_build.stdout + r_build.stderr)
            res = json.loads((out / "result.json").read_text(encoding="utf-8"))
            self.assertEqual(res["status"], "completed")
            val = json.loads((out / "validation.json").read_text(encoding="utf-8"))
            self.assertTrue(val["passed"])
            self.assertFalse(val["strict_passed"])
            self.assertTrue(any("terms_glossary_mismatch" in w for w in val["warnings"]))
            self.assertTrue(any("protected_region_drift_too_high" in w for w in val["warnings"]))
            self.assertTrue(any("cleaned_stray_draft_image" in w for w in val["warnings"]))
            self.assertFalse((out / "model_edited_v1.png").exists())

            rv = subprocess.run([sys.executable, "-B", str(out / "verify_labels_fix.py"), str(out)], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(rv.returncode, 0, rv.stdout + rv.stderr)

            # Under --strict, advisories return non-zero
            r_strict = subprocess.run(
                [sys.executable, "-B", str(ENGINE), "build", "--spec", str(sp), "--case", str(inp / "case.json"), "--input", str(inp), "--work", str(work), "--output", str(out), "--strict"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertNotEqual(r_strict.returncode, 0)

    def test_g04_r04_long_title_deletion_flexible_contract_and_terms_csv(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inp, work, out = root / "in", root / "work", root / "out"
            inp.mkdir()
            _make_canvas(inp / "original.png")
            (inp / "case.json").write_text(
                json.dumps({
                    "case_id": "G04-R04",
                    "output_contract": {
                        "figure": {"type": "path", "required": True, "value": "updated_route.png"},
                        "labels_check": {"type": "path", "required": True, "value": "labels_check.json"},
                    },
                }),
                encoding="utf-8",
            )
            (inp / "task.md").write_text("修改长标题并删除多余阈值，保持英文版本。", encoding="utf-8")
            (inp / "terms.csv").write_text("source,target\nShort Route Title,Comprehensive Multi-Stage Technical Route Title\n", encoding="utf-8")

            r_init = subprocess.run(
                [sys.executable, "-B", str(ENGINE), "init", "--case", str(inp / "case.json"), "--input", str(inp), "--work", str(work), "--output", str(out)],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(r_init.returncode, 0, r_init.stdout + r_init.stderr)
            starter = json.loads((work / "labels-spec.starter.json").read_text(encoding="utf-8"))
            self.assertEqual(starter["requested_language_mode"], "en")
            self.assertEqual(starter["labels"][0]["expected_text"], "Comprehensive Multi-Stage Technical Route Title")

            _make_edited(inp / "original.png", out / "updated_route.png")
            # Leftover composite_report from an earlier attempt must NOT poison model_full_canvas
            spec = {
                "case_id": "G04-R04",
                "edit_mode": "model_full_canvas",
                "composite_report": "nonexistent_old_composite.json",
                "requested_language_mode": "en",
                "font_rules_followed": True,
                "non_target_graphics_preserved": True,
                "labels": [
                    {
                        "label_id": "LBL01",
                        "original_text": "Short Route Title",
                        "expected_text": "Comprehensive Multi-Stage Technical Route Title",
                        "verified_in_figure": True,
                    },
                    {
                        "label_id": "LBL02",
                        "original_text": "Threshold > 0.5",
                        "expected_text": "",
                        "action": "delete",
                        "verified_in_figure": True,
                    },
                ],
            }
            sp = work / "labels-spec.json"
            sp.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")

            r_build = subprocess.run(
                [sys.executable, "-B", str(ENGINE), "build", "--spec", str(sp), "--case", str(inp / "case.json"), "--input", str(inp), "--work", str(work), "--output", str(out)],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(r_build.returncode, 0, r_build.stdout + r_build.stderr)
            res = json.loads((out / "result.json").read_text(encoding="utf-8"))
            self.assertEqual(res["status"], "completed")
            self.assertEqual(res["figure"], "updated_route.png")
            lc = json.loads((out / "labels_check.json").read_text(encoding="utf-8"))
            self.assertEqual(lc["figure_path"], "updated_route.png")
            rv = subprocess.run([sys.executable, "-B", str(out / "verify_labels_fix.py"), str(out)], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(rv.returncode, 0, rv.stdout + rv.stderr)

    def test_hard_errors_still_produce_partial(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inp, work, out = root / "in", root / "work", root / "out"
            inp.mkdir(); work.mkdir(); out.mkdir()
            _make_canvas(inp / "original.png")
            # Copy identical image (0 pixel change!) -> MUST produce partial!
            (out / "figure.png").write_bytes((inp / "original.png").read_bytes())
            (inp / "case.json").write_text(json.dumps({"case_id": "G04_HARD"}), encoding="utf-8")
            spec = {
                "case_id": "G04_HARD",
                "edit_mode": "model_full_canvas",
                "requested_language_mode": "en",
                "font_rules_followed": True,
                "non_target_graphics_preserved": True,
                "labels": [{"label_id": "L1", "original_text": "A", "expected_text": "B", "verified_in_figure": True}],
            }
            sp = work / "spec.json"
            sp.write_text(json.dumps(spec), encoding="utf-8")
            r = subprocess.run(
                [sys.executable, "-B", str(ENGINE), "build", "--spec", str(sp), "--case", str(inp / "case.json"), "--input", str(inp), "--work", str(work), "--output", str(out)],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(r.returncode, 0)
            self.assertEqual(json.loads((out / "result.json").read_text(encoding="utf-8"))["status"], "partial")

    def test_typeset_atomic_scientific_wrapping_auto_bg_and_median_tone_match(self):
        class Draw:
            def textlength(self, s, font=None):
                return len(s)

        self.assertEqual(ts.layout(Draw(), None, "Flux 1.20 × 10⁻³ mW", 14), "Flux\n1.20 × 10⁻³ mW")
        self.assertEqual(ts.layout(Draw(), None, "Conc 5.0 × 10⁻³ mol L⁻¹", 18), "Conc\n5.0 × 10⁻³ mol L⁻¹")
        self.assertEqual(ts.layout(Draw(), None, "Effect p < 0.001", 10), "Effect\np < 0.001")
        self.assertEqual(ts.layout(Draw(), None, "Range 95% CI", 8), "Range\n95% CI")
        self.assertEqual(ts.layout(Draw(), None, "Mean 12.5 ± 0.3", 10), "Mean\n12.5 ± 0.3")

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src = root / "orig.png"
            dst = root / "out.png"
            _make_canvas(src, bg=(240, 245, 250))
            spec = {
                "font_file": "AUTO_LATIN",
                "requested_language_mode": "en",
                "labels": [
                    {
                        "label_id": "T1",
                        "original_text": "Data Input",
                        "expected_text": "Flux 1.20 × 10⁻³ mW",
                        "box": [35, 115, 215, 185],
                        "background": "auto",
                    }
                ],
            }
            rep = ts.compose(src, spec, dst)
            self.assertEqual(len(rep["regions"]), 1)
            self.assertGreaterEqual(min(rep["regions"][0]["contrast_p10_by_line"]), 3.0)

            # Median-ring tone-match on drifted image preserves zero outside drift
            ed = root / "ed.png"
            comp = root / "comp.png"
            _make_edited(src, ed, add_noise=True)
            crep = ts.feather_composite(src, ed, comp, boxes=[[35, 115, 215, 185]], tone_match=True)
            self.assertEqual(crep["after_outside_changed_pixels"], 0)
            self.assertTrue(crep["tone_match"])


if __name__ == "__main__":
    unittest.main()
