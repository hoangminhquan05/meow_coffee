"""API /assistant/chat với cách D: model (giả, theo kịch bản) gọi công cụ — các hành vi mới so với cách A."""

import uuid

import pytest
from fastapi.testclient import TestClient

from app import answers, tools
from app.history import MemoryHistory
from app.llm import Decision, decision_from
from app.main import Deps, create_app
from app.tools import parse_call

A = {"Authorization": "Bearer token-A"}


class ScriptedLLM:
    """Trả lần lượt các Decision cho sẵn (hoặc ném lỗi) — như model thật đã chọn công cụ."""

    def __init__(self, *steps):
        self.steps, self.calls = list(steps), []

    def decide(self, history, message):
        self.calls.append((history, message))
        step = self.steps.pop(0)
        if isinstance(step, Exception):
            raise step
        return step


def call(name, **args):
    return Decision(calls=(parse_call(name, args),))


@pytest.fixture
def make(menu):
    def _make(*steps, **kw):
        llm = ScriptedLLM(*steps)
        deps = Deps(menu=menu, llm=llm, verify_uid=lambda t: "uid-A", history=MemoryHistory(), **kw)
        return TestClient(create_app(deps)), llm
    return _make


def send(client, message="câu hỏi", **extra):
    body = {"message": message, "request_id": uuid.uuid4().hex, **extra}
    r = client.post("/assistant/chat", json=body, headers=A)
    assert r.status_code == 200, r.text
    return r.json()


def test_bad_tool_call_asks_again_not_ai_down(make):
    client, _ = make(tools.BadCall("goi_y: budget_op literal_error"))
    with client:
        r = send(client, "món trên 30k")
        assert r["status"] == "clarify" and r["text"] == tools.BAD_CALL
        assert r["text"] != answers.AI_DOWN and r["id"]  # lưu lịch sử như một lượt hỏi lại


def test_network_error_is_ai_down_and_not_saved(make):
    client, _ = make(TimeoutError())
    with client:
        r = send(client)
        assert r["status"] == "handoff" and r["text"] == answers.AI_DOWN and r["id"] is None


def test_above_budget_end_to_end(make):
    client, _ = make(call("goi_y", gia="trên 25k"))
    with client:
        r = send(client, "các món trên 25k", location_skipped=True)
        assert r["status"] == "recommend" and r["text"] == "Dạ, món trên 25.000đ cho bạn:"
        assert all(i["price"] > 25000 for i in r["tabs"]["personal"])


def test_pricier_follow_up_end_to_end(make):
    client, _ = make(call("goi_y", gia="tối đa 22k", nong_da="da"), call("goi_y", so_voi_truoc="dat_hon"))
    with client:
        first = send(client, "món đá tầm 22k", location_skipped=True)
        top = max(i["price"] for i in first["tabs"]["personal"])
        again = send(client, "đắt hơn xíu", location_skipped=True)
        cards = again["tabs"]["personal"]
        assert again["status"] == "recommend" and cards and all(i["price"] > top for i in cards)
        assert again["text"] == f"Dạ, món đá trên {answers.money(top)} cho bạn:"


def test_two_dishes_in_one_question(make):
    both = Decision(calls=(parse_call("tra_mon", {"ten": "cà phê đen", "hoi": "gia"}),
                           parse_call("tra_mon", {"ten": "trà gừng", "hoi": "nong_da"})))
    client, _ = make(both)
    with client:
        r = send(client, "giá cà phê đen, trà gừng có nóng không")
        assert r["status"] == "reply" and r["text"].count("Dạ, ") == 1
        assert "Cà phê đen" in r["text"] and "Trà gừng mật ong chỉ có nóng" in r["text"]


def test_handoff_wins_over_other_tools(make):
    mixed = Decision(calls=(parse_call("tra_mon", {"ten": "bạc xỉu", "hoi": "gia"}),
                            parse_call("chuyen_nhan_vien", {"ly_do": "caffeine"})))
    client, _ = make(mixed)
    with client:
        assert send(client, "bạc xỉu giá bao nhiêu, có nhiều caffeine không")["status"] == "handoff"


def test_model_reply_without_tool(make):
    client, _ = make(Decision(reply="Dạ, chào bạn! Bạn muốn hỏi món nào ạ?"),
                     Decision(reply="Dạ, Bạc Xỉu giá 25.000đ ạ."))
    with client:
        r = send(client, "chào shop")
        assert r["status"] == "reply" and r["text"] == "Dạ, chào bạn! Bạn muốn hỏi món nào ạ?"
        hi =client.get("/assistant/history", headers=A).json()["items"][0]
        assert hi["assistant"] == "Dạ, chào bạn! Bạn muốn hỏi món nào ạ?" and hi["status"] == "reply"
        guess = send(client, "bạc xỉu bao nhiêu")  # model tự nêu giá khi chưa tra → không dùng
        assert guess["status"] == "clarify" and guess["text"] == answers.CLARIFY


def test_history_goes_to_model_as_turns(make):
    client, llm = make(Decision(reply="Dạ, chào bạn ạ!"), call("tra_mon", ten="nó", hoi="gia"))
    with client:
        send(client, "chào")
        send(client, "giá nó sao")
        history, message = llm.calls[1]
        assert history == [{"user": "chào", "assistant": "Dạ, chào bạn ạ!"}] and message == "giá nó sao"


@pytest.mark.parametrize("message, expected", [
    ({"content": "", "tool_calls": [{"function": {"name": "tra_mon",
                                                  "arguments": {"ten": "bạc xỉu", "hoi": "gia"}}}]},
     Decision(calls=(parse_call("tra_mon", {"ten": "bạc xỉu", "hoi": "gia"}),))),
    ({"content": '<tool_call>\n{"name": "goi_y", "arguments": {"gia": "trên 30k"}}\n</tool_call>'},
     Decision(calls=(parse_call("goi_y", {"gia": "trên 30k"}),))),
    ({"content": " Dạ, chào bạn! "}, Decision(reply="Dạ, chào bạn!")),
])
def test_decision_from_ollama_message(message, expected):
    assert decision_from(message) == expected


@pytest.mark.parametrize("message", [
    {"tool_calls": [{"function": {"name": "dat_hang", "arguments": {}}}]},
    {"tool_calls": [{"function": {"name": "goi_y", "arguments": {"nong_da": "am"}}}]},
    {"tool_calls": ["hỏng"]},
    {"content": "<tool_call>{không phải json}</tool_call>"},
])
def test_decision_from_bad_message(message):
    with pytest.raises(tools.BadCall):
        decision_from(message)
