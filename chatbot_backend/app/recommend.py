"""Gợi ý món (giai đoạn 2). Hàm thuần: không gọi mạng, không đọc Firestore.

Bước 1: nhận biết món có cà phê theo THÀNH PHẦN (không theo danh mục: "Cacao dầm flan" nằm trong
nhóm "Cà phê" nhưng không có cà phê). Chỉ dùng cho điều kiện "không cà phê"; KHÔNG dùng để trả lời
câu hỏi caffeine (caffeine là một chất, menu không lưu → luôn chuyển nhân viên).
"""

import re
import unicodedata

from app.catalog import expand, in_tea, normalize

# So khớp sau khi bỏ dấu, theo nguyên từ (để "cafe" không khớp nhầm giữa một từ khác).
COFFEE_WORDS = ("ca phe", "cafe", "coffee", "espresso", "cold brew", "cot ca phe")
_COFFEE_RE = re.compile(r"(?<!\w)(" + "|".join(re.escape(w) for w in COFFEE_WORDS) + r")(?!\w)")


MAX_BUDGET = 1_000_000

# số (có thể có dấu chấm/phẩy) + đơn vị tùy chọn + 1 chữ số lẻ kiểu "25k5"
_BUDGET_RE = re.compile(
    r"(\d+(?:[.,]\d+)*)\s*"
    r"(k|nghin|ngan|ngin|canh|chuc|tram|trieu|tr|d|dong|vnd)?"
    r"(?:\s*(?:nghin|ngan|ngin|k))?"  # "3 chục nghìn", "1 trăm k" → đơn vị thứ hai chỉ để đọc
    r"(\d)?(?!\d)")
_UNIT = {"k": 1_000, "nghin": 1_000, "ngan": 1_000, "ngin": 1_000, "canh": 1_000,
         "chuc": 10_000, "tram": 100_000, "trieu": 1_000_000, "tr": 1_000_000}


def _number(raw: str) -> float | None:
    parts = re.split(r"[.,]", raw)
    if len(parts) > 1 and all(len(p) == 3 for p in parts[1:]):
        return float("".join(parts))  # 30.000 / 30,000 → dấu ngăn hàng nghìn
    if len(parts) == 2:
        return float(f"{parts[0]}.{parts[1]}")  # 25.5k → số thập phân
    if len(parts) == 1:
        return float(raw)
    return None


def parse_budget(text: str | None) -> int | None:
    """Chữ khách gõ → số tiền (VND). None = không đọc được → backend hỏi lại, không đoán.

    "30k" "30K" "30 nghìn" "30 ngàn" "30 cành" "30.000" "30.000đ" "30,000" "30000 đồng"
    → 30000; "3 chục" → 30000; "25k5" → 25500; "1 trăm" → 100000; số < 1000 không đơn vị → nghìn.
    """
    if not text:
        return None
    found = _BUDGET_RE.search(normalize(text))
    return _amount(found) if found else None


def _amount(found: re.Match) -> int | None:
    """Một cụm số tiền đã khớp _BUDGET_RE (chữ đã bỏ dấu) → VND, hoặc None nếu không đọc được."""
    raw, unit, extra = found.groups()
    value = _number(raw)
    if value is None:
        return None
    if unit in _UNIT:
        value *= _UNIT[unit]
        if extra and unit in ("k", "nghin", "ngan", "ngin", "canh"):
            value += int(extra) * 100  # 25k5 = 25.500
    elif extra:
        return None
    elif value < 1000:
        value *= 1000  # "dưới 30" ở quán cà phê = 30 nghìn
    value = int(round(value))
    return value if 1000 <= value <= MAX_BUDGET else None


def has_coffee(product: dict) -> bool | None:
    """True/False theo thành phần; None khi món chưa nhập thành phần (không được coi là 'không cà phê')."""
    ingredients = [i for i in product.get("ingredients") or [] if isinstance(i, str) and i.strip()]
    if not ingredients:
        return None
    return any(_COFFEE_RE.search(normalize(i)) for i in ingredients)


# ---- Bước 3: lọc ràng buộc cứng + xếp hạng 1 tab ------------------------------------------
# Hàm thuần: menu, ý định, thời tiết, lịch sử mua, số ly bán chạy đều truyền vào → test dễ, không mạng.

from dataclasses import asdict, dataclass, field, replace  # noqa: E402

from app import tastes  # noqa: E402
from app.answers import money  # noqa: E402

PER_TAB = 5
PRICE_SIZES = ("S", "M", "L", "default")
ASK_BUDGET = "Dạ, bạn muốn món dưới bao nhiêu tiền ạ? (ví dụ: dưới 30k)"
ASK_CHEAPER = "Dạ, bạn muốn rẻ hơn khoảng bao nhiêu ạ? Bạn nói giúp mình ngân sách nhé (ví dụ: dưới 25k)."
MAX_DIFFERENCE = 10_000  # "rẻ hơn 5k", "đắt hơn 10k" là chênh lệch: không món nào của quán rẻ tới mức đó
NO_SUCH_KIND = "Dạ, mình chưa tìm được món đúng ý bạn."  # không nói "quán không có": menu có thể chỉ chưa ghi
ASK_PRICIER = "Dạ, bạn muốn món khoảng bao nhiêu tiền ạ? Bạn nói giúp mình nhé (ví dụ: trên 30k)."


