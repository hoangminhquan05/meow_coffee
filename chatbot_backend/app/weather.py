"""Thời tiết cho gợi ý món (giai đoạn 2) — OpenWeatherMap Current Weather API (gói Free).

- Chỉ gọi `/data/2.5/weather` (không dùng One Call 3.0: cần đăng ký gói trả theo lượt).
- Tọa độ khách làm tròn 2 chữ số (~1 km) TRƯỚC khi gửi đi; không log tọa độ, không lưu.
- Cache theo ô tọa độ đã làm tròn (mặc định 10 phút); lỗi cache ngắn hơn (1 phút) để không dội API.
- Lỗi / quá hạn / 401 (key sai) / 429 (quá giới hạn) / thiếu key → trả None: gợi ý vẫn chạy,
  chỉ không nhắc thời tiết. KHÔNG bao giờ để lộ key: không log URL; tắt log INFO của httpx
  (httpx log cả URL kèm `appid=` ở mức INFO).
"""

import logging
import math
import threading
import time

import httpx

from .recommend import Weather

URL = "https://api.openweathermap.org/data/2.5/weather"
RAINY = {"Rain", "Drizzle", "Thunderstorm"}
TIMEOUT = 2.0
ERROR_TTL = 60

log = logging.getLogger("chatbot.weather")
logging.getLogger("httpx").setLevel(logging.WARNING)  # httpx INFO in URL có appid=<key>


def rounded(lat: float, lng: float) -> tuple[float, float] | None:
    """(lat, lng) làm tròn ~1 km; None nếu không phải tọa độ hợp lệ."""
    try:
        lat, lng = float(lat), float(lng)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(lat) and math.isfinite(lng) and -90 <= lat <= 90 and -180 <= lng <= 180):
        return None
    return round(lat, 2), round(lng, 2)


def parse(data: dict) -> Weather | None:
    """JSON của OpenWeatherMap → Weather; thiếu nhiệt độ → None."""
    try:
        temp = float(data["main"]["temp"])
    except (KeyError, TypeError, ValueError):
        return None
    if not math.isfinite(temp):
        return None
    first = (data.get("weather") or [{}])[0] or {}
    rain_1h = (data.get("rain") or {}).get("1h") or 0
    rainy = first.get("main") in RAINY or (isinstance(rain_1h, (int, float)) and rain_1h > 0)
    description = first.get("description")
    return Weather(temp_c=temp, rainy=rainy,
                   description=description.strip() if isinstance(description, str) else None)


class WeatherClient:
    def __init__(self, api_key: str | None, *, cache_seconds: int = 600,
                 client: httpx.Client | None = None, clock=time.monotonic):
        self.api_key = (api_key or "").strip() or None
        self.ttl, self.clock = cache_seconds, clock
        self.client = client or httpx.Client()
        self._cache: dict[tuple[float, float], tuple[float, Weather | None]] = {}
        self._lock = threading.Lock()

    def get(self, lat, lng) -> Weather | None:
        if not self.api_key:
            return None
        cell = rounded(lat, lng)
        if cell is None:
            return None
        now = self.clock()
        with self._lock:
            hit = self._cache.get(cell)
            if hit and hit[0] > now:
                return hit[1]
        weather = self._fetch(cell)
        ttl = self.ttl if weather is not None else min(self.ttl, ERROR_TTL)
        with self._lock:
            self._cache[cell] = (now + ttl, weather)
            if len(self._cache) > 1000:  # dọn ô hết hạn (giữ bộ nhớ nhỏ)
                self._cache = {k: v for k, v in self._cache.items() if v[0] > now}
        return weather

    def _fetch(self, cell: tuple[float, float]) -> Weather | None:
        params = {"lat": cell[0], "lon": cell[1], "units": "metric", "lang": "vi",
                  "appid": self.api_key}
        try:
            r = self.client.get(URL, params=params, timeout=TIMEOUT)
        except httpx.HTTPError as e:  # chỉ log tên lỗi: thông điệp lỗi có thể chứa URL + key
            log.warning("thời tiết lỗi kết nối: %s", type(e).__name__)
            return None
        if r.status_code != 200:
            hint = {401: " (key sai hoặc chưa kích hoạt)", 429: " (quá giới hạn gọi)"}
            log.warning("thời tiết HTTP %s%s", r.status_code, hint.get(r.status_code, ""))
            return None
        try:
            weather = parse(r.json())
        except ValueError:
            weather = None
        if weather is None:
            log.warning("thời tiết: dữ liệu trả về không đọc được")
        return weather
