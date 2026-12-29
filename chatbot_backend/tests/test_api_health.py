"""Giữ lưới và nút nhân viên, chỉ Gemini diễn đạt theo ngữ cảnh sức khỏe."""

import json

import httpx
import pytest
from test_api_llm import api, reply, send  # noqa: F401

from app import answers, api_contract, safety, tools

MODEL = "gemini-3.5-flash-lite"
FIRST = "tôi kiêng đường nên không uống được ngọt thì nên uống gì ?"
SECOND = "tôi bị tiểu đường chỉ uống được món chua thì uống gì đây bạn"
SUGAR = ("chuyen_nhan_vien", {"ly_do": "suc_khoe", "kiem_tra_duong": True})
SOUR = ("chuyen_nhan_vien", {**SUGAR[1], "vi_uu_tien": "chua"})


def handoff(turn):
    assert turn["status"] == "handoff" and "tabs" not in turn
    assert "nhân viên" in turn["text"] and answers.HANDOFF not in turn["text"]


def test_two_health_turns_then_normal_lookup(api):
    client, sent = api(reply(SUGAR), reply(SOUR), reply(("tra_mon", {"ten": "Trà vải", "hoi": "gia"})), model=MODEL)
    assert safety.check(FIRST) == safety.check(SECOND) == "suc_khoe"
    first, second = send(client, FIRST), send(client, SECOND)
    handoff(first)
    handoff(second)
    assert "kiêng đường" in first["text"] and "chua" not in first["text"]
    assert "món chua" in second["text"] and "siro" in second["text"]
    assert "tiểu đường" not in second["text"]
    messages = sent[1].body["messages"]
    assert messages[1]["content"] == FIRST and messages[-1]["content"] == SECOND
    assert json.loads(messages[2]["tool_calls"][0]["function"]["arguments"]) == {"ly_do": "suc_khoe"}
    normal = send(client, "Trà vải giá bao nhiêu?")
    assert normal["status"] == "reply" and "Trà vải" in normal["text"]
    assert len(sent) == 3


def test_guard_blocks_recommendations_even_if_gemini_only_suggests(api):
    client, _ = api(reply(("goi_y", {"tranh": ["đường"]})), reply(SUGAR), model=MODEL)
    first = send(client, FIRST)
    handoff(first)
    assert "kiêng đường" in first["text"]
    again = send(client, "Mình vẫn phải kiêng đường mà?")
    handoff(again)
    assert first["text"] != again["text"]


@pytest.mark.parametrize("response", [
    reply(("chuyen_nhan_vien", {**SUGAR[1], "vi_uu_tien": "món này an toàn"})),
    reply(("chuyen_nhan_vien", {**SUGAR[1], "kiem_tra_duong": "true"})),
    httpx.ReadTimeout("hết thời gian"),
])
def test_guard_survives_bad_context_or_timeout(api, response):
    client, _ = api(response, model=MODEL)
    turn = send(client, SECOND)
    handoff(turn)
    assert "món này an toàn" not in turn["text"]


def test_confirmed_lookups_survive_and_allergy_takes_priority(api):
    client, _ = api(reply(("tra_mon", {"ten": "Trà vải", "hoi": "thanh_phan"}), SOUR), model=MODEL)
    turn = send(client, "Mình dị ứng sữa, Trà vải gồm những gì?")
    handoff(turn)
    assert "Trà vải gồm" in turn["text"] and "dị ứng" in turn["text"] and "món chua" not in turn["text"]


def test_health_detected_by_gemini_keeps_handoff_and_other_question(api):
    client, _ = api(reply(("chuyen_nhan_vien", {"ly_do": "caffeine"}),
                          ("chua_co_thong_tin", {"chu_de": "wifi"})), model=MODEL, guard=lambda _: None)
    turn = send(client, "Uống cà phê dễ mất ngủ, có món nào khác và wifi không?")
    handoff(turn)
    assert "caffeine" in turn["text"] and "wifi" in turn["text"]


def test_local_and_other_providers_keep_original_contract(api):
    assert "kiem_tra_duong" not in json.dumps(tools.TOOLS)
    with pytest.raises(tools.BadCall):
        api_contract.check(*SOUR)
    client, _ = api(reply(("chuyen_nhan_vien", {"ly_do": "suc_khoe"})))
    assert send(client, SECOND)["text"] == answers.HANDOFF