@dataclass(frozen=True)
class Ask:
    """Điều kiện khách nói trong câu xin gợi ý (từ công cụ `goi_y`, cách D).

    gia: cụm giá CHÉP ĐÚNG chữ khách ("dưới 30k", "trên 30 nghìn", "từ 20 tới 30k") → parse_price_range().
    compare: câu nối tiếp lượt gợi ý trước — "cheaper" (rẻ hơn) | "pricier" (đắt hơn).
    """
    gia: str | None = None
    temp: str | None = None  # "hot" | "cold"
    no_coffee: bool = False
    like: str | None = None
    size: str | None = None
    compare: str | None = None
    popular: bool = False
    skip: tuple[str, ...] = ()  # "còn món nào khác không" → món đã gợi ý, không đưa lại (said.seen)
    weather_requested: bool = False  # Chỉ Gemini đặt khi khách yêu cầu xem thời tiết.


def ask_from_intent(intent) -> Ask:
    """Nhãn cách A (schemas.Intent, action=recommend) → Ask. Chỉ cho dataset / bộ test cách A (D5: so sánh)."""
    gia = None
    if intent.budget_text:
        gia = ("tối đa " if intent.budget_op == "lte" else "dưới ") + intent.budget_text
    return Ask(gia=gia, temp=intent.temp, no_coffee=bool(intent.no_coffee), like=intent.like,
               size=intent.size, popular=bool(intent.popular),
               compare="cheaper" if intent.cheaper else None)


@dataclass(frozen=True)
class PriceRange:
    lo: int | None = None
    lo_op: str | None = None  # "gt" | "gte"
    hi: int | None = None
    hi_op: str | None = None  # "lt" | "lte"


# Thứ tự kiểm tra quan trọng: "rẻ hơn 30k" là cận trên dù có chữ "hơn".
_LT_WORDS = ("duoi", "it hon", "re hon", "nho hon", "thap hon", "chua toi", "chua den", "khong toi",
             "khong den")
_LTE_WORDS = ("toi da", "khong qua", "do lai", "do xuong", "tro lai", "tro xuong", "nhieu nhat")
_GTE_WORDS = ("tro len", "toi thieu", "it nhat")
_GT_WORDS = ("tren", "hon", "lon hon", "cao hon", "vuot")
_ABOUT_WORDS = ("tam", "khoang", "quanh", "co", "con", "dung", "le")  # "tầm 30k", "còn đúng 15 ngàn lẻ" = tối đa (như giai đoạn 2, Q3)


# "món nào rẻ", "giá mềm mềm", "bình dân thôi": muốn rẻ mà không nói số → xếp món rẻ nhất lên đầu
_CHEAP_RE = re.compile(r"(?<!\w)(re|mem|binh dan|hat de|sinh vien|it tien|tiet kiem|vua tui tien)(?!\w)")


def is_cheap(gia: str | None) -> bool:
    text = normalize(gia or "")
    return bool(_CHEAP_RE.search(text)) and not any(ch.isdigit() for ch in text)


# "món đắt nhất", "ly nào mắc nhất"
_PRICIEST_RE = re.compile(r"(?<!\w)(dat|mac|cao) nhat(?!\w)")


def is_priciest(gia: str | None) -> bool:
    text = normalize(gia or "")
    return bool(_PRICIEST_RE.search(text)) and not any(ch.isdigit() for ch in text)


def _has(text: str, words: tuple[str, ...]) -> bool:
    return any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", text) for w in words)


# Giá viết bằng chữ (đã bỏ dấu): "ba chục", "hai mươi lăm nghìn", "hai lăm k", "mười lăm". Không có "tam": thường là "tầm mười lăm".
_ONES = {"mot": 1, "hai": 2, "ba": 3, "bon": 4, "tu": 4, "nam": 5, "lam": 5, "nham": 5, "sau": 6, "bay": 7, "chin": 9}
_TENS = "(mot|hai|ba|bon|nam|sau|bay|chin)"
_SPELLED_RE = re.compile(rf"(?<!\w)(?:{_TENS} (?:muoi|chuc)|(muoi)|{_TENS}(?= (?:lam|nham)))(?: ({'|'.join(_ONES)}))?(?!\w)"
                         r"(?: (?:nghin|ngan|ngin|canh|k)(?!\w))?")
_TWENTY_SOMETHING = re.compile(r"(?<!\d)([1-9])0 ?k? ?may(?!\w)")  # "20 mấy ngàn" → từ 20k tới dưới 30k


def _digits(text: str) -> str:
    return _SPELLED_RE.sub(lambda m: f"{(1 if m[2] else _ONES[m[1] or m[3]]) * 10 + _ONES.get(m[4], 0)}k", text)


def parse_price_range(text: str | None) -> PriceRange | None:
    """Cụm giá khách nói → khoảng giá. None = không đọc được → hỏi lại, không đoán.

    "dưới 30k" → < 30.000 · "tối đa 30k" / "tầm 30k" → ≤ · "trên 30k" / "hơn 30k" → > ·
    "từ 30k" / "30k trở lên" / "ít nhất 30k" → ≥ · "từ 20 đến 30k" / "20-30k" → 20.000 ≤ giá ≤ 30.000 ·
    chỉ có số ("30k") → < (chặt hơn, như Q3).
    """
    if not text or not text.strip():
        return None
    t = _digits(normalize(text))
    if tens := _TWENTY_SOMETHING.search(t):
        lo = int(tens[1]) * 10_000
        return PriceRange(lo=lo, lo_op="gte", hi=lo + 10_000, hi_op="lt")
    found = list(_BUDGET_RE.finditer(t))
    amounts = [_amount(m) for m in found]
    if not amounts or None in amounts:
        return None
    if len(amounts) >= 2:
        lo, hi = sorted(amounts[:2])
        return PriceRange(lo=lo, lo_op="gt" if _has(t, ("tren",)) else "gte", hi=hi, hi_op="lt" if _has(t, ("duoi",)) else "lte")
    value = amounts[0]
    if _has(t, _LT_WORDS):
        return PriceRange(hi=value, hi_op="lt")
    if _has(t, _LTE_WORDS):
        return PriceRange(hi=value, hi_op="lte")
    if _has(t, _GTE_WORDS) or re.match(r"tu(?!\w)", t):
        return PriceRange(lo=value, lo_op="gte")
    if _has(t, _GT_WORDS):
        return PriceRange(lo=value, lo_op="gt")
    if _has(t, _ABOUT_WORDS):
        return PriceRange(hi=value, hi_op="lte")
    return PriceRange(hi=value, hi_op="lt")


