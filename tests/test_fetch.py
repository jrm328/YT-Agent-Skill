import importlib.util
import json
import os
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_module(name, rel_path):
    path = os.path.join(ROOT, rel_path)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


fetch_mod = load_module("fetch_mod", "tools/fetch.py")
swipe_mod = load_module("swipe_mod", "skills/yt-viral/swipe.py")


class TestFetchHelper(unittest.TestCase):
    def test_normalize_channel_url_handles_handles_ids_and_urls(self):
        self.assertEqual(
            fetch_mod.normalize_channel_url("@JeffGeerling", tab="videos"),
            "https://www.youtube.com/@JeffGeerling/videos",
        )
        self.assertEqual(
            fetch_mod.normalize_channel_url("https://www.youtube.com/@JeffGeerling/featured", tab="shorts"),
            "https://www.youtube.com/@JeffGeerling/shorts",
        )
        self.assertEqual(
            fetch_mod.normalize_channel_url("UCR-DXc1voovS8nhAvccRZhg", tab="videos"),
            "https://www.youtube.com/channel/UCR-DXc1voovS8nhAvccRZhg/videos",
        )

    def test_parse_flat_entries_produces_swipe_compatible_rows(self):
        ndjson = "\n".join([
            json.dumps({"id": "v1", "channel": "Lab", "title": "Why 90% of Backups Fail", "view_count": 90000, "duration": 610}),
            json.dumps({"id": "v2", "channel": "Lab", "title": "Server Tour 1", "view_count": 15000, "duration": 480}),
            json.dumps({"id": "v3", "channel": "Lab", "title": "Server Tour 2", "view_count": 14000, "duration": 520}),
            json.dumps({"id": "v4", "channel": "Lab", "title": "Server Tour 3", "view_count": 16000, "duration": 500}),
            json.dumps({"id": "v5", "channel": "Lab", "title": "[Private video]", "view_count": None, "duration": None}),
        ])
        rows = fetch_mod.parse_flat_entries(ndjson, fallback_channel="Lab", forced_short=False)
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[0]["url"], "https://www.youtube.com/watch?v=v1")
        self.assertFalse(rows[0]["is_short"])

        # Confirm swipe.py consumes the output directly without glue conversion
        outliers, thin, _ = swipe_mod.rank_outliers(rows, min_multiple=2.0)
        self.assertEqual(thin, [])
        self.assertEqual(len(outliers), 1)
        self.assertEqual(outliers[0]["title"], "Why 90% of Backups Fail")

    @mock.patch.object(fetch_mod, "require_ytdlp", return_value="/usr/local/bin/yt-dlp")
    def test_fetch_transcript_copies_generated_vtt(self, _mock_bin):
        def fake_runner(cmd, **kwargs):
            out_tmpl = cmd[cmd.index("-o") + 1]
            vtt_path = out_tmpl.replace("%(ext)s", "en.vtt")
            with open(vtt_path, "w", encoding="utf-8") as fh:
                fh.write("WEBVTT\n\n00:00.000 --> 00:02.000\nHello world\n")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        import subprocess
        with tempfile.TemporaryDirectory() as tmpdir:
            dest = os.path.join(tmpdir, "out.vtt")
            fetch_mod.fetch_transcript("https://youtu.be/abc123", dest, runner=fake_runner)
            self.assertTrue(os.path.exists(dest))
            with open(dest, encoding="utf-8") as fh:
                self.assertIn("Hello world", fh.read())

    def test_extract_comments_prioritizes_pinned_and_top_liked(self):
        info = {
            "comments": [
                {"id": "c1", "author": "@alice", "like_count": 12, "parent": "root", "is_pinned": False, "text": "Great"},
                {"id": "c2", "author": "@bob", "like_count": 150, "parent": "root", "is_pinned": False, "text": "Question about ZFS?"},
                {"id": "c3", "author": "@host", "like_count": 5, "parent": "root", "is_pinned": True, "text": "Links below"},
            ]
        }
        top = fetch_mod.extract_comments(info, limit=2)
        self.assertEqual([c["id"] for c in top], ["c3", "c2"])

    def test_parse_flat_entries_preserves_shorts_with_missing_view_count(self):
        entries = [
            {
                "id": "HGKKQiI3AVc",
                "title": "Hidden Supercar Cyberpunk 2077's take on the Batmobile",
                "url": "https://www.youtube.com/shorts/HGKKQiI3AVc",
                "view_count": None,
                "duration": None,
            },
            {
                "id": "8oxA_BXavY0",
                "title": "Pushing My Luck With the NCPD in Cyberpunk 2077",
                "url": "https://www.youtube.com/watch?v=8oxA_BXavY0",
                "view_count": 35,
                "duration": 376,
            },
        ]
        rows = fetch_mod.parse_flat_entries(entries, "ItsJustJoeGames", is_short=True)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["views"], 0)
        self.assertTrue(rows[0]["view_count_missing"])
        self.assertTrue(rows[0]["is_short"])
        self.assertEqual(rows[1]["views"], 35)
        self.assertFalse(rows[1]["view_count_missing"])


if __name__ == "__main__":
    unittest.main()