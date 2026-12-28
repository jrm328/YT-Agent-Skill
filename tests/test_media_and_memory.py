import contextlib
import glob
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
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

    @mock.patch.object(deadair_mod, "require_ffmpeg", return_value="/usr/local/bin/ffmpeg")
    def test_probe_media_signals_uses_modern_fps_mode_vfr(self, _mock_ff):
        seen_cmds = []

        def fake_runner(cmd, **kwargs):
            seen_cmds.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="[silencedetect @ 0x1] silence_start: 1.0\n")

        deadair_mod.probe_media_signals("clip.mp4", runner=fake_runner)
        deadair_mod.probe_media_signals("voice.wav", runner=fake_runner)

        video_cmd, audio_cmd = seen_cmds
        self.assertIn("-fps_mode", video_cmd)
        self.assertNotIn("-vsync", video_cmd)
        self.assertIn("-vn", audio_cmd)
        self.assertNotIn("-fps_mode", audio_cmd)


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

    def test_partial_log_update_preserves_format_date_and_hook_formula(self):
        with tempfile.TemporaryDirectory() as tmpdir, contextlib.redirect_stdout(io.StringIO()):
            memory_mod.main([
                "--home", tmpdir, "log",
                "--title", "I Let AI Edit for 30 Days",
                "--hook", "Everyone says post daily. I posted once a week and tripled the channel.",
                "--format", "short",
                "--date", "2026-05-01",
                "--ret30", "74.5",
            ])
            # Later partial analytics update omits --format, --date, and --hook
            memory_mod.main([
                "--home", tmpdir, "log",
                "--title", "I Let AI Edit for 30 Days",
                "--views", "125000",
                "--ctr", "9.4",
            ])
            data, _ = memory_mod.load_history(home=tmpdir)
            self.assertEqual(len(data["videos"]), 1)
            rec = data["videos"][0]
            self.assertEqual(rec["format"], "short")
            self.assertEqual(rec["published_at"], "2026-05-01")
            self.assertEqual(rec["formula"], "Contrarian Flip")
            self.assertEqual(rec["views"], 125000)
            self.assertEqual(rec["ctr"], 9.4)
            self.assertEqual(rec["retention_30s"], 74.5)

    def test_symlinked_tool_invocation_resolves_siblings(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            bin_dir = os.path.join(tmpdir, "bin")
            ws_dir = os.path.join(tmpdir, "workspace")
            os.makedirs(bin_dir)
            os.makedirs(os.path.join(ws_dir, ".youtube"))

            cfg_link = os.path.join(bin_dir, "yt-config")
            swipe_link = os.path.join(bin_dir, "yt-swipe")
            os.symlink(os.path.join(ROOT, "tools", "config.py"), cfg_link)
            os.symlink(os.path.join(ROOT, "skills", "yt-viral", "swipe.py"), swipe_link)

            env = {k: v for k, v in os.environ.items() if k != "YT_SKILL_HOME"}
            proc = subprocess.run(
                [sys.executable, cfg_link, "init", "--json"],
                cwd=ws_dir,
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            info = json.loads(proc.stdout)
            self.assertEqual(os.path.realpath(info["home"]), os.path.realpath(os.path.join(ws_dir, ".youtube")))
            self.assertTrue(info["voice_exists"])

            sample_json = os.path.join(ws_dir, "collected.json")
            with open(sample_json, "w", encoding="utf-8") as fh:
                json.dump([
                    {"channel": "Lab", "title": "Why 90% of Backups Fail", "views": 90000, "duration": 600},
                    {"channel": "Lab", "title": "Update 1", "views": 10000, "duration": 500},
                    {"channel": "Lab", "title": "Update 2", "views": 11000, "duration": 510},
                    {"channel": "Lab", "title": "Update 3", "views": 9500, "duration": 490},
                ], fh)
            proc_swipe = subprocess.run(
                [sys.executable, swipe_link, sample_json, "--json"],
                cwd=ws_dir,
                capture_output=True,
                text=True,
                check=True,
            )
            out = json.loads(proc_swipe.stdout)
            self.assertEqual(len(out["outliers"]), 1)

    def test_plugin_manifests_and_skill_paths_are_valid(self):
        for rel in ("plugin.json", os.path.join(".claude-plugin", "plugin.json")):
            manifest_path = os.path.join(ROOT, rel)
            self.assertTrue(os.path.isfile(manifest_path), f"missing {rel}")
            with open(manifest_path, encoding="utf-8") as fh:
                manifest = json.load(fh)
            self.assertEqual(manifest["name"], "yt-agent-skill")

        with open(os.path.join(ROOT, "plugin.json"), encoding="utf-8") as fh:
            root_manifest = json.load(fh)
        logo_path = os.path.join(ROOT, root_manifest["logo"])
        self.assertTrue(os.path.isfile(logo_path))

        with open(os.path.join(ROOT, "skills", "yt-script", "hooks.json"), encoding="utf-8") as fh:
            hooks_doc = json.load(fh)
        self.assertEqual(len(hooks_doc["hooks"]), 25)
        self.assertIn("25 hook formulas", hooks_doc["note"])

        skill_files = sorted(glob.glob(os.path.join(ROOT, "skills", "yt-*", "SKILL.md")))
        self.assertEqual(len(skill_files), 11)
        for sf in skill_files:
            with open(sf, encoding="utf-8") as fh:
                text = fh.read()
            self.assertIsNone(
                re.search(r"python3\s+(?:tools|skills|\.\./)", text),
                f"non-portable relative python3 invocation found in {sf}",
            )


if __name__ == "__main__":
    unittest.main()