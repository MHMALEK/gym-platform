"""AI endpoints with a mocked OpenAI client: tool rounds, error mapping, bad JSON, MCP confirm."""

import json
from types import SimpleNamespace
from typing import Any

import httpx
import openai
import pytest

from app.core.config import settings
from app.services import ai_client


def _msg(content: str | None = None, tool_calls: list[tuple[str, dict]] | None = None) -> Any:
    tcs = None
    if tool_calls:
        tcs = [
            SimpleNamespace(id=f"call_{i}", function=SimpleNamespace(name=n, arguments=json.dumps(a)))
            for i, (n, a) in enumerate(tool_calls)
        ]
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content, tool_calls=tcs))])


class FakeCompletions:
    def __init__(self, replies: list[Any]):
        self.replies = list(replies)
        self.calls: list[dict[str, Any]] = []

    async def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


class FakeClient:
    def __init__(self, replies: list[Any]):
        self.chat = SimpleNamespace(completions=FakeCompletions(replies))

    def with_options(self, **_: Any) -> "FakeClient":
        return self

    @property
    def calls(self) -> list[dict[str, Any]]:
        return self.chat.completions.calls


@pytest.fixture
def fake_ai(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "openai_api_key", "test-key")
    ai_client._NO_JSON_SCHEMA.clear()
    holder: dict[str, FakeClient] = {}

    def install(replies: list[Any]) -> FakeClient:
        holder["c"] = FakeClient(replies)
        return holder["c"]

    def make() -> FakeClient:
        return holder["c"]

    for mod in ("app.services.ai_coach_chat", "app.services.ai_workout_draft", "app.services.ai_dashboard_digest"):
        monkeypatch.setattr(f"{mod}.make_ai_client", make)
    return install


def _api_error() -> openai.APIError:
    req = httpx.Request("POST", "https://api.example.test/v1/chat/completions")
    return openai.APIStatusError("upstream down", response=httpx.Response(503, request=req), body=None)


def _bad_request() -> openai.BadRequestError:
    req = httpx.Request("POST", "https://api.example.test/v1/chat/completions")
    return openai.BadRequestError("json_schema unsupported", response=httpx.Response(400, request=req), body=None)


CHAT = {"messages": [{"role": "user", "content": "How many active clients do I have?"}], "locale": "en"}


async def test_chat_runs_tool_then_answers(http, coach, fake_ai):
    fake = fake_ai([_msg(tool_calls=[("list_clients", {"limit": 5})]), _msg("You have 0 active clients.")])
    r = await http.post("/ai/coach-chat", headers=coach.headers, json=CHAT)
    assert r.status_code == 200, r.text
    assert r.json()["message"] == "You have 0 active clients."
    tool_msgs = [m for m in fake.calls[1]["messages"] if isinstance(m, dict) and m.get("role") == "tool"]
    assert len(tool_msgs) == 1 and "items" in tool_msgs[0]["content"]
    assert fake.calls[0]["tool_choice"] == "auto"


async def test_last_round_forbids_tools_and_keeps_results(http, coach, fake_ai, monkeypatch):
    monkeypatch.setattr(settings, "ai_chat_max_rounds", 3)
    loop = _msg(tool_calls=[("get_dashboard_snapshot", {})])
    fake = fake_ai([loop, loop, _msg("Summary from the snapshot.")])
    r = await http.post("/ai/coach-chat", headers=coach.headers, json=CHAT)
    assert r.status_code == 200 and r.json()["message"] == "Summary from the snapshot."
    assert [c["tool_choice"] for c in fake.calls] == ["auto", "auto", "none"]
    assert sum(1 for m in fake.calls[2]["messages"] if isinstance(m, dict) and m.get("role") == "tool") == 2


async def test_chat_never_runs_write_tools(http, coach, fake_ai):
    fake = fake_ai([_msg(tool_calls=[("create_client", {"name": "Injected"})]), _msg("Done.")])
    r = await http.post("/ai/coach-chat", headers=coach.headers, json=CHAT)
    assert r.status_code == 200
    tool = next(m for m in fake.calls[1]["messages"] if isinstance(m, dict) and m.get("role") == "tool")
    assert "mutating_tool_not_allowed" in tool["content"]
    clients = (await http.get("/clients", headers=coach.headers)).json()
    assert all(c["name"] != "Injected" for c in clients.get("items", clients))


