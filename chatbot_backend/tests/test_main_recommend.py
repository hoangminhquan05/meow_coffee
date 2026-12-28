"""API /assistant/chat — gợi ý món (giai đoạn 2, bước 7): hỏi vị trí, pending_id, 1 tab.

Menu chụp sẵn + FakeLLM đếm số lần gọi + thời tiết / đơn hàng / bán chạy giả (không đụng mạng, Firebase).
"""

import json
import logging
import time
import uuid

import pytest
from fastapi.testclient import TestClient

from app.answers import money
from app.history import MemoryHistory
from fake_llm import FakeLLM
from app.llm import Decision
from app.main import ASK_LOCATION, Deps, create_app
from app.pending import PendingIntents
from app.recommend import Weather
from app.tools import parse_call

TOKENS = {"token-A": "uid-A", "token-B": "uid-B"}


def fake_verify(token: str) -> str:
    if token not in TOKENS:
        raise ValueError("bad token")
    return TOKENS[token]

A = {"Authorization": "Bearer token-A"}
B = {"Authorization": "Bearer token-B"}
LOC = {"lat": 21.028511, "lng": 105.804817}
ASK = "gợi ý món trà cho mình với"  # có điều kiện (loại thích) → tab Dành cho bạn → hỏi vị trí
GENERAL = "gợi ý món cho mình với"  # hỏi chung chung: cũng hỏi vị trí (16/12); trời rõ nóng/lạnh → Dành cho bạn


class CountingLLM(FakeLLM):
    def __init__(self):
        self.calls = 0

    def intent(self, history, message):
        self.calls += 1
        return super().intent(history, message)


class FakeWeather:
    def __init__(self, weather=Weather(33)):
        self.weather, self.calls = weather, []

    def get(self, lat, lng):
        self.calls.append((lat, lng))
        return self.weather


class FakePurchases:
    def __init__(self, by_uid=None, fail=False):
        self.by_uid, self.fail, self.calls = by_uid or {}, fail, []

    def counts(self, uid):
        self.calls.append(uid)
        if self.fail:
            raise TimeoutError
        return dict(self.by_uid.get(uid, {}))


class FakePopular:
    def __init__(self, counts=None):
        self._counts = counts or {}

    def counts(self):
        return dict(self._counts)


@pytest.fixture
def ids(menu):
    return {p["name"]: p["id"] for p in menu.products()}


@pytest.fixture
def setup(menu, ids):
    """Trả về hàm tạo (client, deps) với các nguồn giả; mặc định: 33 °C, A hay mua Trà mãng cầu."""
    def make(**kw):
        defaults = dict(
            weather=FakeWeather(),
            purchases=FakePurchases({"uid-A": {ids["Trà mãng cầu"]: 3}}),
            popular=FakePopular({ids["Cà phê sữa"]: 120, ids["Bạc Xỉu"]: 50, ids["Trà sữa hạt dẻ"]: 40,
                                 ids["Trà mãng cầu"]: 30}))
        defaults.update(kw)
        deps = Deps(menu=menu, llm=CountingLLM(), verify_uid=fake_verify, history=MemoryHistory(),
                    **defaults)
        return TestClient(create_app(deps)), deps
    return make


