#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Telegram task-completion notifier for Claude Code (plugin edition).

Modes (first CLI arg):
  capture  -- UserPromptSubmit hook: record question/start/cwd/transcript offset.
  notify   -- Stop hook: compute duration + tokens, format, send, clear state.
  test     -- send a sample notification now (honors TELEGRAM_NOTIFY_DRYRUN).
  init     -- write user config (--token/--chat-id/--language/--timezone), then test.
  enable   -- set enabled=true in user config.
  disable  -- set enabled=false in user config.
  status   -- print current config (token masked) + last log lines.

Secrets/state/log live in the USER DATA DIR (default ~/.claude/telegram-notify,
override TELEGRAM_NOTIFY_HOME), never in the plugin dir. Always exits 0; errors
go to the log file, never to stdout (capture stdout would inject into the prompt).

Token accounting reads the session transcript JSONL: usage at .message.usage on
type=="assistant" lines, deduped by requestId (lines repeat usage), summed across
requestIds in the turn, sidechain lines excluded, only the bytes after the
captured offset counted.
"""

import argparse
import json
import os
import re
import sys
import time
import subprocess
import urllib.request
import urllib.parse
import urllib.error
from datetime import datetime, timezone, timedelta

DEFAULT_SKIP_PREFIXES = [
    "<task-notification",
    "<system-reminder",
    "<local-command-stdout",
    "<local-command-stderr",
]

LANGS = {
    "en": {
        "title": "✅ Task completed",
        "prompt": "❓ Prompt",
        "repo": "\U0001F4C1 Repo:",
        "platform": "\U0001F4BB Platform:",
        "start": "\U0001F550 Start:",
        "end": "\U0001F3C1 End:",
        "duration": "⏱️ Duration:",
        "token": "\U0001F522 Token:",
        "tok_io": "in {:,} · out {:,}",
        "tok_cache": "cache read {:,} · created {:,}",
        "no_message": "(no message)",
        "not_git": "(not a git repo)",
        "detached": "detached",
        "months": ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun",
                   "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
        "d_sec": "{}s", "d_min": "{}m {}s", "d_min0": "{}m",
        "d_hour": "{}h {}m", "d_hour0": "{}h",
    },
    "th": {
        "title": "✅ งานเสร็จแล้ว",
        "prompt": "❓ คำถาม",
        "repo": "\U0001F4C1 Repo:",
        "platform": "\U0001F4BB Platform:",
        "start": "\U0001F550 เริ่ม:",
        "end": "\U0001F3C1 เสร็จ:",
        "duration": "⏱️ ใช้เวลา:",
        "token": "\U0001F522 Token:",
        "tok_io": "เข้า {:,} · ออก {:,}",
        "tok_cache": "cache อ่าน {:,} · สร้าง {:,}",
        "no_message": "(ไม่มีข้อความ)",
        "not_git": "(ไม่ใช่ git repo)",
        "detached": "detached",
        "months": ["", "ม.ค.", "ก.พ.", "มี.ค.",
                   "เม.ย.", "พ.ค.", "มิ.ย.",
                   "ก.ค.", "ส.ค.", "ก.ย.",
                   "ต.ค.", "พ.ย.", "ธ.ค."],
        "d_sec": "{} วินาที",
        "d_min": "{} นาที {} วินาที",
        "d_min0": "{} นาที",
        "d_hour": "{} ชั่วโมง {} นาที",
        "d_hour0": "{} ชั่วโมง",
    },
}


# --------------------------------------------------------------------------- #
# locations (functions so TELEGRAM_NOTIFY_HOME is honored at call time)
# --------------------------------------------------------------------------- #
def data_home():
    env = os.environ.get("TELEGRAM_NOTIFY_HOME")
    if env:
        return os.path.expanduser(env)
    return os.path.join(os.path.expanduser("~"), ".claude", "telegram-notify")


def config_path():
    return os.path.join(data_home(), "config.json")


def state_dir():
    return os.path.join(data_home(), "state")


def log_path():
    return os.path.join(data_home(), "notify.log")


def state_path(session_id):
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", str(session_id))
    return os.path.join(state_dir(), safe + ".json")


# --------------------------------------------------------------------------- #
# small helpers
# --------------------------------------------------------------------------- #
def log(msg):
    try:
        lp = log_path()
        os.makedirs(os.path.dirname(lp), exist_ok=True)
        if os.path.exists(lp) and os.path.getsize(lp) > 1_000_000:
            with open(lp, "r", encoding="utf-8", errors="replace") as f:
                tail = f.read()[-200_000:]
            with open(lp, "w", encoding="utf-8") as f:
                f.write(tail)
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(lp, "a", encoding="utf-8") as f:
            f.write("[%s] %s\n" % (stamp, msg))
    except Exception:
        pass


def read_stdin_json():
    try:
        raw = sys.stdin.read()
        if not raw.strip():
            return {}
        return json.loads(raw)
    except Exception as e:
        log("could not parse stdin json: %r" % e)
        return {}


def load_config():
    try:
        with open(config_path(), "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_config(cfg):
    try:
        os.makedirs(data_home(), exist_ok=True)
        with open(config_path(), "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        os.chmod(config_path(), 0o600)
    except Exception as e:
        log("could not save config: %r" % e)


def prune_state(max_age_sec=86400):
    try:
        now = time.time()
        for name in os.listdir(state_dir()):
            p = os.path.join(state_dir(), name)
            try:
                if now - os.path.getmtime(p) > max_age_sec:
                    os.remove(p)
            except Exception:
                pass
    except Exception:
        pass


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def lang(cfg):
    return LANGS.get((cfg or {}).get("language", "en"), LANGS["en"])


# --------------------------------------------------------------------------- #
# formatting
# --------------------------------------------------------------------------- #
def get_tz(cfg):
    name = (cfg or {}).get("timezone")
    if not name:
        return datetime.now().astimezone().tzinfo  # system local time
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(name)
    except Exception:
        return timezone(timedelta(hours=7))


def fmt_dt(epoch, tz, L):
    dt = datetime.fromtimestamp(epoch, tz)
    return "%d %s %d, %02d:%02d:%02d" % (
        dt.day, L["months"][dt.month], dt.year, dt.hour, dt.minute, dt.second)


def fmt_duration(seconds, L):
    sec = int(round(max(0, seconds)))
    if sec < 60:
        return L["d_sec"].format(sec)
    m, s = divmod(sec, 60)
    if m < 60:
        return L["d_min"].format(m, s) if s else L["d_min0"].format(m)
    h, m = divmod(m, 60)
    return L["d_hour"].format(h, m) if m else L["d_hour0"].format(h)


def norm_question(prompt, L, limit=300):
    q = re.sub(r"\s+", " ", (prompt or "")).strip()
    if len(q) > limit:
        q = q[:limit].rstrip() + "…"
    return q or L["no_message"]


def is_system_turn(prompt, cfg):
    text = (prompt or "").strip()
    if not text:
        return True
    prefixes = (cfg or {}).get("skip_prompt_prefixes") or DEFAULT_SKIP_PREFIXES
    low = text.lower()
    return any(low.startswith(str(p).lower()) for p in prefixes)


# --------------------------------------------------------------------------- #
# data gathering
# --------------------------------------------------------------------------- #
def _git(cwd, args):
    try:
        r = subprocess.run(["git", "-C", cwd] + args,
                           capture_output=True, text=True, timeout=2)
        if r.returncode == 0:
            return r.stdout.strip()
    except Exception:
        pass
    return ""


def repo_display(cwd, L):
    cwd = cwd or os.getcwd()
    top = _git(cwd, ["rev-parse", "--show-toplevel"])
    if top:
        name = os.path.basename(top) or top
        branch = _git(cwd, ["rev-parse", "--abbrev-ref", "HEAD"]) or "?"
        if branch == "HEAD":
            branch = L["detached"]
        return "%s (%s)" % (name, branch)
    base = os.path.basename(os.path.normpath(cwd))
    return "%s %s" % (base, L["not_git"]) if base else cwd


def parse_tokens(transcript_path, offset):
    totals = {"input": 0, "output": 0, "cache_read": 0, "cache_create": 0}
    if not transcript_path or not os.path.exists(transcript_path):
        return totals, 0
    try:
        size = os.path.getsize(transcript_path)
        if offset > size or offset < 0:
            offset = 0
        with open(transcript_path, "rb") as f:
            f.seek(offset)
            raw = f.read().decode("utf-8", "replace")
    except Exception as e:
        log("parse_tokens read error: %r" % e)
        return totals, 0

    seen = {}
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except Exception:
            continue
        if obj.get("type") != "assistant":
            continue
        if obj.get("isSidechain") is True:
            continue
        msg = obj.get("message") or {}
        usage = msg.get("usage")
        if not isinstance(usage, dict):
            continue
        rid = obj.get("requestId") or msg.get("id") or obj.get("uuid") or id(obj)
        seen[rid] = usage

    for usage in seen.values():
        totals["input"] += usage.get("input_tokens") or 0
        totals["output"] += usage.get("output_tokens") or 0
        totals["cache_read"] += usage.get("cache_read_input_tokens") or 0
        totals["cache_create"] += usage.get("cache_creation_input_tokens") or 0

    grand = sum(totals.values())
    return totals, grand


# --------------------------------------------------------------------------- #
# message + send
# --------------------------------------------------------------------------- #
def build_message(prompt, repo, start_epoch, end_epoch, tz, totals, grand, L):
    if len(repo) > 120:
        repo = repo[:120].rstrip() + "…"
    lines = [
        "<b>%s</b>" % L["title"],
        "",
        "<b>%s</b>" % L["prompt"],
        "<blockquote>%s</blockquote>" % esc(norm_question(prompt, L)),
        "",
        "<b>%s</b> %s" % (L["repo"], esc(repo)),
        "<b>%s</b> Claude Code" % L["platform"],
        "<b>%s</b> %s" % (L["start"], fmt_dt(start_epoch, tz, L)),
        "<b>%s</b> %s" % (L["end"], fmt_dt(end_epoch, tz, L)),
        "<b>%s</b> %s" % (L["duration"], fmt_duration(end_epoch - start_epoch, L)),
        "",
    ]
    if grand > 0:
        lines += [
            "<b>%s</b> %s" % (L["token"], "{:,}".format(grand)),
            "   " + L["tok_io"].format(totals["input"], totals["output"]),
            "   " + L["tok_cache"].format(totals["cache_read"], totals["cache_create"]),
        ]
    else:
        lines.append("<b>%s</b> —" % L["token"])

    text = "\n".join(lines)
    if len(text) > 4096:
        cut = text.rfind("\n", 0, 4000)
        text = (text[:cut] if cut > 0 else text[:4000]) + "\n…"
    return text


def send_telegram(token, chat_id, text):
    url = "https://api.telegram.org/bot%s/sendMessage" % token
    payload = urllib.parse.urlencode({
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": "true",
    }).encode("utf-8")
    req = urllib.request.Request(url, data=payload, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            return True, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            return False, json.loads(e.read().decode("utf-8"))
        except Exception:
            return False, {"error_code": e.code, "description": str(e)}
    except Exception as e:
        return False, {"description": "request failed: %r" % e}


def send_with_migration(cfg, token, chat_id, text):
    ok, body = send_telegram(token, chat_id, text)
    if not ok:
        params = (body or {}).get("parameters") or {}
        new_id = params.get("migrate_to_chat_id")
        if new_id:
            log("chat %s migrated -> %s; updating config" % (chat_id, new_id))
            cfg["chat_id"] = str(new_id)
            save_config(cfg)
            ok, body = send_telegram(token, str(new_id), text)
    return ok, body


def deliver(cfg, text):
    token = os.environ.get("TELEGRAM_BOT_TOKEN") or cfg.get("bot_token", "")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID") or cfg.get("chat_id", "")
    if os.environ.get("TELEGRAM_NOTIFY_DRYRUN"):
        sys.stderr.write("--- DRYRUN (not sent) ---\n%s\n" % text)
        return True
    if not token or not chat_id:
        log("missing bot_token/chat_id; not sending")
        return False
    ok, body = send_with_migration(cfg, token, chat_id, text)
    if not ok:
        log("send failed: %s" % json.dumps(body, ensure_ascii=False)[:600])
    return ok


# --------------------------------------------------------------------------- #
# modes
# --------------------------------------------------------------------------- #
def cmd_capture(data):
    sid = data.get("session_id")
    if not sid:
        return
    cfg = load_config()
    if not cfg.get("enabled", True):
        return
    if is_system_turn(data.get("prompt", ""), cfg):
        log("capture: skipped non-user turn for session %s" % sid)
        try:
            os.remove(state_path(sid))
        except OSError:
            pass
        return
    tp = data.get("transcript_path", "") or ""
    offset = 0
    try:
        if tp and os.path.exists(tp):
            offset = os.path.getsize(tp)
    except Exception:
        offset = 0
    state = {
        "session_id": sid,
        "prompt": data.get("prompt", ""),
        "cwd": data.get("cwd", "") or "",
        "transcript_path": tp,
        "start_epoch": time.time(),
        "offset": offset,
    }
    try:
        os.makedirs(state_dir(), exist_ok=True)
        with open(state_path(sid), "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False)
    except Exception as e:
        log("capture write error: %r" % e)


def cmd_notify(data):
    cfg = load_config()
    if not cfg.get("enabled", True):
        return
    sid = data.get("session_id")
    if not sid:
        return
    sp = state_path(sid)
    if not os.path.exists(sp):
        log("notify: no state for session %s (skipping)" % sid)
        prune_state()
        return
    try:
        with open(sp, "r", encoding="utf-8") as f:
            state = json.load(f)
    except Exception as e:
        log("notify: bad state file: %r" % e)
        return

    tp = state.get("transcript_path") or data.get("transcript_path", "")
    cwd = state.get("cwd") or data.get("cwd", "")
    start_epoch = state.get("start_epoch", time.time())
    offset = state.get("offset", 0)
    end_epoch = time.time()

    L = lang(cfg)
    totals, grand = parse_tokens(tp, offset)
    repo = repo_display(cwd, L)
    tz = get_tz(cfg)
    text = build_message(state.get("prompt", ""), repo,
                         start_epoch, end_epoch, tz, totals, grand, L)
    deliver(cfg, text)

    try:
        os.remove(sp)
    except Exception:
        pass
    prune_state()


def cmd_test():
    cfg = load_config()
    L = lang(cfg)
    tz = get_tz(cfg)
    now = time.time()
    totals = {"input": 9752, "output": 19351,
              "cache_read": 214551, "cache_create": 38605}
    grand = sum(totals.values())
    sample = "Test notification to Telegram (test)" if L is LANGS["en"] \
        else "ทดสอบการแจ้งเตือน (test)"
    text = build_message(sample, repo_display(os.getcwd(), L),
                         now - 135, now, tz, totals, grand, L)
    ok = deliver(cfg, text)
    sys.stderr.write("test: %s\n" % ("sent ok" if ok else "FAILED (see notify.log)"))


def cmd_init(token, chat_id, language=None, tz=None, send_test=True):
    cfg = load_config()
    if token:
        cfg["bot_token"] = token
    if chat_id:
        cfg["chat_id"] = str(chat_id)
    cfg.setdefault("enabled", True)
    if language:
        cfg["language"] = language
    else:
        cfg.setdefault("language", "en")
    if tz is not None:
        cfg["timezone"] = tz
    cfg.setdefault("skip_prompt_prefixes", DEFAULT_SKIP_PREFIXES)
    save_config(cfg)
    if not (cfg.get("bot_token") and cfg.get("chat_id")):
        sys.stderr.write("init: bot_token and chat_id are required "
                         "(pass --token and --chat-id)\n")
        return
    if send_test:
        cmd_test()


def cmd_set_enabled(flag):
    cfg = load_config()
    cfg["enabled"] = bool(flag)
    save_config(cfg)
    sys.stderr.write("enabled = %s\n" % cfg["enabled"])


def cmd_status():
    cfg = load_config()
    tok = cfg.get("bot_token", "")
    masked = (tok[:6] + "…" + tok[-4:]) if len(tok) > 12 else ("set" if tok else "—")
    print("enabled  : %s" % cfg.get("enabled", True))
    print("language : %s" % cfg.get("language", "en"))
    print("timezone : %s" % (cfg.get("timezone") or "(system local)"))
    print("chat_id  : %s" % (cfg.get("chat_id") or "—"))
    print("token    : %s" % masked)
    print("config   : %s" % config_path())
    try:
        with open(log_path(), "r", encoding="utf-8", errors="replace") as f:
            tail = f.read().splitlines()[-5:]
        if tail:
            print("--- last log lines ---")
            for ln in tail:
                print(ln)
    except Exception:
        pass


def parse_init_args(argv):
    p = argparse.ArgumentParser(prog="telegram_notify.py init")
    p.add_argument("--token", default=os.environ.get("TELEGRAM_BOT_TOKEN"))
    p.add_argument("--chat-id", dest="chat_id",
                   default=os.environ.get("TELEGRAM_CHAT_ID"))
    p.add_argument("--language", default=None, choices=["en", "th"])
    p.add_argument("--timezone", default=None)
    p.add_argument("--no-test", dest="no_test", action="store_true")
    return p.parse_args(argv)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        if mode == "capture":
            cmd_capture(read_stdin_json())
        elif mode == "notify":
            cmd_notify(read_stdin_json())
        elif mode == "test":
            cmd_test()
        elif mode == "init":
            a = parse_init_args(sys.argv[2:])
            cmd_init(a.token, a.chat_id, a.language, a.timezone, not a.no_test)
        elif mode == "enable":
            cmd_set_enabled(True)
        elif mode == "disable":
            cmd_set_enabled(False)
        elif mode == "status":
            cmd_status()
        else:
            sys.stderr.write(
                "usage: telegram_notify.py "
                "{capture|notify|test|init|enable|disable|status}\n")
    except Exception as e:
        log("fatal in mode %r: %r" % (mode, e))
    sys.exit(0)


if __name__ == "__main__":
    main()
