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
config_mod = load_module("config_mod", "tools/config.py")
memory_mod = load_module("memory_mod", "tools/memory.py")


class TestMediaAwareDeadair(unittest.TestCase):
    def test_parse_ffmpeg_signals_extracts_silences_and_scene_cuts(self):
        fake_log = "\n".join([
            "[silencedetect @ 0x1] silence_start: 2.05",
            "[silencedetect @ 0x1] silence_end: 5.80 | silence_duration: 3.75",
            "[Parsed_showinfo_1 @ 0x2] n:   0 pts:  12000 pts_time:8.400 pos:123",
            "[scdet @ 0x3] lavfi.scd.time: 12.250",
            "[silencedetect @ 0x1] silence_start: 18.00",
        ])
        signals = deadair_mod.parse_ffmpeg_signals(fake_log, fallback_end=20.0)
        self.assertEqual(signals["silences"], [(2.05, 5.80), (18.0, 20.0)])
        self.assertEqual(signals["scene_cuts"], [8.4, 12.25])

    def test_media_signals_protect_broll_and_active_audio_gaps(self):
        cues = [
            (0.0, 2.0, "Watch what happens when I plug the drive in"),
            # Gap 1: 2.0 -> 6.0 (silent + no scene cut -> true DEAD air)
            (6.0, 8.0, "Now look at the oscilloscope trace"),
            # Gap 2: 8.0 -> 12.0 (silent audio, BUT scene cut at 9.5s -> HOLD for B-roll)
            (12.0, 14.0, "And listen to the fan spin up"),
            # Gap 3: 14.0 -> 18.0 (no silence logged here -> active audio -> HOLD)
            (18.0, 20.0, "That sound means the controller failed"),
        ]
        signals = {
            "silences": [(1.9, 6.1), (7.9, 12.1)],
            "scene_cuts": [9.5],
        }
        res = deadair_mod.analyze_cues(cues, floor=0.5, media_signals=signals)
        dead_cuts = [c for c in res["cuts"] if c["kind"] == "DEAD"]
        self.assertEqual(len(dead_cuts), 1)
        self.assertAlmostEqual(dead_cuts[0]["start"], 2.25)
        self.assertAlmostEqual(dead_cuts[0]["end"], 5.75)
        self.assertEqual(len(res["holds"]), 2)


class TestPortableConfigAndMemory(unittest.TestCase):
    def test_config_respects_env_and_local_workspace_priority(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            env_dir = os.path.join(tmpdir, "custom_agent_home")
            old = os.environ.get("YT_SKILL_HOME")
            try:
                os.environ["YT_SKILL_HOME"] = env_dir
                info = config_mod.init_home()
                self.assertEqual(info["home"], env_dir)
                self.assertTrue(info["voice_exists"])
                self.assertTrue(info["history_exists"])
            finally:
                if old is None:
                    os.environ.pop("YT_SKILL_HOME", None)
                else:
                    os.environ["YT_SKILL_HOME"] = old

            # Without YT_SKILL_HOME, a workspace containing ./.youtube wins over ~/.claude/youtube
            ws_dir = os.path.join(tmpdir, "workspace")
            os.makedirs(os.path.join(ws_dir, ".youtube"))
            resolved = config_mod.resolve_home(cwd=ws_dir)
            self.assertEqual(resolved, os.path.join(ws_dir, ".youtube"))

    def test_memory_upserts_and_ranks_formulas_by_audience_metrics(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            data, hist_path = memory_mod.load_history(home=tmpdir)
            e1 = memory_mod.build_entry(
                title="Why 90% of Home Backups Fail",
                hook="90% of home backups fail the day you try to restore them.",
                fmt="long",
                ctr=8.2,
                ret30=71.0,
                views=65000,
            )
            e2 = memory_mod.build_entry(
                title="7 Home Lab Mistakes to Avoid",
                hook="Here are 7 things I broke in my home lab this year.",
                fmt="long",
                ctr=4.1,
                ret30=52.0,
                views=14000,
            )
            memory_mod.upsert_entry(data, e1)
            memory_mod.upsert_entry(data, e2)
            # Upsert update on existing title updates views without duplicating
            e1_update = memory_mod.build_entry(title="Why 90% of Home Backups Fail", views=80000)
            _, created = memory_mod.upsert_entry(data, e1_update)
            self.assertFalse(created)
            self.assertEqual(len(data["videos"]), 2)
            memory_mod.save_history(data, hist_path)

            summary = memory_mod.summarize_performance(data["videos"], fmt_filter="long")
            self.assertEqual(summary["baseline"]["count"], 2)
            top_formula = summary["formulas"][0]
            self.assertEqual(top_formula["formula"], "The Statistic")
            self.assertEqual(top_formula["median_views"], 80000)


if __name__ == "__main__":
    unittest.main()