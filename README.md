# claude-telegram-notify

[![tests](https://github.com/siriphonNott/claude-telegram-notify/actions/workflows/test.yml/badge.svg)](https://github.com/siriphonNott/claude-telegram-notify/actions/workflows/test.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![python: 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)](https://www.python.org/)

A **Claude Code plugin** that sends a task-completion notification to **Telegram**
every time Claude finishes a turn — with the prompt, repo/branch, elapsed time,
and token usage. Bilingual (**English / Thai**), zero runtime dependencies
(Python 3 standard library only), and your secrets never leave your machine.

> Start a long task, walk away, and get pinged on your phone the moment Claude
> is done — with exactly how long it took and how many tokens it cost.

```
✅ Task completed

❓ Prompt
▍ refactor the auth module and add tests

📁 Repo: my-app (main)
💻 Platform: Claude Code
🕐 Start: 16 Jun 2026, 14:09:33
🏁 End: 16 Jun 2026, 14:11:48
⏱️ Duration: 2m 15s

🔢 Token: 282,259
   in 9,752 · out 19,351
   cache read 214,551 · created 38,605
```

---

## Table of contents

- [Features](#features)
- [Requirements](#requirements)
- [Quick start](#quick-start)
- [Step 1 — Create a Telegram bot](#step-1--create-a-telegram-bot)
- [Step 2 — Get your chat id](#step-2--get-your-chat-id)
- [Step 3 — Install the plugin](#step-3--install-the-plugin)
- [Commands](#commands)
- [Configuration](#configuration)
- [How it works](#how-it-works)
- [Privacy & security](#privacy--security)
- [Troubleshooting](#troubleshooting)
- [Updating & uninstalling](#updating--uninstalling)
- [Manual install (without the plugin system)](#manual-install-without-the-plugin-system)
- [Development](#development)
- [FAQ](#faq)
- [License](#license)
- [ภาษาไทย](#ภาษาไทย)

---

## Features

- 🔔 **Automatic** — fires on Claude Code's `UserPromptSubmit` + `Stop` hooks; no manual trigger.
- ⏱️ **Useful payload** — prompt, repo + branch, start/end time, duration, and full token breakdown (input / output / cache read / cache created).
- 🌍 **Bilingual** — English (default) or Thai, switchable with one config key.
- 🔒 **Private by design** — your bot token and chat id live only in `~/.claude/telegram-notify/config.json` (chmod `600`); nothing is ever committed or sent anywhere except Telegram.
- 🪶 **Zero dependencies** — pure Python 3 standard library.
- 🛡️ **Safe** — the hook script *always* exits 0, so it can never block, slow, or interrupt Claude; all errors go to a log file.
- 🤫 **Smart filtering** — skips system/tool-injected turns and empty prompts, so you only get pinged for real work.

## Requirements

- **Claude Code** with plugins enabled
- **Python 3.9+** available on your `PATH` as `python3`
- A **Telegram bot token** and a **chat id** (both free — see steps below)

## Quick start

```text
/plugin marketplace add siriphonNott/claude-telegram-notify
/plugin install telegram-notify@claude-telegram-notify
/telegram-notify setup
```

Then send a message — you'll get a Telegram ping when Claude finishes the next turn.
If you don't have a bot/chat id yet, do Steps 1–2 first.

---

## Step 1 — Create a Telegram bot

1. Open Telegram and start a chat with **[@BotFather](https://t.me/BotFather)**.
2. Send `/newbot` and follow the prompts (choose a name and a username ending in `bot`).
3. BotFather replies with an **HTTP API token** that looks like:
   ```
   123456789:AAEhBOweik9ai2h1A8t3v4...
   ```
   Keep this private — it controls your bot.

## Step 2 — Get your chat id

The bot posts to **one chat** (a group, a channel, or your own DM). Pick where you
want notifications and grab that chat's id.

**For a group (recommended):**
1. Create a group (or use an existing one) and **add your bot as a member**.
2. Send any message in the group.
3. Open this URL in a browser (replace `<TOKEN>`):
   ```
   https://api.telegram.org/bot<TOKEN>/getUpdates
   ```
4. Find `"chat":{"id":-1001234567890,...}` — that number (including the leading `-`) is your `chat_id`.

**For your own DM:** start a chat with your bot, send `/start`, then use the same
`getUpdates` URL and read the positive `id` under `"chat"`.

**For a channel:** add the bot as an admin, post a message, and read the channel's
`-100…` id from `getUpdates`.

> Tip: if `getUpdates` is empty, send a fresh message to the chat and reload — Telegram
> only returns recent updates.

## Step 3 — Install the plugin

```text
/plugin marketplace add siriphonNott/claude-telegram-notify
/plugin install telegram-notify@claude-telegram-notify
/telegram-notify setup
```

- `marketplace add` registers this repo as a plugin source.
- `install` enables the plugin and **auto-wires the hooks** — no editing of `settings.json`.
- `setup` asks for your **bot token** and **chat id**, writes them to
  `~/.claude/telegram-notify/config.json` (chmod `600`), and sends a **live test message**.

Notifications begin on your **next** prompt (the first turn needs to record a start
time before it can report).

---

## Commands

Run these in Claude Code:

| Command | What it does |
|---|---|
| `/telegram-notify setup` | Guided first-time setup (token + chat id) and a test message |
| `/telegram-notify test` | Send a sample notification right now |
| `/telegram-notify on` | Enable notifications |
| `/telegram-notify off` | Disable notifications (config kept) |
| `/telegram-notify status` | Show current config (token masked) + recent log lines |

Under the hood these map to the script (`${CLAUDE_PLUGIN_ROOT}/hooks/telegram_notify.py`)
modes `init`, `test`, `enable`, `disable`, `status`. You can also run it directly, e.g.
to preview without sending:

```bash
TELEGRAM_NOTIFY_DRYRUN=1 python3 "$PLUGIN/hooks/telegram_notify.py" test
```

## Configuration

Stored at `~/.claude/telegram-notify/config.json` (override the directory with the
`TELEGRAM_NOTIFY_HOME` environment variable):

| Key | Meaning | Default |
|---|---|---|
| `bot_token` | Telegram bot token from BotFather | — |
| `chat_id` | Target chat id (group `-100…`, DM positive id, etc.) | — |
| `enabled` | Master on/off switch | `true` |
| `language` | `en` or `th` | `en` |
| `timezone` | IANA name (e.g. `Asia/Bangkok`), or `null` for the system's local time | `null` |
| `skip_prompt_prefixes` | Prompts starting with any of these tags are ignored (system/tool-injected turns) | the four tags below |

Default `skip_prompt_prefixes`:
`<task-notification`, `<system-reminder`, `<local-command-stdout`, `<local-command-stderr`.

See [`config.example.json`](config.example.json) for a copy-paste template.

**Environment overrides** (handy for CI or shared machines):
`TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` take precedence over the config file.

### Switch language to Thai

Set `"language": "th"` in the config, or re-run setup with
`init --language th`. Example Thai output:

```
✅ งานเสร็จแล้ว

❓ คำถาม
▍ refactor the auth module

📁 Repo: my-app (main)
💻 Platform: Claude Code
🕐 เริ่ม: 16 มิ.ย. 2026, 14:09:33
🏁 เสร็จ: 16 มิ.ย. 2026, 14:11:48
⏱️ ใช้เวลา: 2 นาที 15 วินาที

🔢 Token: 282,259
   เข้า 9,752 · ออก 19,351
   cache อ่าน 214,551 · สร้าง 38,605
```

## How it works

Two plugin hooks call one Python script:

| Hook | Mode | Action |
|---|---|---|
| `UserPromptSubmit` | `capture` | Records the prompt, start time, working directory, and the transcript's current byte offset into a per-session state file. |
| `Stop` | `notify` | Reads the state, computes duration + token usage for the turn, formats the message, sends it to Telegram, and clears the state. |

**Token accounting** reads the session transcript (JSONL): it sums `message.usage`
on `assistant` lines appended after the captured offset, **dedupes by `requestId`**
(lines repeat the same usage), sums across all request ids in the turn (tool
round-trips create several), and **excludes sidechain/subagent lines**.

The script **always exits 0** and never writes to stdout in `capture` mode (stdout
there would be injected into your prompt). Errors are appended to
`~/.claude/telegram-notify/notify.log` (auto-trimmed). If a basic group is migrated
to a supergroup, the script catches Telegram's `migrate_to_chat_id`, updates the
config, and resends automatically.

## Privacy & security

- Your **bot token and chat id stay on your machine** — in `~/.claude/telegram-notify/config.json`, written with permissions `600` (owner-only).
- Nothing is committed to git: `config.json`, `state/`, and `*.log` are git-ignored, and `config.example.json` contains only placeholders.
- The only network call is to Telegram's official API (`api.telegram.org`) to send your notification.
- Anyone with your bot token can post as your bot — treat it like a password. If it leaks, run `/revoke` in BotFather.

## Troubleshooting

**No notification arrived**
- `/telegram-notify status` — is `enabled` true, and are the token/chat id set?
- `cat ~/.claude/telegram-notify/notify.log` for the last errors.
- Remember notifications start from the **next** prompt after enabling.
- Make sure the **bot is a member** of the target chat (and an admin for channels).

**`/telegram-notify test` fails**
- Re-check the token (no spaces) and chat id (groups start with `-100…`).
- Run a dry run to inspect the message without sending:
  `TELEGRAM_NOTIFY_DRYRUN=1 python3 "$PLUGIN/hooks/telegram_notify.py" test`

**Wrong time / timezone** — set `"timezone": "Asia/Bangkok"` (any IANA name) in the config.

**Message looks cut off** — Telegram caps messages at 4096 characters; very long prompts are truncated on purpose.

## Updating & uninstalling

- **Update:** `/plugin update telegram-notify@claude-telegram-notify` (your config in `~/.claude/telegram-notify/` is untouched by updates).
- **Disable temporarily:** `/telegram-notify off`.
- **Uninstall:** `/plugin uninstall telegram-notify@claude-telegram-notify`. To remove your settings too, delete `~/.claude/telegram-notify/`.

## Manual install (without the plugin system)

Prefer not to use plugins? You can run the script from a clone:

```bash
git clone https://github.com/siriphonNott/claude-telegram-notify.git
python3 claude-telegram-notify/hooks/telegram_notify.py init --token <TOKEN> --chat-id <CHAT_ID>
```

Then add two hooks to `~/.claude/settings.json` pointing `UserPromptSubmit` → `… capture`
and `Stop` → `… notify` at the script's absolute path (this is exactly what the plugin
does for you automatically). Secrets are still read from `~/.claude/telegram-notify/config.json`
or the `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` environment variables.

## Development

```bash
git clone https://github.com/siriphonNott/claude-telegram-notify.git
cd claude-telegram-notify
python3 -m unittest discover -s tests -v
```

The suite is pure `unittest` (no third-party packages) and runs in CI on Python 3.9
and 3.12 via GitHub Actions. Contributions are welcome — please keep the runtime
dependency-free and add tests for new behavior.

## FAQ

**Does this work outside Claude Code (claude.ai, the API)?**
No — it relies on Claude Code hooks, which only run in Claude Code (terminal, desktop, IDE).

**Does it send my code or conversation anywhere?**
No. It sends only the formatted notification (your prompt text, repo name, timing, token counts) to Telegram. It never uploads files or transcripts.

**Will it slow Claude down?**
No. The hook is a tiny script that exits immediately and can never block Claude.

**Can multiple sessions run at once?**
Yes — state is tracked per `session_id`, so concurrent sessions don't collide.

## License

MIT — see [LICENSE](LICENSE).

---

## ภาษาไทย

ปลั๊กอิน **Claude Code** ที่ส่งแจ้งเตือน "งานเสร็จแล้ว" เข้า **Telegram** อัตโนมัติ
ทุกครั้งที่ Claude ตอบจบ — พร้อมคำถาม, repo/branch, เวลาที่ใช้ และจำนวน token
รองรับ **สองภาษา (อังกฤษ/ไทย)**, ไม่ต้องลง dependency เพิ่ม (ใช้ Python 3 ล้วน) และ
**ความลับไม่หลุดออกจากเครื่องคุณ**

### ความสามารถ

- 🔔 ทำงานอัตโนมัติผ่าน hook — ไม่ต้องสั่งเอง
- ⏱️ บอกครบ: คำถาม, repo + branch, เวลาเริ่ม/เสร็จ, ระยะเวลา, token (เข้า/ออก/cache)
- 🌍 สลับภาษา en/th ได้ด้วย config เดียว
- 🔒 token + chat id เก็บที่ `~/.claude/telegram-notify/config.json` (สิทธิ์ 600) ไม่ขึ้น git
- 🛡️ สคริปต์ exit 0 เสมอ ไม่มีทางขัดจังหวะ Claude

### เตรียมก่อนติดตั้ง

1. **สร้างบอท:** ทักแชต **[@BotFather](https://t.me/BotFather)** → ส่ง `/newbot` → ได้ **token**
2. **หา chat id:** เพิ่มบอทเข้ากลุ่ม → ส่งข้อความสักครั้ง → เปิด
   `https://api.telegram.org/bot<TOKEN>/getUpdates` → อ่านเลข `chat.id` (กลุ่มขึ้นต้นด้วย `-100…`)

### ติดตั้ง

```text
/plugin marketplace add siriphonNott/claude-telegram-notify
/plugin install telegram-notify@claude-telegram-notify
/telegram-notify setup
```

`setup` จะถาม token + chat id แล้วเก็บไว้ที่ `~/.claude/telegram-notify/config.json`
(chmod 600 ไม่ขึ้น git) และส่งข้อความทดสอบให้ — การแจ้งเตือนจะเริ่มจาก **prompt ถัดไป**

### คำสั่งจัดการ

| คำสั่ง | ความหมาย |
|---|---|
| `/telegram-notify setup` | ตั้งค่าครั้งแรก + ส่ง test |
| `/telegram-notify test` | ส่งข้อความตัวอย่างทันที |
| `/telegram-notify on` / `off` | เปิด / ปิด |
| `/telegram-notify status` | ดูสถานะ (token ถูกปิดบัง) + log ล่าสุด |

### ตั้งค่าที่ใช้บ่อย

- **เปลี่ยนเป็นไทย:** ตั้ง `"language": "th"` ใน config
- **ตั้ง timezone:** เช่น `"timezone": "Asia/Bangkok"`
- **ปิดชั่วคราว:** `/telegram-notify off`

### แก้ปัญหาแจ้งเตือนไม่เข้า

- เช็ค `/telegram-notify status` ว่า `enabled` เป็น true และใส่ token/chat id แล้ว
- ดู log: `cat ~/.claude/telegram-notify/notify.log`
- บอทต้องเป็นสมาชิกกลุ่มเป้าหมาย และการแจ้งเตือนเริ่มจาก prompt ถัดไปหลังเปิด

ใช้งานได้เฉพาะใน Claude Code เท่านั้น (hook รันที่นั่น) และส่งเฉพาะข้อความแจ้งเตือนเข้า
Telegram — ไม่อัปโหลดไฟล์หรือบทสนทนาที่ไหนทั้งสิ้น

สัญญาอนุญาต: **MIT**
