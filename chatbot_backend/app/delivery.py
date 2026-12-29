"""Phí giao hàng: số km khách nói, hoặc địa chỉ khách đã lưu trong app → câu trả lời mẫu.

Tính GIỐNG HỆT lúc đặt đơn (worker/src/orders/rules.ts `shippingFee`, lib/models/shop_settings.dart `feeFor`), cùng mặc định
khi `settings/shop` thiếu trường. Đổi công thức ở một nơi thì phải đổi cả ba.

Không tìm theo tên địa điểm (người dùng chốt 13/12/2026): khách nói "ship tới Hải Châu" → hỏi số km.
Địa chỉ đã lưu: chỉ đọc nhãn + tọa độ, đo đường đi bằng OSRM như app; không log, không trả tọa độ ra ngoài.
"""

import logging
import math
import re
import unicodedata
from dataclasses import dataclass

import httpx

from .answers import money
from .catalog import normalize

log = logging.getLogger("chatbot.delivery")
logging.getLogger("httpx").setLevel(logging.WARNING)  # httpx INFO in URL có tọa độ khách

OSRM = "https://router.project-osrm.org/route/v1/driving"
ROAD_FACTOR = 1.3  # OSRM lỗi → đường chim bay × 1.3, như app và worker
TIMEOUT = 4.0

LABELS = {"home": "Nhà", "work": "Công ty", "other": "Khác"}
_WANT = {"nha": "home", "cong_ty": "work"}


# ---- đọc số km khách gõ ---------------------------------------------------------------------

_WORDS = {"nua": "0.5", "mot": "1", "hai": "2", "ba": "3", "bon": "4", "tu": "4", "nam": "5", "sau": "6",
          "bay": "7", "tam": "8", "chin": "9", "muoi": "10"}
_KM = r"(?:km|kms|ki ?lo ?met|ki ?lo|cay ?so|cay|ky|ki)"
_NUMBER = r"\d+(?:[.,]\d+)?"
_WORD_KM = re.compile(rf"\b({'|'.join(_WORDS)})(?= (?:{_KM})\b)")
_METERS = re.compile(rf"({_NUMBER}) ?(?:m|met)\b")
_RANGE = re.compile(rf"{_NUMBER} ?{_KM}? ?(?:-|den|toi|hoac) ?(?={_NUMBER})")  # "5-6km" → giữ số lớn
_KILOMETERS = re.compile(rf"({_NUMBER}) ?{_KM}? ?(ruoi\b|\d{{1,3}}\b)?")


def parse_km(text: str | None) -> float | None:
    """'5km' → 5 · '3 cây rưỡi' → 3.5 · '1km2' → 1.2 · '800m' → 0.8 · '5-6km' → 6. Không có số → None."""
    t = _WORD_KM.sub(lambda m: _WORDS[m.group(1)], normalize(text or ""))
    t = _RANGE.sub("", t)
    if m := _METERS.search(t):
        km = _float(re.sub(r"[.,](?=\d{3}$)", "", m.group(1))) / 1000  # "1.500m" là 1500 mét
    elif m := _KILOMETERS.search(t):
        km, tail = _float(m.group(1)), m.group(2)
        if tail == "ruoi":
            km += 0.5
        elif tail:  # "1km2" = 1,2 km; "1km500" = 1,5 km
            km += int(tail) / 10 ** len(tail)
    else:
        return None
    return km if km > 0 else None


_ONLY_NUMBER = re.compile(rf"{_NUMBER}(?: ?(?:-|den|toi|hoac) ?{_NUMBER})?")
_WITH_UNIT = re.compile(rf"(?:{_NUMBER}|\b(?:{'|'.join(_WORDS)})) ?(?:{_KM}|m|met)(?:\b|\d)")


def is_distance(text: str) -> bool:
    """'5km', '5', '3 cây rưỡi' là quãng đường; 'quận 7', '12 Lê Lợi' là tên nơi."""
    t = normalize(text)
    return (_ONLY_NUMBER.fullmatch(t) or _WITH_UNIT.search(t)) is not None and parse_km(t) is not None


def _float(text: str) -> float:
    return float(text.replace(",", "."))


def km_text(km: float) -> str:
    """3.5 → '3,5'; 7.0 → '7'. Làm tròn LÊN như cách tính phí: 3,04 km đã tính thêm 1 km thì không ghi "3 km"."""
    return f"{math.ceil(km * 10 - 1e-6) / 10:.1f}".rstrip("0").rstrip(".").replace(".", ",")


# ---- cài đặt giao hàng của quán ---------------------------------------------------------------

@dataclass(frozen=True)
class Rates:
    enabled: bool
    base_km: float
    base_fee: int
    per_km: int
    max_km: float
    min_order: int
    paused: bool

    def fee(self, km: float) -> int:
        if not self.enabled:
            return 0
        if km <= self.base_km:
            return self.base_fee
        return self.base_fee + math.ceil(km - self.base_km) * self.per_km