@dataclass(frozen=True)
class Weather:
    temp_c: float
    rainy: bool = False
    description: str | None = None  # "mưa nhẹ" (OpenWeatherMap lang=vi)


@dataclass(frozen=True)
class Thresholds:
    """Q6: ≥ cold_min → ưu tiên món lạnh; ≤ hot_max hoặc mưa → ưu tiên món nóng (để trong .env)."""
    cold_min: float = 30.0
    hot_max: float = 22.0


@dataclass(frozen=True)
class Constraints:
    budget: int | None = None  # cận TRÊN của giá
    budget_op: str | None = None  # "lt" | "lte"
    min_budget: int | None = None  # cận DƯỚI ("trên 30k", "từ 30k trở lên", "đắt hơn")
    min_op: str | None = None  # "gt" | "gte"
    temp: str | None = None  # "hot" | "cold"
    no_coffee: bool = False
    size: str | None = None
    like: str | None = None
    cheap: bool = False  # muốn rẻ, không nói số → xếp theo giá
    priciest: bool = False  # "món đắt nhất" → chỉ món có giá cao nhất, tính theo size đắt nhất
    exclude: tuple[str, ...] = ()  # món đã gợi ý ở lượt trước ("rẻ hơn chút")


@dataclass
class Result:
    status: str  # "recommend" | "clarify"
    text: str
    personal: list[dict] = field(default_factory=list)  # tab "Dành cho bạn"
    popular: list[dict] = field(default_factory=list)  # tab "Bán chạy"
    default_tab: str | None = None  # "personal" | "popular"
    constraints: dict | None = None  # lưu vào lịch sử cho câu nối tiếp
    based_on: list[str] = field(default_factory=list)  # "weather" / "purchases" nêu trong lý do của thẻ đang hiện
    sold: bool = False  # tab "Bán chạy" có số ly bán thật → mới được nói "bán chạy"


def weather_pref(weather: Weather | None, th: Thresholds) -> str | None:
    """Nóng ≥ 30 °C thắng cả khi có mưa rào mùa hè; còn lại ≤ 22 °C hoặc mưa → nóng."""
    if weather is None:
        return None
    if weather.temp_c >= th.cold_min:
        return "cold"
    if weather.temp_c <= th.hot_max or weather.rainy:
        return "hot"
    return None


def constraints_from(ask: Ask, previous: dict | None) -> tuple[Constraints | None, str | None]:
    """Điều kiện khách nói (+ ràng buộc lượt gợi ý trước) → (ràng buộc, câu hỏi lại nếu thiếu)."""
    r = PriceRange()
    cheap = is_cheap(ask.gia) and parse_price_range(ask.gia) is None
    priciest = is_priciest(ask.gia)
    if ask.gia and not cheap and not priciest:
        r = parse_price_range(ask.gia)
        if r is None:
            return None, ASK_BUDGET
    c = Constraints(budget=r.hi, budget_op=r.hi_op, min_budget=r.lo, min_op=r.lo_op,
                    temp=ask.temp, no_coffee=bool(ask.no_coffee),
                    size=ask.size if ask.size in ("S", "M", "L") else None,
                    like=(ask.like or "").strip() or None, cheap=cheap, priciest=priciest, exclude=ask.skip)
    if ask.compare not in ("cheaper", "pricier"):
        return c, None
    if max(r.lo or 0, r.hi or 0) <= MAX_DIFFERENCE:  # không nói giá, hoặc "rẻ hơn 5k" = bớt 5k chứ không phải dưới 5k
        r = PriceRange()
    elif ask.compare == "pricier" and _bare_amount(ask.gia):  # "đắt hơn 30k" mà gia chỉ là "30k"
        r = PriceRange(lo=r.hi, lo_op="gt")
    cheaper = ask.compare == "cheaper"
    # thiếu max_price: lịch sử lưu trước khi có trường này
    if not previous or not previous.get("min_price") or not (cheaper or previous.get("max_price")):
        if r.lo or r.hi:  # không có món nào để so nhưng khách đã nói mức giá → dùng mức đó, khỏi hỏi lại
            return replace(c, budget=r.hi, budget_op=r.hi_op, min_budget=r.lo, min_op=r.lo_op), None
        return None, ASK_CHEAPER if cheaper else ASK_PRICIER
    # Giữ điều kiện cũ khách chưa nói lại, bỏ các món đã gợi ý; giá mới thay khoảng giá cũ.
    keep = dict(temp=c.temp or previous.get("temp"),
                no_coffee=c.no_coffee or bool(previous.get("no_coffee")),
                size=c.size or previous.get("size"), like=c.like or previous.get("like"),
                exclude=tuple(previous.get("shown") or ()))
    if cheaper:  # rẻ hơn món rẻ nhất vừa gợi ý
        return _with_said_price(PriceRange(hi=int(previous["min_price"]), hi_op="lt"), r, keep), None
    # D2 (11/12/2026): đắt hơn món ĐẮT NHẤT vừa gợi ý
    return _with_said_price(PriceRange(lo=int(previous["max_price"]), lo_op="gt"), r, keep), None


def _bare_amount(gia: str | None) -> bool:
    """Cụm giá chỉ có số tiền ("30k", "30 nghìn"), không có chữ dưới / trên / tầm."""
    return bool(gia) and _BUDGET_RE.fullmatch(normalize(gia).strip()) is not None


