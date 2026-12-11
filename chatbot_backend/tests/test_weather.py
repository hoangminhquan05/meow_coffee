"""Thời tiết OpenWeatherMap (giai đoạn 2, bước 4) — HTTP giả, không gọi mạng thật."""

import logging

import httpx
import pytest

from app.recommend import Weather, recommend
from app.schemas import Intent
from app.weather import URL, WeatherClient, parse, rounded

KEY = "test-key-should-never-be-logged"


def owm(temp=33.4, main="Clear", description="bầu trời quang đãng", rain=None):
    data = {"main": {"temp": temp, "feels_like": temp + 3},
            "weather": [{"main": main, "description": description}], "name": "Hà Nội"}
    if rain is not None:
        data["rain"] = {"1h": rain}
    return data


class Fake:
    """httpx transport giả: ghi lại request, trả lời theo `reply` (dict JSON, số status hoặc exception)."""

    def __init__(self, reply):
        self.reply, self.requests = reply, []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        reply = self.reply
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, int):
            return httpx.Response(reply, json={"cod": reply, "message": "x"})
        return httpx.Response(200, json=reply)


def client(reply, key=KEY, clock=None, **kw):
    fake = Fake(reply)
    wc = WeatherClient(key, client=httpx.Client(transport=httpx.MockTransport(fake)),
                       clock=clock or (lambda: 0.0), **kw)
    return wc, fake


def test_request_rounds_coordinates_and_uses_metric_vi():
    wc, fake = client(owm())
    w = wc.get(21.028511, 105.804817)
    assert w == Weather(temp_c=33.4, rainy=False, description="bầu trời quang đãng")
    (req,) = fake.requests
    assert str(req.url).startswith(URL)
    q = dict(req.url.params)
    assert (q["lat"], q["lon"], q["units"], q["lang"], q["appid"]) == ("21.03", "105.8", "metric",
                                                                       "vi", KEY)
    assert "21.028511" not in str(req.url)  # tọa độ gốc không rời máy chủ


@pytest.mark.parametrize("data, rainy", [
    (owm(main="Rain", description="mưa nhẹ"), True), (owm(main="Drizzle"), True),
    (owm(main="Thunderstorm"), True), (owm(main="Clouds", rain=0.4), True),
    (owm(main="Clouds"), False), (owm(main="Clear", rain=0), False),
])
def test_parse_rain(data, rainy):
    assert parse(data).rainy is rainy


@pytest.mark.parametrize("data", [{}, {"main": {}}, {"main": {"temp": "nóng"}},
                                  {"main": {"temp": float("nan")}}])
def test_parse_bad_data(data):
    assert parse(data) is None


def test_cache_same_cell_until_ttl():
    now = [0.0]
    wc, fake = client(owm(), clock=lambda: now[0], cache_seconds=600)
    wc.get(21.0281, 105.8041)
    wc.get(21.0279, 105.8049)  # cùng ô ~1 km
    assert len(fake.requests) == 1
    wc.get(10.7769, 106.7009)  # ô khác
    assert len(fake.requests) == 2
    now[0] = 601
    wc.get(21.0281, 105.8041)
    assert len(fake.requests) == 3


@pytest.mark.parametrize("reply", [401, 429, 500, httpx.ConnectTimeout("t"),
                                   httpx.ConnectError("c"), {"unexpected": True}])
def test_errors_return_none_and_retry_after_a_minute(reply):
    now = [0.0]
    wc, fake = client(reply, clock=lambda: now[0], cache_seconds=600)
    assert wc.get(21.03, 105.8) is None
    assert wc.get(21.03, 105.8) is None
    assert len(fake.requests) == 1  # lỗi cũng cache ngắn → không dội API
    now[0] = 61
    wc.get(21.03, 105.8)
    assert len(fake.requests) == 2


def test_no_key_or_bad_coordinates_never_call():
    for key in (None, "", "   "):
        wc, fake = client(owm(), key=key)
        assert wc.get(21.03, 105.8) is None and fake.requests == []
    wc, fake = client(owm())
    for lat, lng in ((None, 1), ("abc", 1), (91, 0), (0, 181), (float("nan"), 0)):
        assert wc.get(lat, lng) is None
    assert fake.requests == []


def test_rounded():
    assert rounded(21.028511, 105.804817) == (21.03, 105.8)
    assert rounded("21.5", "105.1") == (21.5, 105.1)
    assert rounded(float("inf"), 0) is None


@pytest.mark.parametrize("reply", [owm(), 401, httpx.ConnectError("boom")])
def test_key_never_logged(reply, caplog):
    caplog.set_level(logging.DEBUG)  # kể cả log của httpx
    wc, _ = client(reply)
    wc.get(21.03, 105.8)
    assert KEY not in caplog.text
    assert "21.03" not in caplog.text  # tọa độ cũng không vào log


def test_httpx_info_logging_silenced():
    assert logging.getLogger("httpx").getEffectiveLevel() >= logging.WARNING


# ---- Kiểm tra bước 4 trong kế hoạch: thời tiết → thứ tự gợi ý ----------------------------

def _suggest(products, weather):
    # có điều kiện (ngân sách bao hết menu) → tab "Dành cho bạn", nơi thời tiết xếp thứ tự;
    # hỏi chung chung chỉ ra tab Bán chạy, không dùng thời tiết
    return recommend(products, Intent(action="recommend", budget_text="100k"), weather=weather)


def test_hot_day_puts_cold_drinks_first(products):
    wc, _ = client(owm(temp=34))
    r = _suggest(products, wc.get(21.03, 105.8))
    assert r.personal and all(p["temperature"] == "cold" for p in products
                              if p["name"] in [i["name"] for i in r.personal])
    assert r.personal[0]["reason"].startswith("trời đang 34°C")


def test_rainy_cool_day_puts_hot_drinks_first(products):
    wc, _ = client(owm(temp=21, main="Rain", description="mưa vừa"))
    r = _suggest(products, wc.get(21.03, 105.8))
    assert r.personal[0]["name"] == "Trà gừng mật ong"  # món duy nhất chỉ có nóng
    assert "uống nóng cho ấm" in r.personal[0]["reason"]


@pytest.mark.parametrize("reply", [401, 429, httpx.ReadTimeout("slow")])
def test_weather_failure_still_recommends(products, reply):
    wc, _ = client(reply)
    r = _suggest(products, wc.get(21.03, 105.8))
    assert r.status == "recommend" and len(r.personal) == 3
    assert all("trời" not in i["reason"] for i in r.personal + r.popular)
