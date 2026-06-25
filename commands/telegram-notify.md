---
description: Set up or manage Telegram task-completion notifications (setup|test|on|off|status)
---

The user ran `/telegram-notify $ARGUMENTS`. Map the first word of `$ARGUMENTS` to an action. Script path: `${CLAUDE_PLUGIN_ROOT}/hooks/telegram_notify.py`.

- `setup` (or empty): run the guided setup from the telegram-notify skill — ask for the bot token and chat id, then run `init --token <…> --chat-id <…>` and confirm the test message arrived.
- `test`: run `python3 "${CLAUDE_PLUGIN_ROOT}/hooks/telegram_notify.py" test`.
- `on`: run `... enable`.
- `off`: run `... disable`.
- `status`: run `... status` and show the output.

If the action is unrecognized, show this list.