def _with_said_price(than_before: PriceRange, said: PriceRange, keep: dict) -> Constraints:
    """Giá so với món trước + giá khách nói trong câu. Khách nói cận nào thì dùng cận đó; so với món trước chỉ bù cận
    còn thiếu ("rẻ hơn nhưng trên 20k"). Hai bên trái nhau (không còn khoảng giá nào) → chỉ theo giá khách nói."""
    hi, hi_op = (said.hi, said.hi_op) if said.hi else (than_before.hi, than_before.hi_op)
    lo, lo_op = (said.lo, said.lo_op) if said.lo else (than_before.lo, than_before.lo_op)
    if hi and lo and lo >= hi and (said.hi or said.lo):
        hi, hi_op, lo, lo_op = said.hi, said.hi_op, said.lo, said.lo_op
    return Constraints(budget=hi, budget_op=hi_op, min_budget=lo, min_op=lo_op, **keep)


def fit(p: dict, c: Constraints) -> tuple[str, int] | None:
    """(size, giá) rẻ nhất thỏa mọi ràng buộc cứng; None nếu món bị loại."""
    prices = _fitting_prices(p, c)
    if not prices:
        return None
    return min(prices, key=lambda sv: (sv[1], PRICE_SIZES.index(sv[0])))


def _fitting_prices(p: dict, c: Constraints) -> list[tuple[str, int]]:
    """Mọi (size, giá) của món thỏa ràng buộc cứng; [] nếu món bị loại."""
    if p.get("is_available") is False or p.get("id") in c.exclude:
        return []
    if c.temp and p.get("temperature") not in (c.temp, "both"):  # thiếu nóng/đá → loại
        return []
    if c.no_coffee and has_coffee(p) is not False:  # thiếu thành phần → không coi là "không cà phê"
        return []
    prices = [(s, v) for s, v in (p.get("price") or {}).items()
              if s in PRICE_SIZES and isinstance(v, int) and not isinstance(v, bool) and v > 0]
    if c.size:
        prices = [(s, v) for s, v in prices if s == c.size]
    if c.budget is not None:
        prices = [(s, v) for s, v in prices
                  if (v < c.budget if c.budget_op == "lt" else v <= c.budget)]
    if c.min_budget is not None:
        prices = [(s, v) for s, v in prices
                  if (v > c.min_budget if c.min_op == "gt" else v >= c.min_budget)]
    return prices


# "không chứa trà", "trà sữa không trân châu", "không trà, không cà phê", "có xoài hoặc đào": các chữ nối này cắt `loai`
# thành từng loại món. Sau chữ phủ định là loại khách TRÁNH, tới khi gặp "có"
# (bộ công cụ chỉ có khong_ca_phe; đổi công cụ phải train lại → đọc ở đây).
_JOIN = re.compile(r"(?<!\w)(?:(?P<no>(?:khong|tru)(?:\s+(?:chua|co|phai|uong|dung|can|lay|bo))?)|(?P<yes>co)|(?P<alt>hoac|hay)"
                   r"|va|voi|lan)(?!\w)|(?P<slash>/)|[,&+]")


def _kinds(like: str) -> tuple[tastes.Tastes | None, list[list[str]], list[str]]:
    """`loai` → (vị, các loại muốn, các loại tránh), chữ đã bỏ dấu. "trà có xoài hoặc đào" → muốn [[tra], [xoai, dao]]:
    mỗi nhóm phải khớp ít nhất một."""
    text = expand(normalize(like)).removeprefix("mon ")
    if taste := tastes.parse(like):  # "ngọt", "trà ít ngọt" → theo vị admin chọn, kèm loại món nếu có
        text = expand(taste.rest)
    want, avoid, pos, no, alt = [], [], 0, False, False
    for m in (*_JOIN.finditer(text), None):
        words = expand(text[pos:m.start() if m else None])
        if words and no:
            avoid.append(words)
        elif words and alt and want:
            want[-1].append(words)
        elif words:
            want.append([words])
        if m:
            pos = m.end()
            no = bool(m["no"]) or no and not m["yes"]
            alt = bool(m["alt"] or m["slash"]) or alt and not words
    return taste, want, avoid


def like_parts(like: str | None) -> tuple[set[str], set[str], list[list[str]], list[str]]:
    """`loai` → (vị muốn, vị tránh, loại muốn, loại tránh)."""
    taste, want, avoid = _kinds(like) if like else (None, [], [])
    return set(taste.want if taste else ()), set(taste.avoid if taste else ()), want, avoid


def like_text(want_t: set[str], avoid_t: set[str], want: list[list[str]], avoid: list[str], products: list[dict]) -> str | None:
    """Ngược lại của like_parts: "trà chua và ngọt, không sả"."""
    names = [normalize(str(p.get(k) or "")) for p in products for k in ("name", "category")]
    kinds = [" hoac ".join(group) for group in want]
    kinds = [k if any(re.search(rf"(?<!\w){re.escape(k)}(?!\w)", n) for n in names) else f"co {k}" for k in kinds]
    kinds.sort(key=lambda k: k.startswith("co "))
    wish = " va ".join(normalize(word) for key, word in tastes.LABELS.items() if key in want_t)
    no = [normalize(word) for key, word in tastes.LABELS.items() if key in avoid_t] + avoid
    text = ", ".join(x for x in (" ".join([*kinds, wish]).strip(), *(f"khong {x}" for x in no)) if x)
    return with_marks(text, products) or None


def _mentions(p: dict, words: str) -> bool:
    """So từng ô một: "cà phê sữa" không được khớp nhờ danh mục "Cà phê" đứng cạnh thành phần "Sữa đặc"."""
    find = re.compile(rf"(?<!\w){re.escape(words)}(?!\w)")
    return any(find.search(normalize(str(t))) for t in (p.get("name"), p.get("category"), *(p.get("ingredients") or [])) if t)


