"""A stand-in for the Telegram Bot API, served through httpx's mock transport."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from telegram_ask_mcp.telegram import Telegram

CHAT_ID = 4242
TOKEN = "123456:SECRET-TOKEN"


class FakeTelegramApi:
    def __init__(self) -> None:
        self.updates: list[dict[str, Any]] = []
        self.sent: list[dict[str, Any]] = []       # sendMessage payloads
        self.edits: list[dict[str, Any]] = []      # editMessageText payloads
        self.documents: list[str] = []             # uploaded file names
        self.answered_callbacks: list[str] = []
        self.on_send: Callable[[int], None] | None = None  # called with each new message id
        self.fail_with: str | None = None
        self.poll_timeouts: list[int] = []
        self._next_update = 100
        self._next_message = 1

    # ---- what the "user" does

    def user_types(self, text: str, chat_id: int = CHAT_ID) -> None:
        self._push({"message": {"chat": {"id": chat_id}, "text": text}})

    def user_taps(self, message_id: int, data: str, chat_id: int = CHAT_ID) -> None:
        callback = {"id": f"cb{self._next_update}", "data": data, "message": {"chat": {"id": chat_id}, "message_id": message_id}}
        self._push({"callback_query": callback})

    def _push(self, update: dict[str, Any]) -> None:
        self.updates.append({"update_id": self._next_update, **update})
        self._next_update += 1

    # ---- the HTTP side

    async def handle(self, request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(0.001)  # yield, as a real long poll would
        method = request.url.path.rsplit("/", 1)[-1]
        if self.fail_with:
            return httpx.Response(200, json={"ok": False, "description": self.fail_with})
        if method == "sendDocument":
            body = request.content.decode(errors="replace")
            self.documents.append(body.split('filename="')[1].split('"')[0])
            return self._ok({"message_id": self._new_message_id()})
        payload = json.loads(request.content)
        if method == "sendMessage":
            self.sent.append(payload)
            message_id = self._new_message_id()
            if self.on_send:
                self.on_send(message_id)
            return self._ok({"message_id": message_id})
        if method == "getUpdates":
            offset = payload["offset"]
            if offset == -1:
                return self._ok(self.updates[-1:])
            self.poll_timeouts.append(payload["timeout"])
            return self._ok([u for u in self.updates if u["update_id"] >= offset])
        if method == "answerCallbackQuery":
            self.answered_callbacks.append(payload["callback_query_id"])
            return self._ok(True)
        if method == "editMessageText":
            self.edits.append(payload)
            return self._ok(True)
        raise AssertionError(f"unexpected Bot API method {method}")

    def _new_message_id(self) -> int:
        self._next_message += 1
        return self._next_message - 1

    @staticmethod
    def _ok(result: Any) -> httpx.Response:
        return httpx.Response(200, json={"ok": True, "result": result})


@pytest.fixture
def api() -> FakeTelegramApi:
    return FakeTelegramApi()


@pytest.fixture
def telegram(api: FakeTelegramApi) -> Telegram:
    client = httpx.AsyncClient(transport=httpx.MockTransport(api.handle))
    return Telegram(TOKEN, CHAT_ID, client)
