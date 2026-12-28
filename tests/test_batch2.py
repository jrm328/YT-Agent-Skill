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


deadair_mod = load_module("deadair_mod", "skills/yt-edit/deadair.py")
chapters_mod = load_module("chapters_mod", "skills/yt-chapters/chapters.py")
hookscore_mod = load_module("hookscore_mod", "skills/yt-script/hookscore.py")


class TestDeadairEDL(unittest.TestCase):
    def test_numeric_caption_lines_and_vtt_notes_are_handled(self):
        vtt = (
            "WEBVTT\n\n"
            "NOTE This comment must not leak into cues\n\n"
            "00:00.000 --> 00:02.000\n"
            "<c>The answer is</c>\n"
            "2026\n\n"
            "NOTE trailing note after cue\n"
            "should be ignored\n\n"
            "00:03.500 --> 00:05.000\n"
            "Next line here\n"
        )
        with tempfile.NamedTemporaryFile("w", suffix=".vtt", delete=False, encoding="utf-8") as fh:
            fh.write(vtt)
            path = fh.name
        try:
            cues = deadair_mod.load(path)
            self.assertEqual(len(cues), 2)
            self.assertEqual(cues[0][2], "The answer is 2026")
            self.assertEqual(cues[1][2], "Next line here")
        finally:
            os.remove(path)

    def test_overlapping_cuts_are_not_double_counted(self):
        merged = deadair_mod.merge_intervals([
            {"start": 10.0, "end": 14.0},
            {"start": 12.0, "end": 15.0},
            {"start": 20.0, "end": 21.5},
        ])
        self.assertAlmostEqual(merged, 6.5)

    def test_retake_across_intervening_filler_is_detected(self):
        cues = [
            (0.0, 2.0, "Your backup drive is failing right now"),
            (2.1, 2.6, "um"),
            (2.7, 5.2, "Your backup drive is failing silently every week"),
        ]
        res = deadair_mod.analyze_cues(cues, floor=0.45)
        kinds = [c["kind"] for c in res["cuts"]]
        self.assertIn("FILLER", kinds)
        self.assertIn("REPEAT", kinds)


class TestChaptersGenerator(unittest.TestCase):
    def test_chapters_start_at_00_00_and_preserve_three_letter_tech_acronyms(self):
        cues = [
            (0.5, 4.0, "Welcome to our NAS setup guide"),
            (4.2, 12.0, "First configure your NAS storage pool"),
            (15.0, 22.0, "Now enable SSH access on the server"),
            (22.5, 30.0, "Lock down SSH keys and firewall ports"),
            (34.0, 41.0, "Finally schedule SQL database snapshots"),
            (41.5, 50.0, "Verify every SQL backup restores cleanly"),
        ]
        res = chapters_mod.generate_chapters(cues, target=3, min_len=10.0)
        self.assertTrue(res["valid"])
        self.assertEqual(res["chapters"][0]["label"], "00:00")
        all_titles = " ".join(c["draft_title"] for c in res["chapters"])
        self.assertTrue(any(term in all_titles for term in ("NAS", "SSH", "SQL")))


class TestHookScore(unittest.TestCase):
    def test_currency_and_percentage_count_as_concrete_specificity(self):
        base = hookscore_mod.specificity("You are losing money on cloud backups right now.")
        with_dollar = hookscore_mod.specificity("You are losing $400 on cloud backups right now.")
        with_pct = hookscore_mod.specificity("90% of home backups fail when you restore them.")
        self.assertGreater(with_dollar, base)
        self.assertGreater(with_pct, 50)

    def test_long_format_allows_longer_cold_open_without_brevity_collapse(self):
        long_hook = (
            "Three months ago one bad firmware update wiped two terabytes of client footage "
            "from my primary RAID array, and when I reached for my offsite backup I found out "
            "why ninety percent of home lab recovery plans fail under pressure."
        )
        short_parts, _, _, _ = hookscore_mod.score(long_hook, fmt="short")
        essay_parts, _, _, _ = hookscore_mod.score(long_hook, fmt="essay")
        self.assertLess(short_parts["BREVITY"], 30)
        self.assertEqual(essay_parts["BREVITY"], 100)

    def test_american_analyze_matches_teardown_formula(self):
        formula, hits = hookscore_mod.classify("I analyzed 50 viral tech videos to see why they clicked.")
        self.assertEqual(formula, "The Teardown")
        self.assertGreaterEqual(hits, 1)


if __name__ == "__main__":
    unittest.main()