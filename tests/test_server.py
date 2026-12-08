import pytest
from mcp import Client

from court_auction import server
from court_auction.client import COURT_CODES, BlockedError


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def fake_fetch(monkeypatch):
    calls = []

    def fetch(court, case_number, tab):
        calls.append((court, case_number, tab))
        return {"tab": tab, "court": court, "case": case_number}

    monkeypatch.setattr(server._client, "fetch_checked", fetch)
    return calls


@pytest.mark.anyio
async def test_tools_are_listed_with_court_enum():
    async with Client(server.mcp) as client:
        tools = {t.name: t for t in (await client.list_tools()).tools}
    assert set(tools) == {"list_courts", "get_case_info", "get_case_schedule", "get_case_documents"}
    court_schema = tools["get_case_info"].input_schema["properties"]["court"]
    assert court_schema["enum"] == list(COURT_CODES)
    assert tools["get_case_schedule"].annotations.read_only_hint is True


@pytest.mark.anyio
@pytest.mark.parametrize(
    "tool, tab",
    [
        ("get_case_info", "사건내역"),
        ("get_case_schedule", "기일내역"),
        ("get_case_documents", "문건/송달내역"),
    ],
)
async def test_case_tools_call_client(fake_fetch, tool, tab):
    async with Client(server.mcp) as client:
        result = await client.call_tool(tool, {"court": "수원지방법원", "case_number": "2024타경1"})
    assert not result.is_error
    assert result.structured_content == {"tab": tab, "court": "수원지방법원", "case": "2024타경1"}
    assert fake_fetch == [("수원지방법원", "2024타경1", tab)]


@pytest.mark.anyio
async def test_unknown_court_is_rejected_before_fetch(fake_fetch):
    async with Client(server.mcp) as client:
        result = await client.call_tool(
            "get_case_info", {"court": "없는법원", "case_number": "2024타경1"}
        )
    assert result.is_error
    assert fake_fetch == []


@pytest.mark.anyio
async def test_client_errors_become_tool_errors(monkeypatch):
    def blocked(*args, **kwargs):
        raise BlockedError("해당 IP는 차단되었습니다.")

    monkeypatch.setattr(server._client, "fetch_checked", blocked)
    async with Client(server.mcp) as client:
        result = await client.call_tool(
            "get_case_schedule", {"court": "수원지방법원", "case_number": "2024타경1"}
        )
    assert result.is_error
    assert "차단" in result.content[0].text


@pytest.mark.anyio
async def test_list_courts():
    async with Client(server.mcp) as client:
        result = await client.call_tool("list_courts", {})
    assert result.structured_content == {"result": list(COURT_CODES)}
