# -*- coding: utf-8 -*-
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
HOOKS = os.path.join(os.path.dirname(HERE), "hooks")
sys.path.insert(0, HOOKS)

import telegram_notify as tn  # noqa: E402

FIXTURE = os.path.join(HERE, "fixtures", "transcript.jsonl")
TZ7 = timezone(timedelta(hours=7))


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["TELEGRAM_NOTIFY_HOME"] = self._tmp.name
        for k in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "TELEGRAM_NOTIFY_DRYRUN"):
            os.environ.pop(k, None)

    def tearDown(self):
        self._tmp.cleanup()
        for k in ("TELEGRAM_NOTIFY_HOME", "TELEGRAM_NOTIFY_DRYRUN",
                  "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
            os.environ.pop(k, None)


class TestPaths(Base):
    def test_data_home_honors_env(self):
        self.assertEqual(tn.data_home(), self._tmp.name)

    def test_config_roundtrip_and_chmod(self):
        tn.save_config({"bot_token": "a", "chat_id": "b", "enabled": True})
        self.assertEqual(tn.load_config()["bot_token"], "a")
        mode = oct(os.stat(tn.config_path()).st_mode & 0o777)
        self.assertEqual(mode, "0o600")


class TestFormatting(Base):
    def test_fmt_duration_en(self):
        L = tn.LANGS["en"]
        self.assertEqual(tn.fmt_duration(45, L), "45s")
        self.assertEqual(tn.fmt_duration(135, L), "2m 15s")
        self.assertEqual(tn.fmt_duration(120, L), "2m")
        self.assertEqual(tn.fmt_duration(3600, L), "1h")
        self.assertEqual(tn.fmt_duration(3660, L), "1h 1m")

    def test_fmt_duration_th(self):
        L = tn.LANGS["th"]
        self.assertEqual(tn.fmt_duration(45, L), "45 วินาที")
        self.assertEqual(tn.fmt_duration(135, L), "2 นาที 15 วินาที")

    def test_fmt_dt_en_and_th(self):
        epoch = datetime(2026, 6, 16, 14, 9, 33, tzinfo=TZ7).timestamp()
        self.assertEqual(tn.fmt_dt(epoch, TZ7, tn.LANGS["en"]), "16 Jun 2026, 14:09:33")
        self.assertEqual(tn.fmt_dt(epoch, TZ7, tn.LANGS["th"]),
                         "16 มิ.ย. 2026, 14:09:33")

    def test_norm_question(self):
        L = tn.LANGS["en"]
        self.assertEqual(tn.norm_question("  a\n\n b  ", L), "a b")
        self.assertEqual(tn.norm_question("", L), L["no_message"])
        self.assertTrue(tn.norm_question("x" * 500, L).endswith("…"))


class TestSystemTurn(Base):
    def test_skips_injected_and_empty(self):
        cfg = {}
        self.assertTrue(tn.is_system_turn("", cfg))
        self.assertTrue(tn.is_system_turn("<system-reminder> hi", cfg))
        self.assertTrue(tn.is_system_turn("<TASK-NOTIFICATION> x", cfg))
        self.assertFalse(tn.is_system_turn("please refactor foo", cfg))


class TestTokens(Base):
    def test_dedupe_and_sidechain(self):
        totals, grand = tn.parse_tokens(FIXTURE, 0)
        self.assertEqual(totals["input"], 110)
        self.assertEqual(totals["output"], 220)
        self.assertEqual(totals["cache_read"], 330)
        self.assertEqual(totals["cache_create"], 440)
        self.assertEqual(grand, 1100)

    def test_missing_file(self):
        totals, grand = tn.parse_tokens("/no/such/file", 0)
        self.assertEqual(grand, 0)


class TestMessage(Base):
    def test_build_message_en(self):
        s = datetime(2026, 6, 16, 14, 9, 33, tzinfo=TZ7).timestamp()
        totals = {"input": 9752, "output": 19351,
                  "cache_read": 214551, "cache_create": 38605}
        msg = tn.build_message("hello?", "app (main)", s, s + 135, TZ7,
                               totals, sum(totals.values()), tn.LANGS["en"])
        self.assertIn("✅ Task completed", msg)
        self.assertIn("in 9,752 · out 19,351", msg)
        self.assertIn("app (main)", msg)
        self.assertLessEqual(len(msg), 4096)

    def test_build_message_th_and_escape(self):
        s = datetime(2026, 6, 16, 14, 9, 33, tzinfo=TZ7).timestamp()
        totals = {"input": 1, "output": 2, "cache_read": 0, "cache_create": 0}
        msg = tn.build_message("a <b> & c", "r", s, s + 1, TZ7,
                               totals, 3, tn.LANGS["th"])
        self.assertIn("✅ งานเสร็จแล้ว", msg)
        self.assertIn("&lt;b&gt;", msg)
        self.assertIn("&amp;", msg)


class TestDeliver(Base):
    def test_missing_token_is_noop(self):
        self.assertFalse(tn.deliver({}, "hello"))

    def test_dryrun_returns_true(self):
        os.environ["TELEGRAM_NOTIFY_DRYRUN"] = "1"
        self.assertTrue(tn.deliver({"bot_token": "x", "chat_id": "y"}, "hello"))


class TestModes(Base):
    def test_init_writes_config_chmod(self):
        tn.cmd_init("tok123", "chat456", language="th", tz=None, send_test=False)
        cfg = tn.load_config()
        self.assertEqual(cfg["bot_token"], "tok123")
        self.assertEqual(cfg["chat_id"], "chat456")
        self.assertEqual(cfg["language"], "th")
        self.assertTrue(cfg["enabled"])
        self.assertEqual(oct(os.stat(tn.config_path()).st_mode & 0o777), "0o600")

    def test_enable_disable(self):
        tn.save_config({"enabled": True})
        tn.cmd_set_enabled(False)
        self.assertFalse(tn.load_config()["enabled"])
        tn.cmd_set_enabled(True)
        self.assertTrue(tn.load_config()["enabled"])

    def test_capture_then_notify_flow(self):
        os.environ["TELEGRAM_NOTIFY_DRYRUN"] = "1"
        tdir = self._tmp.name
        tpath = os.path.join(tdir, "transcript.jsonl")
        with open(tpath, "w") as f:
            f.write('{"type":"user"}\n')
        tn.save_config({"bot_token": "x", "chat_id": "y",
                        "enabled": True, "language": "en"})
        sid = "sess-1"
        tn.cmd_capture({"session_id": sid, "prompt": "do the thing",
                        "cwd": tdir, "transcript_path": tpath})
        self.assertTrue(os.path.exists(tn.state_path(sid)))
        with open(tpath, "a") as f:
            f.write('{"type":"assistant","requestId":"r1","message":{"usage":'
                    '{"input_tokens":5,"output_tokens":7,'
                    '"cache_read_input_tokens":0,"cache_creation_input_tokens":0}}}\n')
        tn.cmd_notify({"session_id": sid})
        self.assertFalse(os.path.exists(tn.state_path(sid)))

    def test_capture_skips_system_turn(self):
        tn.save_config({"enabled": True})
        sid = "sess-2"
        tn.cmd_capture({"session_id": sid, "prompt": "<system-reminder> x",
                        "cwd": self._tmp.name, "transcript_path": ""})
        self.assertFalse(os.path.exists(tn.state_path(sid)))


if __name__ == "__main__":
    unittest.main()
