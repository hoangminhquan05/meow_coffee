"""Lần gọi 2 (cách D, tuần 2): model tự viết câu trả lời từ DỮ KIỆN công cụ trả về, code kiểm tra trước khi dùng.

Chỉ dùng cho câu cần diễn đạt (D3, 11/12/2026): gợi ý món, không tìm thấy món, hỏi nhiều thông tin một lúc.
Câu đơn giản (thông tin quán, chuyển nhân viên, 1 thông tin của 1 món) vẫn dùng câu mẫu → nhanh.

Kiểm tra (`check`): câu bị loại → dùng câu mẫu nếu
- có con số không có trong dữ kiện (giá, nhiệt độ, số ly…);
- nhắc đồ uống / thành phần không nằm trong dữ kiện (vd. bịa "trà ô long nóng");
- nói về caffeine / dị ứng / sức khỏe; quá dài; có gạch đầu dòng, thẻ công cụ.
Giới hạn: chỉ bắt được đồ uống có chữ "trà / cà phê / sữa / cacao / matcha / ô long…" chưa có trong dữ kiện;
tên bịa ghép từ chữ đã có ("trà" có trong dữ kiện + "gừng") hoặc kiểu khác ("nước chanh") không bắt được
→ ghi trong báo cáo.
"""

import json
import re

from .answers import SIZE_ORDER, money
from .catalog import normalize

WRITE_PROMPT = (
    "Bạn là nhân viên quán cà phê Meow Coffee, xưng \"mình\", gọi khách là \"bạn\". Viết câu trả lời "
    "tiếng Việt, 1–2 câu, dưới 25 từ, mở đầu bằng \"Dạ,\".\n"
    "CHỈ dùng đúng dữ liệu được cho. Không thêm món, giá, size, thành phần, thời tiết hay lời khen nào khác. "
    "Không nói về sức khỏe, caffeine, dị ứng.\n"
    "Khi gợi ý món: nhắc điều kiện, giới thiệu 1–2 món kèm lý do nếu có; thẻ món đã hiện bên dưới.\n"
    "Không gạch đầu dòng, không emoji."
)
MAX_LEN = 300
NUM_PREDICT = 70  # ~10 token/giây trên CPU; câu bị cắt giữa chừng → loại, dùng câu mẫu
TEMP_TEXT = {"hot": "chỉ có nóng", "cold": "chỉ có đá", "both": "có cả nóng và đá"}

_DRINK = re.compile(r"(?<!\w)(tra sua|tra|ca phe|cafe|coffee|cacao|matcha|bac xiu|latte|cappuccino|espresso|"
                    r"sua|tran chau|flan|kem|olong|o long|soda|nuoc ep|sinh to)(?!\w)")
# chỉ được nói nếu dữ kiện có (lý do gợi ý có "trời đang 33°C" thì mới được nhắc trời nóng)
_CONTEXT = re.compile(r"(?<!\w)(troi|thoi tiet|nang|mua|lanh|nong buc|mat me|ban chay|yeu thich|pho bien)(?!\w)")
_BANNED = re.compile(r"(?<!\w)(caffeine|cafein|cafeine|di ung|suc khoe|giam can|tot cho|benh|mat ngu)(?!\w)")
_NUMBER = re.compile(r"(\d+(?:[.,]\d{3})*(?:[.,]\d+)?)\s*(k|nghin|ngan|d|dong|vnd)?(?!\w)")
_MONEY_UNITS = ("k", "nghin", "ngan")


# ---- dữ kiện gửi cho model ------------------------------------------------------------------

def recommend_facts(condition: str, items: list[dict]) -> dict:
    """Kết quả goi_y (thẻ món đã xếp) → dữ kiện. condition = describe(ràng buộc) hoặc "món bán chạy"."""
    return {"dieu_kien": condition,
            "mon": [{"ten": i["name"], "size": i["size"], "gia": money(i["price"]),
                     **({"ly_do": i["reason"]} if i.get("reason") else {})} for i in items]}


def short_result(facts: dict) -> str:
    """Kết quả goi_y gọn để lưu lịch sử (model thấy ở lượt sau): điều kiện + tên món + giá."""
    dishes = "; ".join(f"{m['ten']} {m['size']} {m['gia']}" for m in facts["mon"])
    return f"Điều kiện: {facts['dieu_kien']}. Thẻ món: {dishes}."