def _wanted(p: dict, kind: str) -> bool:
    """Món thuộc loại khách muốn. Muốn "trà" thì không tính trà sữa; TRÁNH "trà" thì có (_may_have).
    Muốn cà phê thì phải có cà phê trong thành phần: món cacao cũng nằm ở danh mục "Cà phê"."""
    if _COFFEE_RE.fullmatch(kind) and (coffee := has_coffee(p)) is not None:
        return coffee
    tea = in_tea(p, kind)
    return _mentions(p, kind) if tea is None else tea


def _may_have(p: dict, kind: str) -> bool:
    """Món có thể có loại khách tránh. Thiếu thành phần → coi là có, như "không cà phê"; cà phê xét theo thành phần."""
    if _COFFEE_RE.fullmatch(kind):
        return has_coffee(p) is not False
    return not any(isinstance(i, str) and i.strip() for i in p.get("ingredients") or []) or _mentions(p, kind)


def _likes(p: dict, like: str | None) -> bool:
    if not like:
        return False
    taste, want, avoid = _kinds(like)
    if taste and not taste.match(p):
        return False
    if any(_may_have(p, k) for k in avoid):
        return False
    return bool(taste or want or avoid) and all(any(_wanted(p, k) for k in kinds) for kinds in want)


def _head(kind: str, products: list[dict]) -> str | None:
    """Danh mục đứng đầu cụm khách nói: "tra sua dam tra" → "tra sua". None = không bắt đầu bằng danh mục nào."""
    kinds, words = {normalize(str(p.get("category") or "")) for p in products}, kind.split()
    return next((h for n in range(len(words) - 1, 0, -1) if (h := " ".join(words[:n])) in kinds), None)


def _as_typed(like: str, words: str) -> str:
    """Cụm đã bỏ dấu → đúng chữ khách gõ trong `like`."""
    typed, n = like.replace(",", " ").split(), len(words.split())
    return next((t for i in range(len(typed)) if normalize(t := " ".join(typed[i:i + n])) == words), words)


def drop_unknown_kind(products: list[dict], c: Constraints) -> tuple[Constraints, str | None]:
    """Cả menu không món nào hợp hết `like` → bỏ phần không đáp ứng được, giữ phần còn lại ("trà sữa đậm trà" → trà sữa), trả về kèm câu nói rõ
    phần nào không có. Không giữ được gì ("sinh tố", hoặc "món ngọt" khi chưa món nào chọn vị) → NO_SUCH_KIND, KHÔNG gọi món khác bằng
    tên loại đó (máy thật 13/12/2026: "món ngọt" ra Cà phê đen).
    Có nguyên liệu / loại khách tránh thì giữ hết: bỏ đi là đưa lại đúng thứ khách không muốn → recommend() nói không có."""
    if not c.like:
        return c, None
    want_t, avoid_t, want, avoid = like_parts(c.like)
    if any(_likes(p, c.like) for p in products) or avoid:
        return replace(c, like=with_marks(c.like, products)), None

    def found(kinds, yes=(), no=()) -> bool:
        like = like_text(set(yes), set(no), kinds, [], products)
        return like is not None and any(_likes(p, like) for p in products)

    kept, lost = [], []
    for group in want:
        if found([*kept, group]):
            kept.append(group)
        elif not kept and (head := _head(group[0], products)) and found([[head]]):
            kept.append([head])
            lost.append(_as_typed(c.like, group[0].removeprefix(head).strip()))
        else:
            lost.append(_as_typed(c.like, " hoac ".join(group)))
    # bỏ ít vị nhất: thử bỏ từng vị (vị muốn trước), rồi mới bỏ hết
    keys = [k for k in tastes.LABELS if k in want_t] + [k for k in tastes.LABELS if k in avoid_t]
    drop = next((d for d in (set(), *({k} for k in keys)) if found(kept, want_t - d, avoid_t - d)), set(keys))
    kind, like = like_text(set(), set(), kept, [], products), like_text(want_t - drop, avoid_t - drop, kept, [], products)
    if like is None:
        return replace(c, like=None), NO_SUCH_KIND
    said, name = [], f"món {kind}" if kind else "món"
    if lost:
        said.append(f"mình chưa tìm được {name} đúng ý \"{', '.join(lost)}\"")
    if missing := [tastes.LABELS[k] for k in keys if k in drop & want_t]:
        said.append(f"mình chưa tìm được {name} có vị {', '.join(missing)}")
    for k in (k for k in keys if k in drop & avoid_t):
        every = all(k in (p.get("tastes") or []) for p in products if _likes(p, like))
        said.append(f"các {name} đều có vị {tastes.LABELS[k]}" if every else f"mình chưa tìm được {name} không {tastes.LABELS[k]}")
    return replace(c, like=like), f"Dạ, {', '.join(said)}."


_KIND_WORDS = (*tastes.LABELS.values(), "món", "có", "không", "hơi", "vị", "và", "hoặc")