async def test_bad_tool_arguments_do_not_crash(http, coach, fake_ai):
    bad = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
        content=None, tool_calls=[SimpleNamespace(id="c1", function=SimpleNamespace(name="get_client", arguments="{nope"))]))])
    fake_ai([bad, _msg("Could not find that client.")])
    r = await http.post("/ai/coach-chat", headers=coach.headers, json=CHAT)
    assert r.status_code == 200


@pytest.mark.parametrize("path,body", [
    ("/ai/coach-chat", CHAT),
    ("/ai/training-plan-draft", {"messages": [{"role": "user", "content": "3-day beginner plan"}], "locale": "en"}),
    ("/mcp/assistant/chat", CHAT),
])
async def test_upstream_errors_are_502(http, coach, fake_ai, path, body):
    fake_ai([_api_error(), _api_error()])
    r = await http.post(path, headers=coach.headers, json=body)
    assert r.status_code == 502, r.text
    assert "try again" in r.json()["detail"].lower()


async def test_timeout_is_502(http, coach, fake_ai):
    fake_ai([openai.APITimeoutError(request=httpx.Request("POST", "https://api.example.test"))])
    r = await http.post("/ai/coach-chat", headers=coach.headers, json=CHAT)
    assert r.status_code == 502


async def test_not_configured_is_503(http, coach, monkeypatch):
    monkeypatch.setattr(settings, "openai_api_key", None)
    r = await http.post("/ai/coach-chat", headers=coach.headers, json=CHAT)
    assert r.status_code == 503


async def test_draft_bad_json_is_502(http, coach, fake_ai):
    fake_ai([_msg("not json at all")])
    r = await http.post("/ai/training-plan-draft", headers=coach.headers,
                        json={"messages": [{"role": "user", "content": "plan"}], "locale": "en"})
    assert r.status_code == 502
    assert "could not use" in r.json()["detail"]


async def test_draft_uses_structured_output_then_falls_back(http, coach, fake_ai):
    draft = {"plan_name": "Upper/Lower", "items": [{"exercise_name": "Bench press", "sets": 3, "reps": 8, "day": 1}]}
    fake = fake_ai([_bad_request(), _msg(json.dumps(draft)), _msg(json.dumps({"mappings": [{"line_index": 0, "exercise_id": None}]}))])
    r = await http.post("/ai/training-plan-draft", headers=coach.headers,
                        json={"messages": [{"role": "user", "content": "upper lower"}], "locale": "en"})
    assert r.status_code == 200, r.text
    assert fake.calls[0]["response_format"]["type"] == "json_schema"
    assert fake.calls[1]["response_format"] == {"type": "json_object"}
    # Remembered: the mapping call goes straight to JSON mode.
    assert fake.calls[2]["response_format"] == {"type": "json_object"}


async def test_digest_falls_back_on_failure_and_follows_locale(http, coach, fake_ai):
    fake = fake_ai([_api_error()])
    r = await http.post("/dashboard/ai-digest?locale=fa", headers=coach.headers)
    assert r.status_code == 200
    system = fake.calls[0]["messages"][0]["content"]
    assert "Persian" in system


async def test_mcp_write_tools_need_confirm(http, coach):
    tools = (await http.get("/mcp/tools", headers=coach.headers)).json()["tools"]
    create = next(t for t in tools if t["name"] == "create_client")
    assert "confirm" in create["parameters"]["required"]
    assert all("confirm" not in (t.get("parameters") or {}).get("properties", {}) for t in tools if not t.get("mutating"))

    r = await http.post("/mcp/tools/call", headers=coach.headers, json={"name": "create_client", "arguments": {"name": "Sara"}})
    assert r.status_code == 400 and "confirm" in r.json()["detail"]
    r = await http.post("/mcp/tools/call", headers=coach.headers,
                        json={"name": "create_client", "arguments": {"name": "Sara", "confirm": True}})
    assert r.status_code == 200, r.text
    assert r.json()["result"]["name"] == "Sara"