def _num(value, default: float) -> float:
    ok = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    return value if ok else default


def rates(shop: dict) -> Rates:
    fee = shop.get("shipping_fee")
    fee = fee if isinstance(fee, dict) else {}
    return Rates(enabled=fee.get("enabled") is True, base_km=_num(fee.get("base_km"), 3),
                 base_fee=round(_num(fee.get("base_fee"), 15000)), per_km=round(_num(fee.get("per_km"), 5000)),
                 max_km=_num(shop.get("max_delivery_km"), 7), min_order=round(_num(shop.get("min_order_value"), 50000)),
                 paused=shop.get("online_paused") is True)


# ---- câu trả lời ------------------------------------------------------------------------------

ASK_KM = "Bạn cho mình biết chỗ bạn cách quán khoảng mấy km nhé."
RECHECK = "Lúc đặt đơn, app sẽ tính lại theo đường đi thật tới địa chỉ của bạn."
NO_TIME = "mình chỉ hỗ trợ tính phí giao hàng, không báo được thời gian giao ạ."
NO_TIME_TOO = "Mình không báo được thời gian giao ạ."
PAUSED = " Hiện quán đang tạm ngưng nhận đơn online."


def _rates_text(r: Rates) -> str:
    """"quán giao hàng trong 7 km, phí …" — chữ thường đầu câu để ghép sau "Dạ, "."""
    if not r.enabled:
        fee = "đang miễn phí giao hàng"
    elif r.max_km <= r.base_km:
        fee = f"phí {money(r.base_fee)}"
    else:
        fee = f"phí {money(r.base_fee)} cho {km_text(r.base_km)} km đầu, mỗi km thêm {money(r.per_km)}"
    order = f", nhận đơn từ {money(r.min_order)} tiền món" if r.min_order > 0 else ""
    return f"quán có giao hàng trong {km_text(r.max_km)} km, {fee}{order} ạ."


def said_km(km: str | None, message: str) -> bool:
    """Số km model gửi có trong câu khách không (model hay chép "5km" của lượt trước vào "ship về nhà mình thì sao")."""
    t = normalize(message)
    return bool(km) and (normalize(km) in t or bool(set(re.findall(r"\d+", km)) & set(re.findall(r"\d+", t))))


_TIME = re.compile(r"\b(?:bao lau|(?:mat|het|may|bao nhieu|bn) (?:phut|tieng)|lau (?:khong|ko|k|hong|hok)|nhanh (?:khong|ko|k|hong|hok)|"
                   r"(?:khi nao|chung nao|bao gio|may gio) (?:thi )?(?:toi|den|giao|nhan|co))\b")
_FEE = re.compile(r"\b(?:phi|gia|tien|nhieu|nhiu|bn|bnhieu|bnhiu|free|mien|"
                  r"(?<!\d )tieng)\b")  # "nhiu tiềng" = gõ sai "tiền"; "1 tiếng" là thời gian


def time_question(message: str) -> str | None:
    """Hỏi bao lâu thì giao (người dùng chốt 13/12/2026: không trả lời, chỉ hỗ trợ phí). "only" = chỉ hỏi thời gian,
    "also" = hỏi cả phí, None = không hỏi thời gian."""
    rest, found = _TIME.subn(" ", normalize(message))
    if not found:
        return None
    return "also" if _FEE.search(rest) else "only"


# "nha" gõ không dấu cũng là từ đệm ("ship quận 7 nha") → phải có chữ chỉ người đi sau
_SAVED_WORDS = re.compile(r"\bnha (?:minh|mk|em|e|toi|tui|t|anh|chi|cua)\b|\b(?:cong ty|cty|co quan|da luu|dia chi)\b")


def said_saved(message: str) -> bool:
    """Khách có nhắc tới nhà / công ty / địa chỉ của mình không (model hay tự thêm "nha" vào "ở quận 7 có ship k")."""
    return "nhà" in re.findall(r"\w+", unicodedata.normalize("NFC", message).lower()) or \
        _SAVED_WORDS.search(normalize(message)) is not None


def _up(text: str) -> str:
    return text[0].upper() + text[1:]


def _min_order(r: Rates) -> str:
    return f" Đơn giao cần từ {money(r.min_order)} tiền món." if r.min_order > 0 else ""


def _end(text: str, r: Rates) -> tuple[str, str]:
    return "reply", text + (PAUSED if r.paused else "")


def general(shop: dict) -> tuple[str, str]:
    r = rates(shop)
    text = "Dạ, " + _rates_text(r)
    return _end(f"{text} {ASK_KM}" if r.enabled else text, r)