def with_marks(like: str, products: list[dict]) -> str:
    """Khách gõ không dấu ("tra", "co sua") → chữ có dấu như trong menu, để câu trả lời không viết "món tra nóng".
    Khách gõ có dấu thì giữ nguyên; chữ không có trong menu cũng giữ nguyên."""
    if "," in like:
        return ", ".join(with_marks(part.strip(), products) for part in like.split(","))
    words = like.split()
    if normalize(like) != " ".join(words).lower():
        return like
    marked: dict[str, str] = {}
    for text in (*_KIND_WORDS, *(p.get("category") or "" for p in products), *(p.get("name") or "" for p in products),
                 *(str(i) for p in products for i in p.get("ingredients") or [])):
        parts = re.findall(r"\w+", unicodedata.normalize("NFC", text).lower())
        for i in range(len(parts)):
            for j in range(i + 1, len(parts) + 1):
                phrase = " ".join(parts[i:j])
                marked.setdefault(normalize(phrase), phrase)
    out, i = [], 0
    while i < len(words):  # cụm dài trước: "sua chua" = "sữa chua", không ghép từng chữ
        j = next((j for j in range(len(words), i, -1) if normalize(" ".join(words[i:j])) in marked), None)
        out.append(marked[normalize(" ".join(words[i:j]))] if j else words[i])
        i = j or i + 1
    return " ".join(out)


def describe(c: Constraints) -> str:
    """Ràng buộc bằng chữ ("món đá không cà phê dưới 30.000đ") — ghi vào câu trả lời để model
    đọc lịch sử là chép lại được ở câu nối tiếp."""
    temp = {"hot": "nóng", "cold": "đá"}.get(c.temp or "")
    like = c.like.removeprefix("món ").strip() if c.like else None
    like, no, avoid = (like or "").partition(", không ")  # "trà chua, không sả" → "món trà chua nóng dưới 25k, không sả"
    taste = tastes.parse(like)
    after = bool(like) and (like.startswith("có ") or (taste is not None and not taste.rest))  # "món đá ngọt"
    parts = ["món"]
    if like and not after:
        parts.append(like)
    if temp:
        parts.append(temp)
    if after:
        parts.append(like)
    if c.size:
        parts.append(f"size {c.size}")
    if c.no_coffee:
        parts.append("không cà phê")
    if c.cheap:
        parts.append("giá mềm")
    if c.priciest:
        parts.append("đắt nhất")
    if price := price_text(c):
        parts.append(price)
    return " ".join(parts) + no + avoid


def price_text(c: Constraints) -> str | None:
    """Khoảng giá bằng chữ; parse_price_range() đọc lại được."""
    lo, hi = c.min_budget, c.budget
    if lo is not None and hi is not None:
        return ("trên " if c.min_op == "gt" else "từ ") + money(lo) + (" dưới " if c.budget_op == "lt" else " đến ") + money(hi)
    if lo is not None:
        return f"trên {money(lo)}" if c.min_op == "gt" else f"từ {money(lo)} trở lên"
    return ("dưới " if c.budget_op == "lt" else "tối đa ") + money(hi) if hi is not None else None


def _item(p: dict, size_price: tuple[str, int], reasons: list[str]) -> dict:
    size, price = size_price
    return {"product_id": p.get("id"), "name": p.get("name", ""), "size": size, "price": price,
            "image_url": p.get("image_url") or "", "reason": ", ".join(reasons[:2])}


def _extra_reasons(p: dict, c: Constraints) -> list[str]:
    out = []
    if _likes(p, c.like):
        out.append(f"đúng món {c.like.removeprefix('món ').strip()} bạn muốn")
    if c.no_coffee:
        out.append("không có cà phê")
    return out


def _end_of_range(products: list[dict], c: Constraints) -> str | None:
    """"rẻ hơn" / "đắt hơn" mà hết món: nói rõ món rẻ nhất / đắt nhất, TÍNH CẢ món vừa gợi ý.
    (Bỏ món vừa gợi ý ra khỏi phép so thì câu "rẻ nhất là…" thành sai — app thật 12/12/2026.)
    None = món vừa gợi ý không còn bán → để _relax() gợi ý nới như thường."""
    cheaper = c.budget is not None
    loose = replace(c, exclude=(), budget=None, budget_op=None, min_budget=None, min_op=None)
    pick = min if cheaper else max
    found = [(pick(prices, key=lambda sv: sv[1]), p) for p in products if (prices := _fitting_prices(p, loose))]
    if not found:
        return None
    price = pick(sv[1] for sv, _p in found)
    # cùng giá thì nhắc món khách vừa thấy
    (size, _), p = min((x for x in found if x[0][1] == price),
                       key=lambda x: (x[1].get("id") not in c.exclude, normalize(x[1].get("name", ""))))
    if p.get("id") not in c.exclude:
        return None
    dish = f"{p.get('name')}{'' if size == 'default' else f' size {size}'} {money(price)}"
    word = "rẻ nhất" if cheaper else "đắt nhất"
    beyond = price < c.budget if cheaper else price > c.min_budget
    if beyond:  # cùng món vừa gợi ý nhưng size khác: có thật sự rẻ / đắt hơn
        return f"Dạ, {'rẻ hơn' if cheaper else 'đắt hơn'} thì còn {dish}, là {describe(loose)} {word} của quán ạ."
    return f"Dạ, {dish} mình vừa gợi ý đã là {describe(loose)} {word} của quán rồi ạ."


def _edge(products: list[dict], c: Constraints, loose: Constraints, pick) -> tuple[str, str, int] | None:
    """(mô tả, món + size + giá, giá) của món rẻ nhất (pick=min) / đắt nhất (pick=max) khi bỏ điều kiện giá."""
    found = [(pick(prices, key=lambda sv: sv[1]), p) for p in products if (prices := _fitting_prices(p, loose))]
    if not found:
        return None
    (size, price), p = pick(found, key=lambda x: (x[0][1], normalize(x[1].get("name", ""))))
    return describe(loose).capitalize(), f"{p.get('name')}{'' if size == 'default' else f' size {size}'} {money(price)}", price