def send(client, message=ASK, headers=A, **extra):
    body = {"message": message, "request_id": extra.pop("request_id", uuid.uuid4().hex), **extra}
    r = client.post("/assistant/chat", json=body, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def items(client, headers=A):
    return client.get("/assistant/history", headers=headers).json()["items"]


def names(tab):
    return [i["name"] for i in tab]


# ---- hỏi vị trí + pending_id ---------------------------------------------------------

def test_missing_location_asks_and_saves_nothing(setup):
    client, deps = setup()
    with client:
        r = send(client)
        assert r["status"] == "ask_location" and r["text"] == ASK_LOCATION
        assert r["pending_id"] and r["id"] is None and "tabs" not in r
        assert items(client) == []
        assert deps.weather.calls == [] and deps.purchases.calls == []


@pytest.mark.parametrize("args", [{"loai": "bánh ngọt"}, {"gia": "rẻ"}, {"gia": "đắt nhất"}])
def test_no_location_question_when_weather_cannot_help(setup, args):
    """Khách thử 27/12/2026: hỏi món rẻ nhất, hỏi món quán không có mà bị hỏi vị trí."""
    client, deps = setup()
    deps.llm.decide = lambda history, message: Decision(calls=(parse_call("goi_y", args),))
    with client:
        assert send(client)["status"] == "recommend"


def test_resend_with_pending_id_skips_model(setup):
    client, deps = setup()
    with client:
        ask = send(client)
        r = send(client, pending_id=ask["pending_id"], location=LOC)
        assert deps.llm.calls == 1  # không gọi model lần 2
        assert r["status"] == "recommend" and r["id"]
        assert deps.weather.calls == [(LOC["lat"], LOC["lng"])]
        personal = r["tabs"]["personal"]
        assert 0 < len(personal) <= 5 and r["tabs"]["popular"] == []
        assert personal[0]["name"] == "Trà mãng cầu" and r["default_tab"] == "personal"
        assert set(personal[0]) == {"product_id", "name", "size", "price", "image_url", "reason"}
        # dùng 1 lần: gửi lại cùng pending_id → gọi model như thường
        send(client, pending_id=ask["pending_id"], location=LOC)
        assert deps.llm.calls == 2


def test_history_keeps_cards_not_constraints_or_location(setup, caplog):
    caplog.set_level(logging.DEBUG)
    client, deps = setup()
    with client:
        ask = send(client)
        r = send(client, pending_id=ask["pending_id"], location=LOC)
        (saved,) = items(client)
        assert saved["status"] == "recommend" and saved["tabs"] == r["tabs"]
        assert saved["default_tab"] == "personal" and "constraints" not in saved
    stored = json.dumps(deps.history.msgs, ensure_ascii=False)
    assert "constraints" in stored  # lưu cho câu "rẻ hơn chút"
    for raw in ("21.02", "105.80", "lat", "lng"):
        assert raw not in stored and raw not in caplog.text


def test_pending_of_other_uid_or_other_message_calls_model(setup):
    client, deps = setup()
    with client:
        ask = send(client)
        send(client, headers=B, pending_id=ask["pending_id"], location=LOC)
        assert deps.llm.calls == 2  # uid B không dùng được pending của A
        send(client, "món nào bán chạy nhất", pending_id=ask["pending_id"], location=LOC)
        assert deps.llm.calls == 3  # khác câu hỏi


def test_uid_b_cannot_burn_pending_of_a(setup):
    client, deps = setup()
    with client:
        ask = send(client)
        send(client, headers=B, pending_id=ask["pending_id"], location=LOC)
        send(client, pending_id=ask["pending_id"], location=LOC)
        assert deps.llm.calls == 2  # A vẫn dùng được (B gọi 1 lần, A lần đầu 1 lần)


def test_expired_pending_calls_model(setup):
    now = [0.0]
    client, deps = setup(pending=PendingIntents(ttl=300, clock=lambda: now[0]))
    with client:
        ask = send(client)
        now[0] = 301
        r = send(client, pending_id=ask["pending_id"], location=LOC)
        assert r["status"] == "recommend" and deps.llm.calls == 2


def test_bad_pending_id_or_location_rejected(setup):
    client, _ = setup()
    with client:
        for extra in ({"pending_id": "../x"}, {"location": {"lat": 200, "lng": 0}},
                      {"location": {"lat": 21}}, {"location": {"lat": 1, "lng": 1, "x": 1}}):
            body = {"message": ASK, "request_id": uuid.uuid4().hex, **extra}
            assert client.post("/assistant/chat", json=body, headers=A).status_code == 422


# ---- khi nào KHÔNG hỏi vị trí ---------------------------------------------------------

def test_general_question_asks_location_then_follows_weather(setup):
    """16/12/2026: lần gợi ý đầu trong phiên hỏi vị trí cả với câu chung chung; trời 33 °C → Dành cho bạn."""
    client, deps = setup()
    with client:
        ask = send(client, GENERAL)
        assert ask["status"] == "ask_location" and ask["text"] == ASK_LOCATION
        r = send(client, GENERAL, pending_id=ask["pending_id"], location=LOC)
        assert r["status"] == "recommend" and r["default_tab"] == "personal" and r["tabs"]["popular"] == []
        assert r["text"] == "Dạ, trời đang 33°C, mình gợi ý theo thời tiết chỗ bạn nhé:"
        assert names(r["tabs"]["personal"])[0] == "Trà mãng cầu"  # món đá + A hay mua
        assert len(deps.weather.calls) == 1 and deps.purchases.calls == ["uid-A"]
        assert deps.llm.calls == 1  # gửi lại sau câu hỏi vị trí: không gọi model lần 2
        # các câu gợi ý sau trong phiên: app gửi kèm vị trí → không hỏi lại
        again = send(client, ASK, location=LOC)
        assert again["status"] == "recommend"


def test_general_question_mild_weather_stays_popular(setup):
    client, deps = setup(weather=FakeWeather(Weather(26)))
    with client:
        r = send(client, GENERAL, location=LOC)
        assert r["status"] == "recommend" and r["default_tab"] == "popular"
        assert r["text"] == "Dạ, món bán chạy của quán:" and len(deps.weather.calls) == 1


def test_general_question_skipped_location_popular_tab(setup):
    client, deps = setup()
    with client:
        r = send(client, GENERAL, location_skipped=True)
        assert r["status"] == "recommend" and r["tabs"]["personal"] == []
        assert r["default_tab"] == "popular" and len(r["tabs"]["popular"]) == 5
        assert r["text"] == "Dạ, món bán chạy của quán:"
        assert deps.weather.calls == [] and deps.purchases.calls == []  # tab Bán chạy không cần
        assert all("trời" not in i["reason"] for i in r["tabs"]["popular"])


def test_skipped_new_customer_still_gets_personal_tab(setup):
    client, deps = setup()
    with client:
        r = send(client, headers=B, location_skipped=True)
        assert r["status"] == "recommend" and r["default_tab"] == "personal"
        assert len(r["tabs"]["personal"]) == 5 and r["tabs"]["popular"] == []
        assert "đặt thử đơn" not in r["text"] and "thời tiết" not in r["text"]
        assert deps.weather.calls == [] and deps.purchases.calls == ["uid-B"]


def test_popular_question_never_asks_location(setup):
    client, deps = setup()
    with client:
        r = send(client, "món nào bán chạy nhất")
        assert r["status"] == "recommend" and r["default_tab"] == "popular" and deps.weather.calls == []


def test_popular_question_opens_popular_tab(setup):
    client, deps = setup()
    with client:
        r = send(client, "món nào bán chạy nhất", location=LOC)
        assert r["status"] == "recommend" and r["default_tab"] == "popular"
        assert names(r["tabs"]["popular"])[0] == "Cà phê sữa" and r["tabs"]["personal"] == []
        assert deps.weather.calls == []  # có vị trí nhưng tab Bán chạy không dùng thời tiết


def test_customer_said_temp_no_location_needed(setup):
    client, deps = setup()
    with client:
        r = send(client, "gợi ý món mát mát")
        assert r["status"] == "recommend" and deps.weather.calls == []


def test_weather_off_never_asks(setup):
    client, _ = setup(weather=None)
    with client:
        r = send(client)
        assert r["status"] == "recommend"


def test_caffeine_is_handoff_never_ask_location(setup):
    client, _ = setup()
    with client:
        for message in ("bạc xỉu có caffeine không", "món nào không có cafein"):
            assert send(client, message)["status"] == "handoff"


def test_cheaper_without_previous_asks_budget_not_location(setup):
    client, _ = setup()
    with client:
        r = send(client, "rẻ hơn chút")
        assert r["status"] == "clarify" and "bao nhiêu" in r["text"]


# ---- nối tiếp, chống trùng, lỗi nguồn, cách ly uid -------------------------------------

def test_cheaper_follow_up_uses_saved_constraints(setup):
    client, _ = setup()
    with client:
        first = send(client, "gợi ý món không cà phê", location=LOC)
        shown = names(first["tabs"]["personal"] + first["tabs"]["popular"])
        cheapest = min(i["price"] for i in first["tabs"]["personal"] + first["tabs"]["popular"])
        again = send(client, "rẻ hơn chút", location=LOC)
        assert again["status"] == "recommend"
        cards = again["tabs"]["personal"] + again["tabs"]["popular"]
        assert cards and all(i["price"] < cheapest for i in cards)
        assert not set(names(cards)) & set(shown)
        assert again["text"].startswith(f"Dạ, món không cà phê dưới {money(cheapest)}")
        assert again["default_tab"] == "personal"


def test_cheaper_after_popular_tab_stays_popular_no_location(setup):
    client, deps = setup()
    with client:
        first = send(client, GENERAL, location_skipped=True)
        cheapest = min(i["price"] for i in first["tabs"]["popular"])
        again = send(client, "rẻ hơn chút")  # không gửi vị trí: tab Bán chạy không cần
        assert again["status"] == "recommend" and again["default_tab"] == "popular"
        assert again["tabs"]["personal"] == []
        assert all(i["price"] < cheapest for i in again["tabs"]["popular"])
        assert deps.weather.calls == []


def test_same_request_id_returns_same_cards(setup):
    client, deps = setup()
    with client:
        first = send(client, location=LOC, request_id="req-rec-00001")
        again = send(client, location=LOC, request_id="req-rec-00001")
        assert again == first and deps.llm.calls == 1


def test_source_failure_still_recommends(setup, ids):
    client, _ = setup(purchases=FakePurchases(fail=True), weather=FakeWeather(None))
    with client:
        r = send(client, location=LOC)
        assert r["status"] == "recommend" and r["tabs"]["popular"] == []
        assert len(r["tabs"]["personal"]) == 5  # vẫn gợi ý đúng điều kiện, chỉ thiếu lý do
        assert all("trời" not in i["reason"] and "bạn hay gọi" not in i["reason"]
                   for i in r["tabs"]["personal"])


def test_purchases_read_for_token_uid_only(setup, ids):
    client, deps = setup(weather=FakeWeather(Weather(26)),  # 26 °C trung lập: chỉ lịch sử mua đổi thứ tự
                         popular=FakePopular({ids["Trà sữa hạt dẻ"]: 90, ids["Lục trà dưa lưới"]: 40, ids["Trà mãng cầu"]: 30}))
    with client:
        a = send(client, location=LOC)
        b = send(client, headers=B, location=LOC)
        assert deps.purchases.calls == ["uid-A", "uid-B"]
        assert names(a["tabs"]["personal"])[0] == "Trà mãng cầu"
        assert a["tabs"]["personal"][0]["reason"].startswith("bạn hay gọi món này")
        assert names(b["tabs"]["personal"])[0] == "Lục trà dưa lưới"  # B chưa mua → theo số ly bán ("trà" không tính trà sữa)
        assert all("bạn hay gọi" not in i["reason"] for i in b["tabs"]["personal"])


@pytest.mark.parametrize("weather,bought,used", [
    (Weather(33), {"Trà mãng cầu": 3}, ["weather", "purchases"]), (Weather(33), {}, ["weather"]),
    (Weather(26), {"Trà mãng cầu": 1}, ["purchases"]),  # 26 °C không đổi thứ tự
    (None, {"Trà mãng cầu": 1}, ["purchases"]), (None, {}, [])])
def test_based_on_lists_only_what_the_cards_used(setup, ids, weather, bought, used):
    client, _ = setup(weather=FakeWeather(weather),
                      purchases=FakePurchases({"uid-A": {ids[n]: k for n, k in bought.items()}}))
    with client:
        r = send(client, location=LOC, request_id="req-based-0001")
        assert r["based_on"] == used
        reasons = " ".join(i["reason"] for i in r["tabs"]["personal"])
        assert ("trời đang" in reasons) == ("weather" in used)
        assert ("gọi món này" in reasons) == ("purchases" in used)
        assert items(client)[0]["based_on"] == used
        assert send(client, location=LOC, request_id="req-based-0001") == r  # gửi trùng: vẫn đủ trường


def test_based_on_is_empty_when_history_was_skipped_or_tab_is_popular(setup):
    client, _ = setup(purchases=FakePurchases(fail=True), weather=FakeWeather(None))
    with client:
        assert send(client, location=LOC)["based_on"] == []
    client, _ = setup()
    with client:
        r = send(client, "món nào bán chạy nhất", location=LOC)
        assert r["default_tab"] == "popular" and r["based_on"] == []


def test_old_history_without_based_on_still_loads(setup):
    client, deps = setup()
    with client:
        send(client, location=LOC)
        for turns in deps.history.msgs.values():
            for t in turns.values():
                t.pop("based_on", None)
        (old,) = items(client)
        assert old["tabs"]["personal"] and "based_on" not in old


def test_slow_sources_share_one_deadline_and_are_logged(setup, monkeypatch, caplog):
    """Nguồn chậm: bỏ yếu tố đó, cả lượt chỉ chờ một SOURCE_TIMEOUT (không cộng dồn), log nói nguồn nào chậm, không có uid."""
    caplog.set_level(logging.INFO)
    monkeypatch.setattr("app.main.SOURCE_TIMEOUT", 0.2)

    class Slow:
        def get(self, *_a):
            time.sleep(0.5)

        def counts(self, *_a):
            time.sleep(0.5)
            return {}

    client, _ = setup(weather=Slow(), purchases=Slow())
    with client:
        started = time.perf_counter()
        r = send(client, location=LOC)
        assert time.perf_counter() - started < 0.4
        assert r["status"] == "recommend" and r["based_on"] == []
        assert "bỏ thời tiết (TimeoutError)" in caplog.text and "bỏ lịch sử mua (TimeoutError)" in caplog.text
        assert "gợi ý đọc: món bán chạy" in caplog.text
        time.sleep(0.5)
    assert "lịch sử mua đọc xong sau 0.5s, đã bỏ" in caplog.text and "uid-A" not in caplog.text


def test_phase1_responses_unchanged(setup):
    client, _ = setup()
    with client:
        r = send(client, "bạc xỉu giá bao nhiêu")
        assert set(r) == {"status", "text", "created_at", "id"}
        assert set(items(client)[0]) == {"id", "user", "assistant", "status", "created_at"}


# ---- POST /assistant/weather: thanh vị trí của app (16/12/2026) -----------------------------

def test_weather_bar_reads_weather_for_any_point(setup, caplog):
    client, deps = setup(weather=FakeWeather(Weather(24.36, rainy=True, description="mưa nhẹ")))
    with client, caplog.at_level(logging.DEBUG):
        r = client.post("/assistant/weather", json=LOC, headers=A)
        assert r.status_code == 200
        assert r.json() == {"temp_c": 24.4, "rainy": True, "description": "mưa nhẹ"}
        assert deps.weather.calls == [(LOC["lat"], LOC["lng"])]
    assert "21.02" not in caplog.text and "105.80" not in caplog.text  # không log tọa độ


def test_weather_bar_needs_login_and_valid_point(setup):
    client, deps = setup()
    with client:
        assert client.post("/assistant/weather", json=LOC).status_code == 401
        assert client.post("/assistant/weather", json={"lat": 91, "lng": 0}, headers=A).status_code == 422
        assert client.post("/assistant/weather", json={**LOC, "uid": "x"}, headers=A).status_code == 422
        assert deps.weather.calls == []


def test_weather_bar_off_or_failing(setup):
    client, _ = setup(weather=None)
    with client:
        assert client.post("/assistant/weather", json=LOC, headers=A).status_code == 404
    client, _ = setup(weather=FakeWeather(None))
    with client:
        assert client.post("/assistant/weather", json=LOC, headers=A).status_code == 503
