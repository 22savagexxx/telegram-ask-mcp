"""The handful of Bot API calls this server needs, over plain HTTP.

A bot framework would bring its own polling loop and dispatcher. This server
polls only while a question is open, so it talks to the API directly.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx

API_ROOT = "https://api.telegram.org"
# Long-poll duration. Kept short so a cancelled tool call is noticed quickly.
POLL_SECONDS = 20


class TelegramError(RuntimeError):
    pass


class Telegram:
    def __init__(self, token: str, chat_id: int, client: httpx.AsyncClient | None = None) -> None:
        self.chat_id = chat_id
        self._base = f"{API_ROOT}/bot{token}"
        self._client = client or httpx.AsyncClient(timeout=POLL_SECONDS + 10)

    async def _call(self, method: str, **kwargs: Any) -> Any:
        try:
            response = await self._client.post(f"{self._base}/{method}", **kwargs)
            body = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            # The request URL contains the bot token, so the original error is not re-raised.
            raise TelegramError(f"{method} failed: {type(exc).__name__}") from None
        if not body.get("ok"):
            raise TelegramError(f"{method} failed: {body.get('description', 'unknown error')}")
        return body["result"]

    async def send_message(self, text: str, buttons: list[tuple[str, str]] | None = None) -> int:
        payload: dict[str, Any] = {"chat_id": self.chat_id, "text": text}
        if buttons:
            payload["reply_markup"] = {
                "inline_keyboard": [[{"text": label, "callback_data": data}] for label, data in buttons]
            }
        return (await self._call("sendMessage", json=payload))["message_id"]

    async def send_document(self, path: Path, caption: str = "") -> int:
        with path.open("rb") as handle:
            result = await self._call(
                "sendDocument",
                data={"chat_id": str(self.chat_id), "caption": caption},
                files={"document": (path.name, handle)},
            )
        return result["message_id"]

    async def latest_update_id(self) -> int:
        """Id of the newest queued update, or 0. Used to ignore everything sent before a question."""
        updates = await self._call("getUpdates", json={"offset": -1, "timeout": 0})
        return updates[-1]["update_id"] if updates else 0

    async def get_updates(self, offset: int, wait: float = POLL_SECONDS) -> list[dict[str, Any]]:
        """Long-poll for updates from `offset` on, for at most `wait` seconds."""
        timeout = int(max(0, min(wait, POLL_SECONDS)))
        return await self._call(
            "getUpdates",
            json={"offset": offset, "timeout": timeout, "allowed_updates": ["message", "callback_query"]},
        )

    async def answer_callback(self, callback_id: str) -> None:
        await self._call("answerCallbackQuery", json={"callback_query_id": callback_id})

    async def clear_buttons(self, message_id: int, text: str) -> None:
        await self._call("editMessageText", json={"chat_id": self.chat_id, "message_id": message_id, "text": text})