def by_place(shop: dict) -> tuple[str, str]:
    """Khách nói tên nơi: không tra bản đồ → nói rõ, nêu bảng phí, hỏi số km."""
    r = rates(shop)
    return _end(f"Dạ, mình chưa tính được khoảng cách theo tên nơi. {_up(_rates_text(r))} {ASK_KM}", r)


def by_km(km: float, shop: dict) -> tuple[str, str]:
    r = rates(shop)
    if km > r.max_km:
        return _end(f"Dạ, quán chỉ giao trong {km_text(r.max_km)} km nên chưa giao tới chỗ cách quán "
                    f"{km_text(km)} km được ạ.", r)
    if not r.enabled:
        return _end(f"Dạ, chỗ cách quán {km_text(km)} km quán giao được và đang miễn phí giao hàng ạ.{_min_order(r)}", r)
    return _end(f"Dạ, cách quán {km_text(km)} km thì phí giao hàng là {money(r.fee(km))} ạ.{_min_order(r)} {RECHECK}", r)


def pick_address(addresses: list[dict], want: str) -> tuple[dict | None, bool]:
    """(địa chỉ dùng, đúng nhãn khách nói không). Mặc định đứng trước, giống sổ địa chỉ của app."""
    usable = sorted((a for a in addresses if _point(a.get("location"))), key=lambda a: a.get("is_default") is not True)
    if not usable:
        return None, False
    label = _WANT.get(want)
    if label is None:
        return usable[0], True
    same = [a for a in usable if a.get("label") == label]
    return (same or usable)[0], bool(same)


def by_saved(want: str, shop: dict, addresses: list[dict] | None, distance) -> tuple[str, str]:
    """`addresses` None = đọc lỗi. `distance(từ, tới)` → (km, có phải đường đi thật)."""
    r, start = rates(shop), _point(shop.get("location"))
    if addresses is None or start is None or distance is None:
        return _end(f"Dạ, mình chưa xem được khoảng cách tới địa chỉ đã lưu của bạn. {_up(_rates_text(r))} {ASK_KM}", r)
    address, matched = pick_address(addresses, want)
    if address is None:
        return _end(f"Dạ, bạn chưa lưu địa chỉ nào trong app. {_up(_rates_text(r))} {ASK_KM}", r)
    km, real = distance(start, _point(address["location"]))
    name = LABELS.get(address.get("label"), LABELS["other"])
    intro = "Dạ, " if matched else f"Dạ, bạn chưa lưu địa chỉ {LABELS[_WANT[want]]}. "
    place = f"địa chỉ {name} bạn đã lưu" + (" (mặc định)" if address.get("is_default") is True else "")
    place = place if matched else _up(place)
    far = f"cách quán {'' if real else 'khoảng '}{km_text(km)} km"
    if km > r.max_km:
        return _end(f"{intro}{place} {far}, quán chỉ giao trong {km_text(r.max_km)} km nên chưa giao tới được ạ.", r)
    fee = f"phí giao hàng là {money(r.fee(km))}" if r.enabled else "quán đang miễn phí giao hàng"
    return _end(f"{intro}{place} {far}, {fee} ạ.{_min_order(r)}", r)


# ---- khoảng cách ------------------------------------------------------------------------------

def _point(loc) -> tuple[float, float] | None:
    """{'lat','lng'} hoặc GeoPoint → (lat, lng); không hợp lệ → None."""
    if isinstance(loc, dict):
        lat, lng = loc.get("lat"), loc.get("lng")
    else:
        lat, lng = getattr(loc, "latitude", None), getattr(loc, "longitude", None)
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in (lat, lng)):
        return None
    return (float(lat), float(lng)) if -90 <= lat <= 90 and -180 <= lng <= 180 else None


def haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lng1, lat2, lng2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


class RoadDistance:
    """OSRM (miễn phí, app và worker đang dùng); lỗi / chậm → chim bay × 1.3."""

    def __init__(self, client: httpx.Client | None = None):
        self.client = client or httpx.Client()

    def __call__(self, start: tuple[float, float], end: tuple[float, float]) -> tuple[float, bool]:
        try:
            r = self.client.get(f"{OSRM}/{start[1]},{start[0]};{end[1]},{end[0]}", params={"overview": "false"},
                                timeout=TIMEOUT)
            r.raise_for_status()
            body = r.json()
            if body.get("code") != "Ok":
                raise ValueError("OSRM không trả đường đi")
            return float(body["routes"][0]["distance"]) / 1000, True
        except Exception as e:  # noqa: BLE001 — chỉ log tên lỗi: thông điệp có thể chứa URL + tọa độ
            log.warning("đo đường đi lỗi: %s → dùng đường chim bay", type(e).__name__)
            return haversine_km(start, end) * ROAD_FACTOR, False
