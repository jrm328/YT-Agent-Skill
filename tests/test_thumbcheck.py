import importlib.util
import os
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_module(name, rel_path):
    path = os.path.join(ROOT, rel_path)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


thumb_mod = load_module("thumb_mod", "skills/yt-package/thumbcheck.py")


def make_grid(w, h, bg=(25, 28, 36)):
    return [[bg for _ in range(w)] for _ in range(h)]


class TestThumbCheck(unittest.TestCase):
    def test_clean_hd_high_contrast_thumbnail_passes_and_writes_preview(self):
        # 1280x720 dark slate background with a bright yellow focal subject in upper-left
        grid = make_grid(1280, 720, bg=(24, 26, 34))
        for y in range(120, 480):
            for x in range(140, 620):
                grid[y][x] = (245, 210, 40)

        with tempfile.TemporaryDirectory() as tmpdir:
            img_path = os.path.join(tmpdir, "clean.png")
            prev_path = os.path.join(tmpdir, "mobile.png")
            thumb_mod.encode_png_rgb(img_path, grid)

            res = thumb_mod.check_thumbnail(
                img_path,
                preview_out=prev_path,
                title_text="Why 90% of Home Backups Fail",
                thumb_text="CHECK YOUR DRIVE",
            )
            issue_keys = [k for k, _ in res["issues"]]
            self.assertEqual(issue_keys, [])
            self.assertTrue(os.path.exists(prev_path))
            prev_meta = thumb_mod.read_image_meta(prev_path)
            self.assertEqual((prev_meta["width"], prev_meta["height"]), (168, 94))

    def test_low_contrast_and_wrong_aspect_ratio_are_flagged(self):
        # Square 500x500 flat mid-grey frame -> triggers aspect-ratio, resolution, and contrast
        grid = make_grid(500, 500, bg=(120, 122, 124))
        with tempfile.TemporaryDirectory() as tmpdir:
            img_path = os.path.join(tmpdir, "flat_square.png")
            thumb_mod.encode_png_rgb(img_path, grid)
            res = thumb_mod.check_thumbnail(img_path)
            issue_keys = [k for k, _ in res["issues"]]
            self.assertIn("aspect-ratio", issue_keys)
            self.assertIn("resolution", issue_keys)
            self.assertIn("contrast", issue_keys)

    def test_bottom_right_timestamp_badge_collision_is_flagged(self):
        # High-contrast checkerboard/text simulation packed into bottom-right corner
        grid = make_grid(640, 360, bg=(30, 30, 35))
        # Add clean solid bright block on left for overall contrast spread
        for y in range(60, 240):
            for x in range(60, 260):
                grid[y][x] = (240, 240, 240)
        # Pack sharp alternating stripes into bottom-right timestamp zone
        for y in range(300, 356):
            for x in range(520, 636):
                grid[y][x] = (250, 250, 250) if ((x // 3 + y // 3) % 2 == 0) else (10, 10, 10)

        with tempfile.TemporaryDirectory() as tmpdir:
            img_path = os.path.join(tmpdir, "badge_clash.png")
            thumb_mod.encode_png_rgb(img_path, grid)
            res = thumb_mod.check_thumbnail(img_path)
            issue_keys = [k for k, _ in res["issues"]]
            self.assertIn("badge-collision", issue_keys)

    def test_paired_title_violation_bubbles_into_thumbcheck(self):
        grid = make_grid(1280, 720, bg=(24, 26, 34))
        for y in range(120, 480):
            for x in range(140, 620):
                grid[y][x] = (245, 210, 40)
        with tempfile.TemporaryDirectory() as tmpdir:
            img_path = os.path.join(tmpdir, "clean.png")
            thumb_mod.encode_png_rgb(img_path, grid)
            res = thumb_mod.check_thumbnail(
                img_path,
                title_text="Why 90% of Home Backups Fail",
                thumb_text="HOME BACKUPS FAIL NOW",
            )
            issue_keys = [k for k, _ in res["issues"]]
            self.assertIn("pairing:duplicate", issue_keys)
            self.assertIn("pairing:thumb-length", issue_keys)

    def test_box_downscale_preserves_thin_stroke_missed_by_point_sampling(self):
        # At 1280->168, point sampling checks x=0, 7, 15...; a 2px vertical stroke at x=3..4 was previously invisible
        grid = make_grid(1280, 720, bg=(20, 20, 20))
        for y in range(100, 600):
            grid[y][3] = (250, 250, 250)
            grid[y][4] = (250, 250, 250)
        ds = thumb_mod.downscale_box(grid, 168, 94)
        col0_peak = max(ds[y][0][0] for y in range(len(ds)))
        self.assertGreater(col0_peak, 50)


if __name__ == "__main__":
    unittest.main()