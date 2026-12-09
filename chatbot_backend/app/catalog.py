"""Khớp tên món khách gõ (có/không dấu, thiếu chữ) với menu thật."""

import unicodedata

from rapidfuzz import fuzz

MIN_SCORE = 80  # dưới ngưỡng này coi như không thấy món
TIE_GAP = 5  # các món cách điểm cao nhất ≤ 5 → mơ hồ, phải hỏi lại


def normalize(text: str) -> str:
    """Bỏ dấu, chữ thường, gộp khoảng trắng: 'Bạc Xỉu' → 'bac xiu'."""
    text = text.replace("đ", "d").replace("Đ", "D")
    text = unicodedata.normalize("NFD", text)
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    return " ".join(text.lower().split())


# Cách khách hay viết tắt / viết kiểu khác (so sau khi đã bỏ dấu).
SYNONYMS = {"cafe": "ca phe", "caphe": "ca phe", "cf": "ca phe", "coffee": "ca phe",
            "cofe": "ca phe", "ts": "tra sua", "trasua": "tra sua"}


def match(query: str, products: list[dict]) -> list[dict]:
    """Trả về [] (không thấy), [1 món] (chắc chắn) hoặc nhiều món (cần hỏi lại)."""
    q = " ".join(SYNONYMS.get(w, w) for w in normalize(query).split())
    if not q:
        return []
    exact = [p for p in products if normalize(p.get("name", "")) == q]
    if exact:
        return exact
    scored = sorted(
        ((fuzz.token_set_ratio(q, normalize(p.get("name", ""))), p) for p in products),
        key=lambda x: -x[0],
    )
    good = [(s, p) for s, p in scored if s >= MIN_SCORE]
    if not good:
        return []
    best = good[0][0]
    close = [p for s, p in good if best - s <= TIE_GAP]
    # "bac xiu muoi": cả "Bạc Xỉu" lẫn "Bạc xỉu kem muối" đều 100 điểm (token_set) —
    # ưu tiên món có tên chứa ĐỦ mọi chữ khách gõ, nếu có món như vậy.
    words = set(q.split())
    covering = [p for p in close if words <= set(normalize(p.get("name", "")).split())]
    return covering or close
