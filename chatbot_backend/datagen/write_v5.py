"""Câu "model viết" (lần gọi 2) dựng bằng code từ dữ kiện → luôn đúng số liệu.

Dùng cho: (b) mẫu dạy viết câu; câu trả lời "model viết" trong lịch sử của mẫu (a).
Nhiều giọng (khuôn câu khác nhau); câu nào không qua writer.check() thì thử khuôn khác, hết khuôn → None.
Theo WRITE_PROMPT: mở đầu "Dạ,", 1–2 câu, xưng "mình", gọi "bạn", không khen thêm, không emoji; tối đa MAX_WORDS từ
(lúc chạy num_predict = writer.NUM_PREDICT token: câu dài bị cắt → bị loại).
"""

import random

from app import writer

MAX_WORDS = 25


def _low(s: str) -> str:
    return s[:1].lower() + s[1:] if s else s


def _prices(gia: dict) -> str:
    """{"S": "25.000đ", "M": "29.000đ"} → "size S 25.000đ, size M 29.000đ"; một giá → "25.000đ"."""
    if not gia:
        return ""
    if len(gia) == 1:
        return next(iter(gia.values()))
    return ", ".join(f"{s} {v}" for s, v in gia.items())


def _ingredients(p: dict, n: int = 2) -> str:
    items = [_low(i) for i in p.get("thanh_phan") or []][:n]
    if not items:
        return ""
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " và " + items[-1]


# ---- gợi ý món ---------------------------------------------------------------------------------

def _recommend(f: dict) -> list[str]:
    cond, mon = f["dieu_kien"], f["mon"]
    has_cond = cond != "món"
    a = mon[0]
    b = mon[1] if len(mon) > 1 else None
    out = []
    if "bán chạy" in cond and b:
        out.append(f"Dạ, {cond} của quán là {a['ten']} và {b['ten']} ạ, bạn xem thẻ món bên dưới nhé.")
        out.append(f"Dạ, {cond} hiện là {a['ten']} giá {a['gia']}, bạn xem thêm các món bên dưới nhé.")
    if has_cond:
        out.append(f"Dạ, {cond} thì bạn thử {a['ten']} size {a['size']} giá {a['gia']} nhé, "
                   f"các món khác ở thẻ bên dưới ạ.")
        out.append(f"Dạ, {cond} có {a['ten']} giá {a['gia']} ạ, bạn xem thêm thẻ món bên dưới nhé.")
        if b:
            out.append(f"Dạ, mình gợi ý {a['ten']} ({a['gia']}) và {b['ten']} ({b['gia']}), đều là {cond} ạ.")
            out.append(f"Dạ, {cond} có {a['ten']} giá {a['gia']} và {b['ten']} giá {b['gia']} nhé bạn.")
    else:
        if b:
            out.append(f"Dạ, mình gợi ý bạn {a['ten']} và {b['ten']} nhé, các món ở thẻ bên dưới ạ.")
            out.append(f"Dạ, bạn thử {a['ten']} hoặc {b['ten']} nhé, mình để thẻ món bên dưới ạ.")
        out.append(f"Dạ, bạn thử {a['ten']} size {a['size']} giá {a['gia']} nhé.")
    if a.get("ly_do"):
        out.append(f"Dạ, bạn thử {a['ten']} nhé, {a['ly_do']}.")
        if has_cond:
            out.append(f"Dạ, {cond} thì có {a['ten']} ({a['gia']}), {a['ly_do']} ạ.")
    return out


# ---- không có món ------------------------------------------------------------------------------

def _not_found(f: dict) -> list[str]:
    name = f["khong_co_mon"]
    groups = [_low(g) for g in f.get("quan_co_cac_nhom") or []]
    g_all = ", ".join(groups[:-1]) + " và " + groups[-1] if len(groups) > 1 else (groups[0] if groups else "")
    out = [f"Dạ, mình không tìm thấy {name} trong menu ạ."]
    if g_all:
        out += [f"Dạ, quán chưa có {name} ạ. Bạn xem thử các món {g_all} nhé.",
                f"Dạ, tiếc quá, quán không bán {name}. Quán có {g_all}, bạn tham khảo nhé.",
                f"Dạ, menu chưa có {name} ạ, bạn thử hỏi các món {groups[0]} nhé."]
    return out


# ---- thông tin một / hai món -------------------------------------------------------------------

def _product(p: dict) -> list[str]:
    ten, price, temp, ingr = p["ten"], _prices(p.get("gia") or {}), p.get("nong_da"), _ingredients(p)
    if p.get("con_ban") is False:
        out = [f"Dạ, {ten} hôm nay tạm hết rồi ạ."]
        if price:
            out.append(f"Dạ, {ten} hiện đang tạm hết ạ, giá thường là {price}.")
        return out
    out = []
    if price and temp and ingr:
        out.append(f"Dạ, {ten} giá {price}, {temp}, có {ingr} ạ.")
        out.append(f"Dạ, {ten} giá {price} ạ, món này {temp}.")
    if price and ingr:
        out.append(f"Dạ, {ten} giá {price}, thành phần có {ingr} ạ.")
    if price and temp:
        out.append(f"Dạ, {ten} giá {price} và {temp} ạ.")
    if price:
        out.append(f"Dạ, {ten} giá {price} ạ.")
    return out


def _short(p: dict) -> str | None:
    """Một vế cho câu hai món."""
    if "khong_co_mon" in p:
        return f"quán chưa có {p['khong_co_mon']}"
    if p.get("con_ban") is False:
        return f"{p['ten']} đang tạm hết"
    price = _prices(p.get("gia") or {})
    return f"{p['ten']} giá {price}" if price else None


def _two(f: dict) -> list[str]:
    parts = [_short(p) for p in f["cac_mon"]]
    if None in parts or len(parts) < 2:
        return []
    return [f"Dạ, {parts[0]}, còn {parts[1]} ạ.", f"Dạ, {parts[0]}; {parts[1]} nhé bạn."]


def candidates(facts: dict) -> list[str]:
    if "dieu_kien" in facts:
        return _recommend(facts)
    if "cac_mon" in facts:
        return _two(facts)
    if "khong_co_mon" in facts:
        return _not_found(facts)
    return _product(facts)


def compose(facts: dict, rng: random.Random) -> str | None:
    """Một câu ngẫu nhiên trong các khuôn hợp dữ kiện, đã qua writer.check(); không có → None."""
    ok = [t for t in candidates(facts) if len(t.split()) <= MAX_WORDS and writer.check(t, facts)]
    if not ok:
        return None
    if kind(facts) == "write_mon":  # khuôn xếp từ đủ ý nhất → ưu tiên 2 câu đầy đủ nhất còn qua kiểm tra
        ok = ok[:2]
    return rng.choice(ok)


def kind(facts: dict) -> str:
    """Nhóm của mẫu (b) theo dữ kiện."""
    if "dieu_kien" in facts:
        return "write_goi_y"
    if "khong_co_mon" in facts or any("khong_co_mon" in p for p in facts.get("cac_mon") or []):
        return "write_khong_co"
    return "write_mon"
