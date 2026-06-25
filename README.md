# claude-telegram-notify

A Claude Code plugin that sends a **task-completion notification to Telegram**
every time Claude finishes a turn — with duration and token usage. Bilingual
(English / Thai), zero runtime dependencies (Python 3 stdlib only).

```
✅ Task completed

❓ Prompt
▍ refactor the auth module

📁 Repo: my-app (main)
💻 Platform: Claude Code
🕐 Start: 16 Jun 2026, 14:09:33
🏁 End: 16 Jun 2026, 14:11:48
⏱️ Duration: 2m 15s

🔢 Token: 282,259
   in 9,752 · out 19,351
   cache read 214,551 · created 38,605
```

## Requirements

- Claude Code with plugins enabled
- Python 3.9+ on PATH (`python3`)
- A Telegram bot token ([@BotFather](https://t.me/BotFather)) and a chat id

## Install

```text
/plugin marketplace add siriphonNott/claude-telegram-notify
/plugin install telegram-notify@claude-telegram-notify
/telegram-notify setup
```

`setup` asks for your bot token and chat id, saves them to
`~/.claude/telegram-notify/config.json` (chmod 600, never committed), and sends a
test message. Notifications begin on your next prompt.

## How it works

Two plugin hooks call one script:

| Hook | Action |
|------|--------|
| `UserPromptSubmit` | record the prompt, start time, cwd, and transcript offset |
| `Stop` | compute duration + tokens for the turn, format, send, clear state |

The script **always exits 0**, so it can never block or interrupt Claude; errors
go to `~/.claude/telegram-notify/notify.log`. Turns injected by the system/tools
(and empty prompts) are skipped.

## Configuration

`~/.claude/telegram-notify/config.json`:

| key | meaning | default |
|-----|---------|---------|
| `bot_token` | Telegram bot token | — |
| `chat_id` | target chat id | — |
| `enabled` | master on/off | `true` |
| `language` | `en` or `th` | `en` |
| `timezone` | IANA tz name, or `null` for system local | `null` |
| `skip_prompt_prefixes` | prompt prefixes to ignore | system/tool tags |

Override secrets with env `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID`. See
[`config.example.json`](config.example.json).

### Switch to Thai

Set `"language": "th"` in the config (or `/telegram-notify setup` then edit), or
run `init --language th`.

## Manage

```text
/telegram-notify test     # send a sample now
/telegram-notify on|off   # enable / disable
/telegram-notify status   # show config (token masked) + recent log
```

## Getting a chat id

Add the bot to your group, send any message, open
`https://api.telegram.org/bot<TOKEN>/getUpdates`, and read
`result[].message.chat.id`.

## Development

```bash
python3 -m unittest discover -s tests -v
```

## License

MIT — see [LICENSE](LICENSE).

---

## ภาษาไทย (สรุป)

ปลั๊กอิน Claude Code ที่ส่งแจ้งเตือน "งานเสร็จแล้ว" เข้า Telegram ทุกครั้งที่
Claude ตอบจบ (พร้อมเวลาที่ใช้ + จำนวน token) รองรับสองภาษา (อังกฤษ/ไทย) ไม่ต้องลง
dependency เพิ่ม

**ติดตั้ง**

```text
/plugin marketplace add siriphonNott/claude-telegram-notify
/plugin install telegram-notify@claude-telegram-notify
/telegram-notify setup
```

`setup` จะถาม bot token + chat id แล้วเก็บไว้ที่ `~/.claude/telegram-notify/config.json`
(chmod 600 ไม่ขึ้น git) และส่งข้อความทดสอบให้ การแจ้งเตือนจะเริ่มจาก prompt ถัดไป

**เปลี่ยนเป็นภาษาไทย:** ตั้ง `"language": "th"` ใน config

**คำสั่งจัดการ:** `/telegram-notify test | on | off | status`

token เก็บแยกในเครื่องผู้ใช้เสมอ ไม่มีทางหลุดขึ้น repo
