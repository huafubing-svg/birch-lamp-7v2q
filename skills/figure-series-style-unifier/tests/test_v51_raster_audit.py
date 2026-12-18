"""v5.1.0 tests for figure-series-style-unifier: raster border ink clipping, locked palette alignment, and Path C request locks."""

from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest

try:
    from PIL import Image, ImageDraw
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

SKILL_DIR = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_DIR / "scripts"))
import series_style_engine as sse


@unittest.skipUnless(HAS_PIL, "Pillow not installed")
class TestV51RasterAuditAndPrompts(unittest.TestCase):
    def test_raster_border_clipping_and_locked_palette_alignment(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            p_clean = root / "panel_clean.png"
            im1 = Image.new("RGB", (300, 200), (255, 255, 255))
            d1 = ImageDraw.Draw(im1)
            d1.rectangle([60, 50, 240, 150], fill=(0, 114, 178))  # #0072B2
            im1.save(p_clean)

            p_bad = root / "panel_clipped_offpal.png"
            im2 = Image.new("RGB", (300, 200), (255, 255, 255))
            d2 = ImageDraw.Draw(im2)
            # Draw bright magenta (#FF00FF) touching the very top & right 2px border
            d2.rectangle([0, 0, 299, 40], fill=(255, 0, 255))
            d2.rectangle([80, 60, 220, 160], fill=(255, 0, 255))
            im2.save(p_bad)

            audit = sse._raster_series_consistency([p_clean, p_bad], locked_palette={"#0072b2", "#ffffff", "#000000"})
            self.assertIn("panel_clipped_offpal.png", audit["border_clipping_panels"])
            self.assertNotIn("panel_clean.png", audit["border_clipping_panels"])
            self.assertEqual(audit["palette_alignment_by_panel"]["panel_clean.png"]["off_palette_dominant"], [])
            self.assertTrue(len(audit["palette_alignment_by_panel"]["panel_clipped_offpal.png"]["off_palette_dominant"]) >= 1)

    def test_image_model_request_includes_negative_constraints_and_anchor_dims(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            anchor = pathlib.Path(td) / "fig_a.png"
            Image.new("RGB", (1200, 800), (255, 255, 255)).save(anchor)
            req = sse._build_image_model_request(
                {"id": "fig_c", "required_paths": ["fig_c.png"], "output_png": "fig_c.png"},
                {"font_family": "DejaVu Sans", "stroke_width": 2, "corner_radius": 8, "background": "#FFFFFF", "palette": {"primary": "#0072B2"}},
                {"assets": {"reactor": {}}, "asset_files": []},
                [str(anchor)],
                "Draw reactor C matching anchor style.",
                anchor_raster_paths=[anchor],
            )
            self.assertEqual(req["target_dimensions"], [1200, 800])
            self.assertEqual(req["target_aspect_ratio"], 1.5)
            self.assertTrue(len(req["negative_constraints"]) >= 4)
            self.assertIn("Negative Constraints:", req["prompt"])
            self.assertIn("1200x800", req["prompt"])


if __name__ == "__main__":
    unittest.main()
