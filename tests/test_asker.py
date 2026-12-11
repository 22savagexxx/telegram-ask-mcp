import asyncio

import httpx
import pytest

from telegram_ask_mcp.asker import Answer, Asker
from telegram_ask_mcp.telegram import Telegram, TelegramError
from tests.conftest import CHAT_ID, TOKEN


async def test_tapping_an_option_answers_and_retires_the_buttons(api, telegram):
    api.on_send = lambda message_id: api.user_taps(message_id, "opt:1")

    answer = await Asker(telegram).ask("Deploy now?", ["Yes", "No"], timeout=2)

    assert answer == Answer("No", "button")
    assert api.sent[0]["reply_markup"]["inline_keyboard"] == [
        [{"text": "Yes", "callback_data": "opt:0"}],
        [{"text": "No", "callback_data": "opt:1"}],
    ]
    assert api.answered_callbacks == ["cb100"]
    assert api.edits[0]["text"] == "Deploy now?\n\n→ No"


async def test_a_typed_reply_answers_a_question_with_or_without_options(api, telegram):
    api.on_send = lambda _id: api.user_types("use the staging database")

    answer = await Asker(telegram).ask("Which database?", None, timeout=2)

    assert answer == Answer("use the staging database", "text")
    assert "reply_markup" not in api.sent[0]
    assert api.edits == []


async def test_messages_sent_before_the_question_are_not_taken_as_the_answer(api, telegram):
    api.user_types("an old message")
    api.on_send = lambda _id: api.user_types("the real answer")

    answer = await Asker(telegram).ask("Ready?", None, timeout=2)

    assert answer.text == "the real answer"


async def test_other_chats_and_other_messages_cannot_answer(api, telegram):
    def strangers_then_user(message_id):
        api.user_types("yes!!", chat_id=999)
        api.user_taps(message_id, "opt:0", chat_id=999)
        api.user_taps(message_id + 50, "opt:0")       # a button on some other message
        api.user_taps(message_id, "opt:7")            # an option that was never offered
        api.user_taps(message_id, "opt:1")

    api.on_send = strangers_then_user

    answer = await Asker(telegram).ask("Proceed?", ["Yes", "No"], timeout=2)

    assert answer == Answer("No", "button")


async def test_no_answer_times_out_and_retires_the_buttons(api, telegram):
    answer = await Asker(telegram).ask("Anyone there?", ["Yes"], timeout=0.05)

    assert answer is None
    assert api.edits[-1]["text"] == "Anyone there?\n\n(no answer in time)"


async def test_polling_never_waits_past_the_deadline(api, telegram):
    await Asker(telegram).ask("Quick one?", None, timeout=0.05)

    assert api.poll_timeouts and max(api.poll_timeouts) == 0


async def test_cancellation_retires_the_buttons(api, telegram):
    task = asyncio.create_task(Asker(telegram).ask("Wait for me?", ["Ok"], timeout=30))
    while not api.sent:
        await asyncio.sleep(0.005)
    task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await task
    assert api.edits[-1]["text"] == "Wait for me?\n\n(cancelled)"


async def test_concurrent_questions_are_asked_one_at_a_time(api, telegram):
    asker = Asker(telegram)
    replies = iter(["first answer", "second answer"])
    api.on_send = lambda _id: api.user_types(next(replies))

    one, two = await asyncio.gather(asker.ask("Q1", None, 2), asker.ask("Q2", None, 2))

    assert (one.text, two.text) == ("first answer", "second answer")
    assert [m["text"] for m in api.sent] == ["Q1", "Q2"]


async def test_too_many_options_are_rejected_before_anything_is_sent(api, telegram):
    with pytest.raises(ValueError, match="at most 8"):
        await Asker(telegram).ask("Pick", [str(i) for i in range(9)], timeout=1)
    assert api.sent == []


async def test_api_errors_carry_telegrams_description(api, telegram):
    api.fail_with = "Forbidden: bot was blocked by the user"
    with pytest.raises(TelegramError, match="bot was blocked"):
        await telegram.send_message("hi")


async def test_network_errors_never_include_the_bot_token():
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"cannot reach {request.url}")

    telegram = Telegram(TOKEN, CHAT_ID, httpx.AsyncClient(transport=httpx.MockTransport(refuse)))

    with pytest.raises(TelegramError) as caught:
        await telegram.send_message("hi")
    assert TOKEN not in str(caught.value)
    assert caught.value.__cause__ is None and caught.value.__suppress_context__
