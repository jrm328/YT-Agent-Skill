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


title_mod = load_module("title_mod", "skills/yt-package/title.py")
retention_mod = load_module("retention_mod", "skills/yt-retention/retention.py")
swipe_mod = load_module("swipe_mod", "skills/yt-viral/swipe.py")


class TestTitleLinter(unittest.TestCase):
    def test_four_word_thumbnail_is_flagged(self):
        res = title_mod.check("Why 90% of Home Backups Fail", thumb="CHECK YOUR DRIVE NOW")
        issue_keys = [k for k, _ in res["issues"]]
        self.assertIn("thumb-length", issue_keys)
        self.assertLess(res["score"], 100)

    def test_three_word_thumbnail_passes_length(self):
        res = title_mod.check("Why 90% of Home Backups Fail", thumb="CHECK YOUR DRIVE")
        issue_keys = [k for k, _ in res["issues"]]
        self.assertNotIn("thumb-length", issue_keys)

    def test_unicode_words_detect_duplicates_and_counts(self):
        res = title_mod.check("Cómo Ahorrar 50% en Café Especial", thumb="CAFÉ ESPECIAL HOY")
        issue_keys = [k for k, _ in res["issues"]]
        self.assertIn("duplicate", issue_keys)

    def test_cjk_thumbnail_token_count(self):
        res = title_mod.check("2026年バックエンド設計の真実", thumb="絶対にやるな")
        issue_keys = [k for k, _ in res["issues"]]
        self.assertIn("thumb-length", issue_keys)

    def test_punctuation_does_not_fake_three_letter_shouting(self):
        res = title_mod.check("90% of Teams Miss This: A! B! C!")
        issue_keys = [k for k, _ in res["issues"]]
        self.assertNotIn("shouting", issue_keys)


class TestRetentionAnalyzer(unittest.TestCase):
    def test_shorts_seconds_csv_is_not_treated_as_percent(self):
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8") as fh:
            fh.write("Video position (seconds),Audience retention (%)\n")
            for sec in range(0, 45, 5):
                val = 100.0 - sec * 0.8 if sec != 20 else 65.0
                fh.write(f"{sec},{val}\n")
            csv_path = fh.name
        try:
            rows, hint = retention_mod.load_csv_with_meta(csv_path)
            pct_axis = retention_mod.detect_pct_axis(rows, header_hint=hint)
            self.assertFalse(pct_axis)
            out = retention_mod.analyze(rows, pct_axis=pct_axis)
            self.assertEqual(out["axis"], "seconds")
            self.assertTrue(all(c["at_seconds"] is not None for c in out["cliffs"]))
        finally:
            os.remove(csv_path)

    def test_percent_axis_infers_duration_from_transcript_cues(self):
        rows = [(i * 10.0, 100.0 - i * 4.0 - (12.0 if i >= 3 else 0.0)) for i in range(11)]
        fake_cues = [(0.0, 10.0, "intro"), (55.0, 65.0, "here is the big sponsor segment"), (190.0, 200.0, "outro")]
        out = retention_mod.analyze(rows, duration=None, pct_axis=True, cues=fake_cues)
        self.assertTrue(len(out["cliffs"]) >= 1)
        self.assertIsNotNone(out["cliffs"][0]["at_seconds"])
        self.assertIn("sponsor", list(out["said"].values())[0])


class TestSwipeOutliers(unittest.TestCase):
    def test_shorts_do_not_distort_long_form_median(self):
        videos = [
            # 4 long-form videos: 3 around 10k, 1 outlier at 45k (4.5x long-form median)
            {"channel": "Lab", "title": "Why 90% of Home Labs Fail", "views": 45000, "duration": 620},
            {"channel": "Lab", "title": "Home Server Update 1", "views": 10000, "duration": 540},
            {"channel": "Lab", "title": "Home Server Update 2", "views": 10000, "duration": 480},
            {"channel": "Lab", "title": "Home Server Update 3", "views": 9500, "duration": 510},
            # 5 high-view Shorts around 200k that would hide the 45k long-form outlier if pooled
            {"channel": "Lab", "title": "Quick Tip 1", "views": 200000, "duration": 35},
            {"channel": "Lab", "title": "Quick Tip 2", "views": 210000, "duration": 40},
            {"channel": "Lab", "title": "Quick Tip 3", "views": 195000, "duration": 28},
            {"channel": "Lab", "title": "Quick Tip 4", "views": 205000, "duration": 45},
            {"channel": "Lab", "title": "Quick Tip 5", "views": 190000, "duration": 50},
        ]
        outliers, thin, _ = swipe_mod.rank_outliers(videos, min_multiple=2.0)
        self.assertEqual(thin, [])
        titles = [o["title"] for o in outliers]
        self.assertIn("Why 90% of Home Labs Fail", titles)


if __name__ == "__main__":
    unittest.main()