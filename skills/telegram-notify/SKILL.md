---
name: telegram-notify
description: Set up, test, enable/disable, reconfigure, or debug the Telegram task-completion notifier for Claude Code. Use when the user wants Telegram notifications when Claude finishes a turn, or mentions the telegram-notify plugin.
---

# Telegram task-completion notifier

Sends a notification to a Telegram chat every time Claude Code finishes a turn
(1 turn = 1 message), via the plugin's `UserPromptSubmit` + `Stop` hooks. No
manual trigger needed once configured.

Per-user config/state/log live in `~/.claude/telegram-notify/` (override with
`TELEGRAM_NOTIFY_HOME`). The script is at `${CLAUDE_PLUGIN_ROOT}/hooks/telegram_notify.py`.

## First-time setup (guided)

The user needs a Telegram **bot token** (from @BotFather) and a **chat id** (the
group/channel/DM the bot will post to; the bot must be a member).

1. Ask the user for the bot token and chat id (one question at a time if needed).
2. Write the config and send a live test:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/hooks/telegram_notify.py" init \
  --token "<BOT_TOKEN>" --chat-id "<CHAT_ID>" --language en
```

3. Confirm the user received the test message. If not, run `status` and read the log.

To get a chat id: add the bot to the group, send a message, then open
`https://api.telegram.org/bot<TOKEN>/getUpdates` and read `result[].message.chat.id`.

## Manage

```bash
# send a sample message now
python3 "${CLAUDE_PLUGIN_ROOT}/hooks/telegram_notify.py" test
# preview without sending
TELEGRAM_NOTIFY_DRYRUN=1 python3 "${CLAUDE_PLUGIN_ROOT}/hooks/telegram_notify.py" test
# turn on / off
python3 "${CLAUDE_PLUGIN_ROOT}/hooks/telegram_notify.py" enable
python3 "${CLAUDE_PLUGIN_ROOT}/hooks/telegram_notify.py" disable
# show current config (token masked) + last log lines
python3 "${CLAUDE_PLUGIN_ROOT}/hooks/telegram_notify.py" status
```

## Config (`~/.claude/telegram-notify/config.json`, chmod 600)

| key | meaning |
|-----|---------|
| `bot_token` | Telegram bot token |
| `chat_id` | target chat id |
| `enabled` | master on/off (default true) |
| `language` | `en` (default) or `th` |
| `timezone` | IANA tz name, or null = system local |
| `skip_prompt_prefixes` | prompts starting with these tags are ignored (system/tool-injected turns) |

Secrets can also come from env `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` (override config).

## Debugging "no notification arrived"

- `status` → is `enabled` true? token/chat set?
- `cat ~/.claude/telegram-notify/notify.log`
- Notifications start from the **next** prompt after enabling (the first turn must `capture` a start time first).
- The bot must be a member of the target chat. If a group migrates to a supergroup, the script auto-updates `chat_id` and resends.
- Telegram caps messages at 4096 chars; long prompts are truncated.
