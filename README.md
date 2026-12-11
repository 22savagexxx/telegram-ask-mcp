# telegram-ask-mcp

An [MCP](https://modelcontextprotocol.io) server that lets an agent reach
you on Telegram: send an update, or ask a question and **wait for your
answer**.

Long agent runs stall on small decisions: *which of these two migrations?
is it fine to drop this table? the tests pass, open the PR?* With this
server the agent asks, your phone buzzes, you tap a button, and it carries
on.

```
agent → ask("The migration drops the legacy_users table (0 rows in
            staging, 14 in prod). Run it on prod?",
            options=["Run it", "Skip prod", "Stop here"])

phone →  [Run it]  [Skip prod]  [Stop here]

agent ← {"answered": true, "answer": "Skip prod", "via": "button"}
```

## Tools

| Tool | What it does |
|---|---|
| `notify(text)` | Sends a message and returns immediately. |
| `ask(question, options?, timeout_seconds?)` | Sends a question, optionally with up to 8 buttons, and waits for a tap or a typed reply. Default wait is 300 s, maximum one hour. |
| `send_file(path, caption?)` | Sends a file from a directory you have allowed. Off by default. |

A timeout comes back as `{"answered": false, "timed_out": true}`, and the
tool description tells the model that silence is neither a yes nor a no.

## Setup

1. Create a bot with [@BotFather](https://t.me/BotFather) and send it any
   message, so it is allowed to write to you.
2. Get your chat id from [@userinfobot](https://t.me/userinfobot).
3. Add the server to your MCP client:

```json
{
  "mcpServers": {
    "telegram": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/22savagexxx/telegram-ask-mcp", "telegram-ask-mcp"],
      "env": {
        "TELEGRAM_BOT_TOKEN": "123456:ABC...",
        "TELEGRAM_CHAT_ID": "123456789"
      }
    }
  }
}
```

For Claude Code:

```bash
claude mcp add telegram \
  -e TELEGRAM_BOT_TOKEN=123456:ABC... -e TELEGRAM_CHAT_ID=123456789 \
  -- uvx --from git+https://github.com/22savagexxx/telegram-ask-mcp telegram-ask-mcp
```

Set `TELEGRAM_FILE_ROOT=/path/to/dir` as well if you want `send_file`.

## What it will and will not do

- **One chat only.** Messages and button taps from any other chat are
  ignored, so adding the bot to a group does not let the group answer.
- **Only fresh answers count.** Anything sent before a question was asked
  is skipped, so yesterday's "yes" cannot approve today's question.
- **Buttons are retired** once a question is answered, times out or is
  cancelled, so a stale button cannot be tapped later.
- **Files stay put unless you say otherwise.** `send_file` refuses
  everything until `TELEGRAM_FILE_ROOT` is set, then refuses anything
  outside it, including symlinks that point outside.
- **The bot token stays out of error messages.** Bot API URLs contain the
  token, so network errors are reported without the underlying exception.

## Limits

- **Give it its own bot.** Telegram delivers each update to a single
  poller. If another program polls the same bot, the two will take each
  other's messages. A bot with a webhook set cannot be polled at all.
- **Questions are asked one at a time.** A second `ask` waits for the
  first to finish, since a typed reply cannot be matched to one of two open
  questions.
- **Your MCP client has its own tool timeout.** If it gives up on a tool
  call after, say, 60 seconds, a longer `timeout_seconds` will not help;
  raise the client's limit or ask with a shorter one.
- **Not tested against the live Bot API in CI.** The suite runs against an
  in-process stand-in for it, plus a real MCP client session.

## Development

```bash
pip install -e '.[dev]'
ruff check .
pytest
```

## License

MIT
