"""Sending a question and waiting for the answer to it."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Any

from telegram_ask_mcp.telegram import Telegram

MAX_OPTIONS = 8


@dataclass(frozen=True)
class Answer:
    text: str
    # "button" when an option was tapped, "text" when the user typed a reply.
    via: str


class Asker:
    def __init__(self, telegram: Telegram) -> None:
        self._telegram = telegram
        # getUpdates hands each update to exactly one caller, so two questions
        # polling at once would steal each other's answers.
        self._lock = asyncio.Lock()

    async def ask(self, question: str, options: list[str] | None, timeout: float) -> Answer | None:
        """Ask and wait. Returns None if nobody answered within `timeout` seconds."""
        options = options or []
        if len(options) > MAX_OPTIONS:
            raise ValueError(f"at most {MAX_OPTIONS} options are supported")
        async with self._lock:
            # Anything already queued was written before this question existed.
            offset = await self._telegram.latest_update_id() + 1
            buttons = [(label, f"opt:{index}") for index, label in enumerate(options)]
            message_id = await self._telegram.send_message(question, buttons or None)
            deadline = time.monotonic() + timeout
            try:
                while (remaining := deadline - time.monotonic()) > 0:
                    # Never poll past the deadline, or a 10 s question could hang for 20.
                    for update in await self._telegram.get_updates(offset, wait=remaining):
                        offset = update["update_id"] + 1
                        answer = await self._match(update, message_id, options)
                        if answer:
                            if options:
                                await self._telegram.clear_buttons(message_id, f"{question}\n\n→ {answer.text}")
                            return answer
            except asyncio.CancelledError:
                await self._close(message_id, question, options, "cancelled")
                raise
            await self._close(message_id, question, options, "no answer in time")
            return None

    async def _close(self, message_id: int, question: str, options: list[str], note: str) -> None:
        # Stale buttons would look answerable long after anyone is listening.
        if options:
            await self._telegram.clear_buttons(message_id, f"{question}\n\n({note})")

    async def _match(self, update: dict[str, Any], message_id: int, options: list[str]) -> Answer | None:
        """The answer carried by an update, if it is one, from the configured chat only."""
        chat_id = self._telegram.chat_id
        callback = update.get("callback_query")
        if callback:
            message = callback.get("message") or {}
            if message.get("chat", {}).get("id") != chat_id or message.get("message_id") != message_id:
                return None
            await self._telegram.answer_callback(callback["id"])
            kind, _, index = str(callback.get("data", "")).partition(":")
            if kind == "opt" and index.isdigit() and int(index) < len(options):
                return Answer(options[int(index)], "button")
            return None
        message = update.get("message") or {}
        text = message.get("text")
        if text and message.get("chat", {}).get("id") == chat_id:
            return Answer(text, "text")
        return None
