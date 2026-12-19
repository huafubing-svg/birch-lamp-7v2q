#!/usr/bin/env python3
"""v7.0 upgrade tests for figure-text-bilingual-fixer:
1. Per-character composite font fallback for mixed CJK + Greek + subscripts/superscripts
2. Cross-OS font family alias equivalence without hard-crashing compose()
3. Adaptive contrast ink (color='auto' and dark-box default flip) + explicit low-contrast guard preserved
4. Border-safe preserve_borders + align='left' + bilingual secondary_scale + leader-line-safe delete
5. label_fix_guard.py inspect subcommand (diff, auto-boxes, audit_sheet, inspect-report.json)
6. resources.yaml env-var pointer preservation vs literal secret redaction + expanded terms/task digest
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


def _make_rich_figure(path: Path) -> None:
    try:
        with contextlib.redirect_stdout(sys.stderr):
            from PIL import Image, ImageDraw
    except ImportError as exc:
        raise RuntimeError(f"Missing rendering dependency: {exc.name}") from exc
    im = Image.new("RGB", (640, 260), (255, 255, 255))
    d = ImageDraw.Draw(im)
    # Dark navy box (tests adaptive white ink)
    d.rectangle([20, 20, 300, 100], fill=(16, 36, 62), outline=(8, 18, 32), width=2)
    d.text((40, 50), "Old Dark Label", fill=(240, 240, 240))
    # Light framed box with 2px border (tests preserve_borders & mixed CJK+math)
    d.rectangle([330, 20, 620, 110], fill=(244, 248, 252), outline=(25, 60, 100), width=2)
    d.text((345, 55), "MAPs old", fill=(20, 30, 45))
    # Bottom bilingual box
    d.rectangle([20, 140, 340, 235], fill=(250, 250, 250), outline=(40, 80, 120), width=2)
    d.text((40, 175), "Feature Extraction", fill=(20, 30, 45))
    # Leader line + threshold box to delete
    d.line((340, 185, 420, 185), fill=(30, 90, 130), width=3)
    d.rectangle([422, 145, 620, 225], fill=(255, 255, 255), outline=(40, 80, 120), width=2)
    d.text((440, 178), "Cutoff > 0.5", fill=(20, 30, 45))
    im.save(path, dpi=(150, 150))


class TestV7Upgrades(unittest.TestCase):
    def test_mixed_cjk_math_composite_font_and_font_alias_rules(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src, dst = root / "orig.png", root / "out.png"
            _make_rich_figure(src)
            spec = {
                "font_file": "AUTO_LATIN",
                "requested_language_mode": "zh",
                "labels": [
                    {
                        "label_id": "MIX01",
                        "original_text": "MAPs old",
                        "expected_text": "基质蛋白 CO₂ ≥ 1.2×10⁻³ mW",
                        "box": [330, 20, 620, 110],
                        "background": "auto",
                        "preserve_borders": True,
                        "border_inset": 2,
                        "align": "left",
                        "color": "auto",
                    }
                ],
            }
            # Rules ask for Helvetica/SimHei even if container uses Arial/Liberation/DejaVu/Microsoft YaHei
            rules = {"font_family": ["Helvetica", "SimHei"], "min_px": 10, "max_px": 28}
            rep = ts.compose(src, spec, dst, rules=rules)
            reg = rep["regions"][0]
            self.assertIn(reg["font_rule_match_mode"], ("exact", "alias_equivalent", "fallback_warning"))
            self.assertEqual(reg["align"], "left")
            self.assertTrue(reg["adaptive_ink"])
            self.assertGreaterEqual(min(reg["contrast_p10_by_line"]), 3.0)
            # Check top-left border pixel (330, 20) was preserved intact by preserve_borders=True
            try:
                with contextlib.redirect_stdout(sys.stderr):
                    from PIL import Image
            except ImportError as exc:
                raise RuntimeError(f"Missing rendering dependency: {exc.name}") from exc
            with Image.open(src) as im_s, Image.open(dst) as im_d:
                self.assertEqual(im_s.convert("RGB").getpixel((330, 20)), im_d.convert("RGB").getpixel((330, 20)))

    def test_adaptive_contrast_on_dark_box_and_bilingual_secondary_scale(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src, dst = root / "orig.png", root / "out.png"
            _make_rich_figure(src)
            spec = {
                "font_file": "AUTO",
                "requested_language_mode": "bilingual",
                "protected_boxes": [[340, 180, 420, 192]],
                "labels": [
                    {
                        "label_id": "DARK01",
                        "original_text": "Old Dark Label",
                        "expected_text": "MMPs",
                        "shared_label_reason": "Universal enzyme abbreviation",
                        "box": [24, 24, 296, 96],
                        "background": "auto",
                        "color": "auto",
                    },
                    {
                        "label_id": "BI01",
                        "original_text": "Feature Extraction",
                        "expected_text": "特征提取",
                        "display_text": "特征提取\nFeature Extraction",
                        "secondary_scale": 0.85,
                        "box": [24, 144, 336, 231],
                        "background": "auto",
                        "color": "auto",
                    },
                    {
                        "label_id": "DEL01",
                        "original_text": "Cutoff > 0.5",
                        "expected_text": "",
                        "action": "delete",
                        "box": [425, 148, 616, 222],
                        "background": "auto",
                    },
                ],
            }
            rep = ts.compose(src, spec, dst)
            self.assertEqual(len(rep["regions"]), 3)
            # Dark navy box must auto-select white ink (#FFFFFF) with high contrast!
            self.assertEqual(rep["regions"][0]["ink_color"], "#FFFFFF")
            self.assertGreater(min(rep["regions"][0]["contrast_p10_by_line"]), 8.0)
            # Light box must auto-select dark ink (#111827) with 2 visible bilingual lines
            self.assertEqual(rep["regions"][1]["ink_color"], "#111827")
            self.assertEqual(len(rep["regions"][1]["contrast_p10_by_line"]), 2)
            # Deletion succeeded without touching protected leader line
            self.assertEqual(rep["regions"][2]["action"], "delete")

    def test_inspect_command_and_resources_yaml_env_pointer_preserved(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inp, work, out = root / "in", root / "work", root / "out"
            (inp / "environment").mkdir(parents=True)
            _make_rich_figure(inp / "original.png")
            (inp / "case.json").write_text(
                json.dumps({
                    "case_id": "G04-V7-TEST",
                    "output_contract": {
                        "figure": {"type": "path", "required": True, "value": "figure.png"},
                        "labels_check": {"type": "path", "required": True, "value": "labels_check.json"},
                    },
                }),
                encoding="utf-8",
            )
            (inp / "task.md").write_text("请修正 MAPs -> MMPs 并保持英文版本。", encoding="utf-8")
            fake_secret = "sk-" + "a1b2c3d4" * 3
            (inp / "environment" / "resources.yaml").write_text(
                "image_edit:\n  endpoint: https://internal.local/edit\n  api_key_env: IMAGE_GEN_API_KEY\n  token_ref: ${PLATFORM_TOKEN}\n  api_key: "
                + fake_secret
                + "\n",
                encoding="utf-8",
            )
            # 65 terms to confirm >50 terms are no longer truncated
            terms = [{"source": f"Term{i:03d}", "target": f"术语{i:03d}"} for i in range(1, 66)]
            (inp / "terms.json").write_text(json.dumps({"terms": terms}, ensure_ascii=False), encoding="utf-8")

            r_init = subprocess.run(
                [sys.executable, "-B", str(ENGINE), "init", "--case", str(inp / "case.json"), "--input", str(inp), "--work", str(work), "--output", str(out)],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(r_init.returncode, 0, r_init.stdout + r_init.stderr)
            digest = (work / "corpus-digest.md").read_text(encoding="utf-8")
            self.assertIn("IMAGE_GEN_API_KEY", digest)
            self.assertIn("${PLATFORM_TOKEN}", digest)
            self.assertNotIn(fake_secret, digest)
            self.assertIn("Term065", digest)

            # Create candidate edited image and run `inspect`
            cand = work / "pass1.png"
            try:
                with contextlib.redirect_stdout(sys.stderr):
                    from PIL import Image, ImageDraw
            except ImportError as exc:
                raise RuntimeError(f"Missing rendering dependency: {exc.name}") from exc
            with Image.open(inp / "original.png") as im:
                ed = im.convert("RGB")
            d = ImageDraw.Draw(ed)
            d.rectangle([334, 24, 616, 106], fill=(244, 248, 252))
            d.text((345, 55), "MMPs fixed", fill=(20, 30, 45))
            ed.save(cand)

            r_ins = subprocess.run(
                [
                    sys.executable, "-B", str(ENGINE), "inspect",
                    "--source", str(inp / "original.png"),
                    "--candidate", str(cand),
                    "--input", str(inp),
                    "--work", str(work),
                ],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(r_ins.returncode, 0, r_ins.stdout + r_ins.stderr)
            self.assertIn("INSPECT OK", r_ins.stdout)
            rep = json.loads((work / "inspect-report.json").read_text(encoding="utf-8"))
            self.assertGreater(rep["pixel_check"]["changed_pixels"], 0)
            self.assertGreaterEqual(rep["auto_detected_boxes_count"], 1)
            self.assertTrue((work / "audit_sheet.png").is_file())


if __name__ == "__main__":
    unittest.main()