def product_facts(p: dict) -> dict:
    """Một món trong menu → dữ kiện (giá mọi size, nóng/đá, thành phần, còn bán)."""
    price = p.get("price") or {}
    out = {"ten": p.get("name", ""),
           "gia": {s: money(price[s]) for s in SIZE_ORDER if isinstance(price.get(s), int)},
           "con_ban": p.get("is_available") is not False}
    if p.get("temperature") in TEMP_TEXT:
        out["nong_da"] = TEMP_TEXT[p["temperature"]]
    ingredients = [str(i).strip() for i in p.get("ingredients") or [] if str(i).strip()]
    if ingredients:
        out["thanh_phan"] = ingredients
    return out


def not_found_facts(name: str, products: list[dict]) -> dict:
    groups = sorted({p.get("category") for p in products if p.get("category")})
    return {"khong_co_mon": name, "quan_co_cac_nhom": groups}


# ---- kiểm tra câu model viết ----------------------------------------------------------------

def _strings(x) -> list[str]:
    if isinstance(x, str):
        return [x]
    if isinstance(x, dict):
        return [s for v in list(x.values()) + list(x.keys()) for s in _strings(v)]
    if isinstance(x, (list, tuple)):
        return [s for v in x for s in _strings(v)]
    return []


def _ints(x) -> set[int]:
    out = set()
    if isinstance(x, bool):
        return out
    if isinstance(x, int):
        return {x}
    if isinstance(x, dict):
        for v in x.values():
            out |= _ints(v)
    elif isinstance(x, (list, tuple)):
        for v in x:
            out |= _ints(v)
    return out


def _numbers(text: str) -> list[tuple[int, bool]]:
    """Các số trong chữ đã bỏ dấu → [(giá trị, là_tiền)]. "25.000d" / "25k" / "25 nghin" là tiền."""
    out = []
    for raw, unit in _NUMBER.findall(text):
        digits = re.sub(r"[.,](?=\d{3}(\D|$))", "", raw).replace(",", ".")
        try:
            value = float(digits)
        except ValueError:
            continue
        if unit in _MONEY_UNITS:
            value *= 1000
        out.append((int(round(value)), bool(unit) or value >= 1000))
    return out


def check(text: str | None, facts: dict) -> bool:
    """True nếu câu model viết chỉ dùng dữ kiện được cho (xem đầu file)."""
    t = (text or "").strip()
    if not t or len(t) > MAX_LEN or "<" in t or "{" in t or re.search(r"(^|\n)\s*[-*•]\s", t):
        return False
    n = normalize(t).replace("meow coffee", " ")
    if _BANNED.search(n):
        return False
    allowed_strings = [normalize(s) for s in _strings(facts)]
    context = " ".join(allowed_strings)
    if any(not re.search(rf"(?<!\w){m.group(1)}(?!\w)", context) for m in _CONTEXT.finditer(n)):
        return False
    allowed = _ints(facts) | {v for s in allowed_strings for v, _ in _numbers(s)}
    small = allowed | {1, 2, 3, len(facts.get("mon") or [])}
    for value, is_money in _numbers(n):
        if value not in (allowed if is_money else small):
            return False
    # bỏ mọi cụm có trong dữ kiện (tên món, nhóm, thành phần, điều kiện, lý do) rồi xem còn đồ uống nào lạ.
    # Chữ chung như "trà" / "sữa" được dùng riêng nếu đã có trong dữ kiện ("món trà mát" khi gợi ý toàn trà).
    for phrase in sorted(set(allowed_strings), key=len, reverse=True):
        if phrase.strip():
            n = re.sub(rf"(?<!\w){re.escape(phrase)}(?!\w)", " ", n)
    heads = {m.group(1) for s in allowed_strings for m in _DRINK.finditer(s)}
    return all(m.group(1) in heads for m in _DRINK.finditer(n))


def user_message(message: str, facts: dict) -> str:
    """Nội dung tin 'user' của lần gọi 2 — dùng chung cho chạy thật và dataset."""
    return f"Khách hỏi: {message}\nDữ liệu: {json.dumps(facts, ensure_ascii=False)}"
