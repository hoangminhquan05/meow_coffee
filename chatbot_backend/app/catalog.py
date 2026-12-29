"""Khớp tên món khách gõ (có/không dấu, thiếu chữ) với menu thật."""

import re
import unicodedata

from rapidfuzz import fuzz
from rapidfuzz.distance import OSA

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
            "cofe": "ca phe", "ts": "tra sua", "trasua": "tra sua",
            "capu": "cappuccino", "black": "den"}  # "black coffee"


FRUIT_TEA = "tra trai cay"  # danh mục "Trà trái cây" trên Firestore
_CALLED = {"trai cay": FRUIT_TEA, "hoa qua": FRUIT_TEA, "tra hoa qua": FRUIT_TEA}


def expand(text: str) -> str:
    """Chữ đã bỏ dấu, viết đủ các từ khách viết tắt: "cf beo" → "ca phe beo"; "tra hoa qua" → "tra trai cay"."""
    text = " ".join(SYNONYMS.get(w, w) for w in text.split())
    return _CALLED.get(text, text)


def in_tea(p: dict, words: str) -> bool | None:
    """Khách nói "trà" / "trà trái cây": theo danh mục admin đặt, món mới vào danh mục là được nhận. None = chữ khác.
    "trà" gồm mọi danh mục trà ("Trà", "Trà trái cây"), trừ trà sữa."""
    category = normalize(str(p.get("category") or ""))
    if words == "tra":
        return f"{category} ".startswith("tra ") and not category.startswith("tra sua")
    return category == FRUIT_TEA if words == FRUIT_TEA else None


def same_word(typed: str, word: str) -> bool:
    """Đúng chữ, hoặc sai một chữ cái không phải chữ đầu ("macha", "luio"). "uong" không phải "hong", "dau" không phải "dao"."""
    return typed == word or typed[:1] == word[:1] and len(typed) >= 3 and len(word) >= 4 and OSA.distance(typed, word) <= 1


def nearest(query: str, products: list[dict], limit: int = 3) -> list[dict]:
    """Không có đúng món khách gọi → món đang bán có tên gần nhất: cùng chữ đầu ("trà sữa …"), rồi nhiều chữ chung, chữ ít món có tính nặng hơn.
    [] = không món nào cùng chữ đầu hoặc trùng ít nhất nửa số chữ ("nước chanh mát" không gần "Trà gừng mật ong"). Khách gõ có dấu thì phải đúng dấu ("đồ" không phải "đỏ")."""
    typed = [w for raw in unicodedata.normalize("NFC", query).lower().split() for w in SYNONYMS.get(normalize(raw), raw).split()]
    typed_joined = [a + b for a, b in zip(typed, typed[1:])]  # "o long" = "olong"
    names = [(p, unicodedata.normalize("NFC", str(p.get("name") or "")).lower().split()) for p in products if p.get("is_available") is not False]

    def same(t: str, n: str) -> bool:
        return t == n or t == normalize(t) and same_word(t, normalize(n))

    scored = []
    for p, words in names:
        first = next((i for i, (t, n) in enumerate(zip(typed, words)) if not same(t, n)), min(len(typed), len(words)))
        shared = [n for n in words if any(same(t, n) for t in typed + typed_joined)]
        if first or 2 * sum(any(same(t, n) for n in words) for t in typed) >= len(typed) > 0:
            rare = sum(1 / sum(n in other for _p, other in names) for n in shared)
            scored.append(((first, round(rare, 6)), fuzz.partial_ratio(normalize(query), normalize(" ".join(words))), p))
    best = max((s for s, _r, _p in scored), default=None)
    top = sorted((x for x in scored if x[0] == best), key=lambda x: -x[1])
    return [p for _s, r, p in top if top[0][1] - r <= TIE_GAP][:limit]


def named(message: str, products: list[dict]) -> str | None:
    """Tên món khách nhắc trong câu dài: cụm dài nhất (từ 2 chữ) chỉ có trong tên MỘT món. "trà đào có caffeine không" → "Trà Đào Cam Sả"."""
    words = expand(" ".join(re.findall(r"\w+", normalize(message)))).split()
    for n in range(len(words), 1, -1):
        for i in range(len(words) - n + 1):
            typed = " ".join(words[i:i + n])
            found = [p for p in products if f" {typed} " in f" {normalize(p.get('name', ''))} "]
            exact = [p for p in found if normalize(p["name"]) == typed]
            if len(exact or found) == 1:
                return (exact or found)[0]["name"]
    return None


def exact(name: str, products: list[dict]) -> dict | None:
    """Món duy nhất có đúng tên này (bỏ dấu, bung chữ viết tắt). Hai món trùng tên → None, không chọn theo thứ tự menu.
    Dùng cho LLM_MODE=api: model đã có menu trong lời dặn nên tên lệch menu là món quán không có; `match` lại đổi "hồng trà" thành "Trà ổi hồng"."""
    q = expand(normalize(name))
    found = [p for p in products if normalize(p.get("name", "")) == q]
    return found[0] if len(found) == 1 else None


def match(query: str, products: list[dict]) -> list[dict]:
    """Trả về [] (không thấy), [1 món] (chắc chắn) hoặc nhiều món (cần hỏi lại)."""
    q = expand(normalize(query))
    if not q:
        return []
    exact = [p for p in products if normalize(p.get("name", "")) == q]
    if exact:
        return exact
    if tea := [p for p in products if in_tea(p, q)]:  # "trà trái cây" là cả danh mục, không phải riêng "Trà trái cây nhiệt đới"
        return tea
    scored = sorted(
        ((fuzz.token_set_ratio(q, normalize(p.get("name", ""))), p) for p in products),
        key=lambda x: -x[0],
    )
    good = [(s, p) for s, p in scored if s >= MIN_SCORE]
    if not good:  # gõ sai một chữ cái ("tra dua luio"): mọi chữ khách gõ đều phải có trong tên món
        return [p for p in products if all(any(same_word(w, n) for n in normalize(p.get("name", "")).split()) for w in q.split())]
    best = good[0][0]
    close = [p for s, p in good if best - s <= TIE_GAP]
    # "bac xiu muoi": cả "Bạc Xỉu" lẫn "Bạc xỉu kem muối" đều 100 điểm (token_set) —
    # ưu tiên món có tên chứa ĐỦ mọi chữ khách gõ, nếu có món như vậy.
    words = set(q.split())
    covering = [p for p in close if words <= set(normalize(p.get("name", "")).split())]
    return covering or close