def _relax(menu: list[dict], c: Constraints, more: bool = False) -> tuple[str, str | None]:
    """Không có món nào: gợi ý nới ĐÚNG 1 ràng buộc (ngân sách → nóng/đá → size → một vị) → (câu trả lời, điều kiện mời khách bỏ,
    tên như said._DROP). Không bao giờ đề nghị bỏ thứ khách muốn TRÁNH ("không cà phê", "không sữa").
    more: khách xin món khác → có thể là đã gợi ý hết."""
    products = [p for p in menu if not c.like or _likes(p, c.like)]
    if c.exclude and not more and (text := _end_of_range(products, c)):
        return text, None
    head = f"Dạ, hiện quán không có {describe(c)}."
    if more and any(fit(p, replace(c, exclude=())) for p in products):
        head = f"Dạ, mình đã gợi ý hết {describe(c)} của quán rồi ạ."
    if not more and c.budget is not None and (edge := _edge(products, c, replace(c, budget=None, budget_op=None), min)):
        what, dish, price = edge
        return f"{head} {what} rẻ nhất là {dish}. Bạn muốn xem các món tối đa {money(price)} không?", None
    if not more and c.min_budget is not None and (edge := _edge(products, c, replace(c, min_budget=None, min_op=None), max)):
        what, dish, price = edge
        return f"{head} {what} đắt nhất là {dish}. Bạn muốn xem các món từ {money(price)} trở xuống không?", None
    want_t, avoid_t, want, avoid = like_parts(c.like)
    looser = [("gia", price_text(c), replace(c, budget=None, min_budget=None))] if more and price_text(c) else []
    looser += [("nong_da", {"hot": "nóng", "cold": "đá"}[c.temp], replace(c, temp=None))] if c.temp else []
    looser += [("size", f"size {c.size}", replace(c, size=None))] if c.size else []
    looser += [(key, f"vị {word}", replace(c, like=like_text(want_t - {key}, avoid_t, want, avoid, menu)))
               for key, word in tastes.LABELS.items() if key in want_t]
    for key, word, loose in looser:
        n = sum(1 for p in menu if (not loose.like or _likes(p, loose.like)) and fit(p, loose))
        if n:
            return f"{head} Nếu bỏ điều kiện \"{word}\" thì {'còn' if c.exclude else 'có'} {n} món. Bạn muốn xem không?", key
    return f"{head} Bạn thử đổi điều kiện giúp mình nhé.", None


_RULE_KEYS = ("budget", "min_budget", "temp", "no_coffee", "size", "like", "cheap", "priciest")


def is_personal(ask: Ask, c: Constraints, previous: dict | None = None) -> bool:
    """Chỉ MỘT tab mỗi câu gợi ý (11/12/2026):
    - khách nói rõ điều kiện (ngân sách, nóng/đá, không cà phê, loại thích, size) → "Dành cho bạn",
      đúng điều kiện đó; thời tiết → lịch sử mua chỉ dùng để XẾP THỨ TỰ trong tab;
    - hỏi chung chung ("nên uống gì") hoặc hỏi món bán chạy → chỉ "Bán chạy" (có điều kiện thì vẫn lọc);
    - "rẻ hơn" / "đắt hơn" → GIỮ tab của lượt gợi ý trước (lượt trước là Bán chạy thì vẫn Bán chạy).
    """
    if ask.weather_requested:
        return True
    if ask.popular:
        return False
    if ask.compare and previous:
        if "tab" in previous:
            return previous["tab"] == "personal"
        return any(previous.get(k) for k in _RULE_KEYS)  # lịch sử trước khi lưu "tab"
    return c != Constraints(exclude=c.exclude)


def weather_may_apply(ask: Ask, c: Constraints, previous: dict | None = None) -> bool:
    """Thời tiết có thể đổi gợi ý của câu này không (16/12/2026: lần gợi ý đầu trong phiên hỏi vị trí):
    - khách đã tự nói nóng/đá, hỏi món rẻ / đắt nhất (xếp theo giá), hoặc hỏi đích danh món bán chạy → không;
    - "rẻ hơn" / "đắt hơn" → giữ tab lượt trước: chỉ khi lượt trước là "Dành cho bạn";
    - còn lại (kể cả hỏi chung chung "nên uống gì") → có: trời rõ nóng / lạnh thì câu chung chung
      cũng ra tab "Dành cho bạn" xếp theo thời tiết (xem recommend()).
    """
    if ask.weather_requested:
        return True
    if c.temp or c.cheap or c.priciest or ask.popular:
        return False
    if ask.compare and previous:
        return is_personal(ask, c, previous)
    return True


def _weather_text(weather: Weather, th: Thresholds) -> str:
    """Câu mở đầu khi câu chung chung đổi sang tab "Dành cho bạn" nhờ thời tiết. Không ghi "đá" / "nóng"
    để model đọc lịch sử không chép thành điều kiện của khách ở câu sau."""
    now = "trời đang mưa" if weather.rainy and weather.temp_c > th.hot_max else f"trời đang {round(weather.temp_c)}°C"
    return f"Dạ, {now}, mình gợi ý theo thời tiết chỗ bạn nhé:"


