"""MCP server: three tools for reaching a human on Telegram."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Annotated, Any

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations
from pydantic import Field

from telegram_ask_mcp.asker import MAX_OPTIONS, Asker
from telegram_ask_mcp.files import FileRefused, resolve_sendable
from telegram_ask_mcp.telegram import Telegram, TelegramError

INSTRUCTIONS = (
    "Reach the user on Telegram when they are away from the terminal. Use `notify` "
    "for one-way updates such as a finished task. Use `ask` when you are blocked on "
    "a decision only the user can make: it waits for their reply, so ask one clear "
    "question and offer options when the choices are known. Do not use `ask` for "
    "things you can find out yourself."
)
MAX_TIMEOUT = 3600


def build_server(telegram: Telegram, file_root: Path | None = None) -> MCPServer:
    server = MCPServer("telegram-ask", version="0.1.0", instructions=INSTRUCTIONS)
    asker = Asker(telegram)

    @server.tool(annotations=ToolAnnotations(read_only_hint=False, open_world_hint=True))
    async def notify(
        text: Annotated[str, Field(description="The message to send. Plain text, up to 4096 characters.")],
    ) -> dict[str, Any]:
        """Send the user a Telegram message without waiting for a reply."""
        try:
            return {"sent": True, "message_id": await telegram.send_message(text[:4096])}
        except TelegramError as exc:
            return {"sent": False, "error": str(exc)}

    @server.tool(annotations=ToolAnnotations(read_only_hint=False, open_world_hint=True))
    async def ask(
        question: Annotated[str, Field(description="One clear question, with the context needed to answer it from a phone.")],
        options: Annotated[
            list[str] | None,
            Field(description=f"Up to {MAX_OPTIONS} choices shown as buttons. The user can still type a free-text reply."),
        ] = None,
        timeout_seconds: Annotated[int, Field(ge=5, le=MAX_TIMEOUT, description="How long to wait for the answer.")] = 300,
    ) -> dict[str, Any]:
        """Ask the user a question on Telegram and wait for their answer.

        Returns `answered: true` with the answer, or `answered: false` if the
        user did not reply in time. A timeout is not a "no": do not treat it
        as approval or refusal.
        """
        try:
            answer = await asker.ask(question[:4096], options, float(timeout_seconds))
        except (TelegramError, ValueError) as exc:
            return {"answered": False, "error": str(exc)}
        if answer is None:
            return {"answered": False, "timed_out": True}
        return {"answered": True, "answer": answer.text, "via": answer.via}

    @server.tool(annotations=ToolAnnotations(read_only_hint=False, open_world_hint=True))
    async def send_file(
        path: Annotated[str, Field(description="File to send, relative to the configured file root.")],
        caption: Annotated[str, Field(description="Optional caption, up to 1024 characters.")] = "",
    ) -> dict[str, Any]:
        """Send the user a file, such as a report, a screenshot or a diff.

        Only files under the directory the user configured can be sent.
        """
        try:
            resolved = resolve_sendable(path, file_root)
            return {"sent": True, "message_id": await telegram.send_document(resolved, caption[:1024])}
        except (FileRefused, TelegramError) as exc:
            return {"sent": False, "error": str(exc)}

    return server


def main() -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id.lstrip("-").isdigit():
        # stdout carries the protocol, so the complaint goes to stderr.
        sys.exit("telegram-ask-mcp: set TELEGRAM_BOT_TOKEN and a numeric TELEGRAM_CHAT_ID")
    root = os.environ.get("TELEGRAM_FILE_ROOT", "").strip()
    build_server(Telegram(token, int(chat_id)), Path(root).expanduser() if root else None).run("stdio")


if __name__ == "__main__":
    main()
