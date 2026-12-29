"""Gemini nhận yêu cầu thời tiết, FastAPI tự hỏi vị trí và lấy dữ liệu."""

import hashlib
import json
from types import SimpleNamespace

import pytest
from test_api_llm import api, reply, send  # noqa: F401

from app import api_contract, tools
from app.recommend import Weather

QUESTION = "gợi ý cho tôi món gì hợp với thời tiết này"
MODEL = "gemini-3.5-flash-lite"
LOCATION = {"lat": 10.78, "lng": 106.70}


def weather_call(**conditions):
    return reply(("goi_y", {"theo_thoi_tiet": True, **conditions}))


def test_weather_schema_only_for_gemini():
    text = json.dumps([api_contract.GEMINI_TOOLS, api_contract.PROMPT], ensure_ascii=False, sort_keys=True)
    assert hashlib.sha256(text.encode()).hexdigest() == "263d3cde39b025f903c6cef393c27ce5d39c3b28bc7568ebfd5d14987d7f4d89"
    assert "theo_thoi_tiet" not in json.dumps(tools.TOOLS)
    with pytest.raises(tools.BadCall):
        api_contract.check("goi_y", {"theo_thoi_tiet": True})
    with pytest.raises(tools.BadCall):
        api_contract.check("goi_y", {"theo_thoi_tiet": "true"}, gemini=True)


@pytest.mark.parametrize("weather,preferred", [
    (Weather(32), "cold"), (Weather(19), "hot"), (Weather(26, rainy=True), "hot"), (Weather(26), "both"),
])
def test_asks_once_then_uses_weather_instead_of_best_sellers(api, products, weather, preferred):
    reads = []

    def get(lat, lng):
        reads.append((lat, lng))
        return weather

    client, sent = api(weather_call(), reply(("tra_mon", {"ten": "Trà vải", "hoi": "gia"})),
                       model=MODEL, weather=SimpleNamespace(get=get),
                       popular=SimpleNamespace(counts=lambda: {p["id"]: 10 for p in products}))
    first = send(client, QUESTION, location_skipped=False)
    assert first["status"] == "ask_location" and first["pending_id"] and not reads
    assert "tabs" not in first and sent[0].body["tools"] == api_contract.GEMINI_TOOLS
    turn = send(client, QUESTION, pending_id=first["pending_id"], location=LOCATION, location_skipped=False)
    assert len(sent) == 1 and reads == [(10.78, 106.70)]
    assert turn["default_tab"] == "personal" and not turn["tabs"]["popular"]
    assert "weather" in turn["based_on"] and f"{weather.temp_c}°C" in turn["text"]
    assert ("có mưa" in turn["text"]) == weather.rainy
    top = turn["tabs"]["personal"][0]
    assert next(p["temperature"] for p in products if p["id"] == top["product_id"]) == preferred
    send(client, "trà vải giá sao")
    call = sent[1].body["messages"][2]["tool_calls"][0]["function"]
    assert json.loads(call["arguments"]) == {"theo_thoi_tiet": True}


def test_skip_this_prompt_does_not_loop_or_fall_back_to_popular(api):
    client, sent = api(weather_call(), model=MODEL, weather=SimpleNamespace(get=lambda *_: pytest.fail()))
    # Lần mở màn hiện tại khách đã bỏ qua ở câu khác, giờ chủ động hỏi thời tiết.
    ask = send(client, QUESTION, location_skipped=True)
    assert ask["status"] == "ask_location"
    skipped = send(client, QUESTION, pending_id=ask["pending_id"], location_skipped=True)
    assert skipped["status"] == "clarify" and "vị trí" in skipped["text"]
    assert len(sent) == 1 and "tabs" not in skipped


@pytest.mark.parametrize("weather", [None, SimpleNamespace(get=lambda *_: None)])
def test_unavailable_weather_is_explained(api, weather):
    client, _ = api(weather_call(), weather=weather, model=MODEL)
    turn = send(client, QUESTION, location=LOCATION if weather else None, location_skipped=False)
    assert turn["status"] == "clarify" and "chưa xem được thời tiết" in turn["text"]
    assert "tabs" not in turn


def test_known_location_preserves_filters_and_normal_best_seller_query(api):
    client, _ = api(weather_call(loai_mon=["trà trái cây"], gia_duoi=35000),
                    reply(("goi_y", {"ban_chay": True})), model=MODEL,
                    weather=SimpleNamespace(get=lambda *_: Weather(20, rainy=True)))
    turn = send(client, "trà trái cây dưới 35k hợp thời tiết", location=LOCATION, location_skipped=False)
    assert turn["default_tab"] == "personal" and "có mưa" in turn["text"]
    assert turn["tabs"]["personal"] and all(c["price"] < 35000 for c in turn["tabs"]["personal"])
    assert send(client, "món nào bán chạy", location_skipped=False)["default_tab"] == "popular"