def recommend(products: list[dict], ask: Ask, *, weather: Weather | None = None,
              purchases: dict[str, int] | None = None, popular: dict[str, int] | None = None,
              previous: dict | None = None, thresholds: Thresholds = Thresholds()) -> Result:
    """Ý định recommend → MỘT tab × tối đa 5 món (xem is_personal()).

    purchases: {product_id: số ly khách đã mua (đơn hoàn tất)}; popular: {product_id: số ly 30 ngày}.
    previous: `constraints` của lượt gợi ý trước (cho "rẻ hơn" / "đắt hơn").
    """
    c, ask_again = constraints_from(ask, previous)
    if c is None:
        return Result("clarify", ask_again)
    if ask.weather_requested and weather is None:
        return Result("clarify", "Dạ, mình chưa xem được thời tiết chỗ bạn. Bạn thử lại sau hoặc cho mình biết trời đang nóng, lạnh hay mưa nhé.")
    purchases, popular = purchases or {}, popular or {}
    menu = products
    c, unknown_kind = drop_unknown_kind(products, c)
    rules = {k: v for k, v in asdict(c).items() if k != "exclude" and v not in (None, False)}
    if ask.skip:
        rules["seen"] = list(ask.skip)
    if c.like:  # khách nêu loại → chỉ gợi ý món đúng loại, không chèn món khác loại cho đủ 5 thẻ
        products = [p for p in products if _likes(p, c.like)]
    cands = [(p, fp) for p in products if (fp := fit(p, c))]
    if not cands:
        text, offer = _relax(menu, c, more=bool(ask.skip))
        return Result("clarify", text, constraints=rules | ({"offer": offer} if offer else {}))
    if c.priciest:
        cands = [(p, max(_fitting_prices(p, c), key=lambda sv: sv[1])) for p, _fp in cands]
        top = max(price for _p, (_size, price) in cands)
        cands = [x for x in cands if x[1][1] == top]

    def name_key(p):
        return normalize(p.get("name", ""))

    personal = is_personal(ask, c, previous)
    # Hỏi chung chung + trời rõ nóng / lạnh → tab "Dành cho bạn" theo thời tiết; trời dễ chịu → "Bán chạy" như cũ.
    by_weather = (not personal and weather_may_apply(ask, c, previous)
                  and weather_pref(weather, thresholds) is not None)
    if personal or by_weather:
        # Khách đã nói rõ nóng/đá thì thời tiết không đổi thứ tự (đã lọc đúng ý khách).
        pref = None if c.temp else weather_pref(weather, thresholds)
        if ask.weather_requested and ask.popular:
            cands = [x for x in cands if popular.get(x[0].get("id"), 0) > 0] or cands
        if ask.weather_requested and not c.temp and pref is None:
            pref = "both"  # Trời ôn hòa: ưu tiên món có thể chọn cả nóng và đá.

        def w_score(p):
            kind = p.get("temperature")
            return 2 if kind == pref else 1 if kind == "both" else 0

        ranked = sorted(cands, key=lambda x: (x[1][1] if c.cheap else 0, -(w_score(x[0]) if pref else 0),
                                              -purchases.get(x[0].get("id"), 0),
                                              -popular.get(x[0].get("id"), 0), name_key(x[0])))
        items, based_on = [], []
        if pref and any(w_score(p) > 0 for p, _fp in ranked[:PER_TAB]):
            based_on.append("weather")
        if any(purchases.get(p.get("id"), 0) for p, _fp in ranked[:PER_TAB]):
            based_on.append("purchases")
        for p, fp in ranked[:PER_TAB]:
            reasons = []
            if pref and w_score(p) > 0:
                if pref == "both":
                    reasons.append("có thể chọn nóng hoặc đá")
                elif pref == "cold":
                    reasons.append(f"trời đang {round(weather.temp_c)}°C, món đá cho mát")
                elif weather.rainy and weather.temp_c > thresholds.hot_max:
                    reasons.append("trời đang mưa, uống nóng cho ấm")
                else:
                    reasons.append(f"trời đang {round(weather.temp_c)}°C, uống nóng cho ấm")
            n = purchases.get(p.get("id"), 0)
            if n:
                reasons.append("bạn hay gọi món này" if n >= 2 else "bạn từng gọi món này")
            items.append(_item(p, fp, reasons + _extra_reasons(p, c)))
        personal, best, tab, sold = items, [], "personal", False
        text = f"Dạ, {describe(c)} cho bạn:" if not by_weather else _weather_text(weather, thresholds)
        if ask.weather_requested and weather is not None:
            rain = ", có mưa" if weather.rainy else ""
            text = f"Dạ, chỗ bạn đang {round(weather.temp_c)}°C{rain}. Bạn thử các {describe(c)} này nhé:"
    else:
        ranked = sorted(cands, key=lambda x: (x[1][1] if c.cheap else 0, -popular.get(x[0].get("id"), 0), name_key(x[0])))
        if ask.popular:  # hỏi đích danh món bán chạy → không chèn món chưa bán ly nào cho đủ thẻ
            ranked = [x for x in ranked if popular.get(x[0].get("id"), 0) > 0] or ranked
        items = []
        for p, fp in ranked[:PER_TAB]:
            n = popular.get(p.get("id"), 0)
            reasons = [f"bán {n} ly trong 30 ngày qua"] if n > 0 else []
            items.append(_item(p, fp, reasons + _extra_reasons(p, c)))
        personal, best, tab, based_on = [], items, "popular", []
        has_rule = c != Constraints(exclude=c.exclude)
        sold = any(popular.get(i["product_id"], 0) > 0 for i in items)
        if sold:
            text = f"Dạ, {describe(c)} bán chạy của quán:" if has_rule else "Dạ, món bán chạy của quán:"
        else:  # quán chưa có số ly bán / đọc lỗi → xếp theo tên, không nói là "bán chạy"
            text = f"Dạ, {describe(c)} cho bạn:" if has_rule else "Dạ, mình gợi ý cho bạn nhé:"

    if unknown_kind:
        what = describe(c) if c != Constraints(exclude=c.exclude) else "món" if sold else "vài món khác"
        text = f"{unknown_kind} Bạn xem thử {what}{' bán chạy' if sold else ''} của quán nhé:"

    prices = [i["price"] for i in items]
    shown = [i["product_id"] for i in items]
    rules.update(shown=shown, min_price=min(prices), max_price=max(prices),
                 tab=tab)  # "rẻ hơn" / "đắt hơn" dùng giá + giữ đúng tab này
    if ask.skip:
        rules["seen"] += shown
    return Result("recommend", text, personal, best, tab, rules, based_on, sold)
