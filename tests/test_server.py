"""The tools, called through a real MCP client session in process."""

from mcp.client.client import Client

from telegram_ask_mcp.server import build_server


async def test_the_three_tools_are_listed_with_their_inputs(telegram):
    async with Client(build_server(telegram)) as client:
        tools = {t.name: t for t in (await client.list_tools()).tools}

    assert set(tools) == {"notify", "ask", "send_file"}
    assert tools["ask"].input_schema["required"] == ["question"]
    assert tools["ask"].input_schema["properties"]["timeout_seconds"]["maximum"] == 3600


async def test_notify_sends_to_the_configured_chat(api, telegram):
    async with Client(build_server(telegram)) as client:
        result = await client.call_tool("notify", {"text": "Build finished."})

    assert result.structured_content == {"sent": True, "message_id": 1}
    assert api.sent == [{"chat_id": 4242, "text": "Build finished."}]


async def test_ask_returns_the_answer(api, telegram):
    api.on_send = lambda message_id: api.user_taps(message_id, "opt:0")

    async with Client(build_server(telegram)) as client:
        result = await client.call_tool("ask", {"question": "Merge it?", "options": ["Merge", "Wait"]})

    assert result.structured_content == {"answered": True, "answer": "Merge", "via": "button"}


async def test_ask_reports_a_timeout_as_unanswered_not_as_an_error(api, telegram):
    async with Client(build_server(telegram)) as client:
        result = await client.call_tool("ask", {"question": "Hello?", "timeout_seconds": 5})

    assert not result.is_error
    assert result.structured_content == {"answered": False, "timed_out": True}


async def test_telegram_failures_come_back_as_results_the_model_can_read(api, telegram):
    api.fail_with = "Bad Request: chat not found"

    async with Client(build_server(telegram)) as client:
        result = await client.call_tool("notify", {"text": "hi"})

    assert result.structured_content == {"sent": False, "error": "sendMessage failed: Bad Request: chat not found"}


async def test_send_file_is_refused_without_a_root_and_works_inside_one(api, telegram, tmp_path):
    (tmp_path / "diff.patch").write_text("+ line")

    async with Client(build_server(telegram)) as client:
        refused = await client.call_tool("send_file", {"path": str(tmp_path / "diff.patch")})
    async with Client(build_server(telegram, file_root=tmp_path)) as client:
        sent = await client.call_tool("send_file", {"path": "diff.patch", "caption": "the fix"})
        escaped = await client.call_tool("send_file", {"path": "../../etc/hosts"})

    assert refused.structured_content["sent"] is False and "disabled" in refused.structured_content["error"]
    assert sent.structured_content == {"sent": True, "message_id": 1}
    assert api.documents == ["diff.patch"]
    assert escaped.structured_content["sent"] is False and "outside" in escaped.structured_content["error"]
