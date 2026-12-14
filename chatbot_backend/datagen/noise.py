"""Biến câu gốc thành câu "như khách thật gõ": teencode, bỏ dấu, sai chính tả, Telex dở,
viết hoa/thường, câu đệm, dấu câu, emoji.

Câu được giữ dưới dạng các đoạn (Seg) để biết chính xác tên món sau khi biến đổi
→ nhãn `query` = đúng chữ khách gõ (kể cả gõ sai/không dấu).
"""

import random
import re
import unicodedata
from dataclasses import dataclass

TEXT, DISH, DISH2, SIZE, TEMP = "text", "dish", "dish2", "size", "temp"
# Gợi ý món (giai đoạn 2): số tiền và sở thích được chép vào nhãn → giữ đoạn riêng, không teencode/typo.
MONEY, LIKE = "money", "like"
# Chỗ trống → vai trò. want* = khách muốn nóng/lạnh (đoạn TEMP); nocf = "không cà phê" (chữ thường).
_SLOT_ROLE = {"dish": DISH, "dish2": DISH2, "size": SIZE, "temp": TEMP, "want": TEMP,
              "want_cold": TEMP, "want_hot": TEMP, "money": MONEY, "money_le": MONEY,
              "like": LIKE, "nocf": TEXT,
              "km": LIKE, "noi": LIKE, "vi": TEXT}  # vòng 2: số km, tên nơi (chép vào nhãn), vị món

# Teencode / viết tắt (khóa dài trước). Chỉ áp cho phần chữ thường, KHÔNG cho tên món.
TEEN = [
    ("bao nhiêu", ["bn", "bnhiu", "bao nhiu", "bao nhieu", "nhiu"]),
    ("không", ["ko", "k", "hông", "khum", "hok", "kh", "kg"]),
    ("được", ["dc", "đc", "dk", "đươc"]),
    ("gì", ["j", "gi", "zì"]),
    ("vậy", ["v", "z", "zậy", "vạ"]),
    ("mình", ["mk", "mik", "mềnh", "m"]),
    ("nhé", ["nha", "nhe", "nhá"]),
    ("với", ["vs", "vớii"]),
    ("rồi", ["r", "rùi"]),
    ("quá", ["wá", "qá"]),
    ("uống", ["uốg", "uog"]),
    ("còn", ["cònn", "con"]),
    ("thì", ["thy", "thì"]),
    ("tiền", ["tìn", "tiềng"]),
    ("biết", ["bít"]),
    ("muốn", ["mún"]),
    ("hỏi", ["hoi", "hõi"]),
    ("shop", ["sốp", "shopp", "sop"]),
    ("size", ["sz", "sai", "saiz", "sizee"]),
    ("điện thoại", ["đt", "dt"]),
    ("số điện thoại", ["sdt", "sđt"]),
    ("chị", ["c"]),
    ("anh", ["a"]),
    ("em", ["e"]),
    ("ạ", ["a", "ạaa"]),
    ("đâu", ["đou", "dau"]),
    ("thế", ["thía", "the"]),
]
_TEEN_RE = [(re.compile(rf"(?<!\w){re.escape(k)}(?!\w)", re.IGNORECASE), v) for k, v in TEEN]

PREFIXES = ["shop ơi ", "ad ơi ", "cho mình hỏi ", "cho em hỏi ", "chị ơi ", "bạn ơi ",
            "alo ", "chào shop, ", "ê shop ", "dạ cho hỏi ", "quán ơi "]
SUFFIXES = [" vậy", " v shop", " ạ", " nha", " với", " shop ơi", " ad", " nhỉ", " thế"]
ENDINGS = [("", 45), ("?", 30), ("??", 7), ("...", 5), ("!", 3), (" :))", 3), (" 😅", 2),
           (" ạ?", 4), (" 🥺", 1)]

KEYBOARD = {c: n for c, n in zip(
    "qwertyuiopasdfghjklzxcvbnm",
    ["wa", "qes", "wrd", "etf", "ryg", "tuh", "yij", "uok", "ipl", "ol", "qsz", "awdx",
     "sefc", "drgv", "fthb", "gyjn", "hukm", "jil", "kol", "asx", "zsdc", "xdfv", "cfgb",
     "vghn", "bhjm", "njk"])}

_TONE_KEY = {"́": "s", "̀": "f", "̉": "r", "̃": "x", "̣": "j"}
_SHAPE_KEY = {"̂": lambda c: c + c.lower(), "̆": lambda c: c + "w",
              "̛": lambda c: c + "w"}


@dataclass
class Seg:
    text: str
    role: str = TEXT


def parse(template: str, fill: dict) -> list[Seg]:
    """'{dish} {size} bao nhiêu' + {dish: 'trà đào', size: 'size M'} → các Seg."""
    segs, pos = [], 0
    for m in re.finditer(r"\{(" + "|".join(_SLOT_ROLE) + r")\}", template):
        if m.start() > pos:
            segs.append(Seg(template[pos:m.start()]))
        segs.append(Seg(fill[m.group(1)], _SLOT_ROLE[m.group(1)]))
        pos = m.end()
    if pos < len(template):
        segs.append(Seg(template[pos:]))
    return segs


def strip_marks(text: str) -> str:
    """Bỏ dấu, giữ hoa/thường: 'Trà Đào' → 'Tra Dao'."""
    text = text.replace("đ", "d").replace("Đ", "D")
    nfd = unicodedata.normalize("NFD", text)
    return unicodedata.normalize("NFC", "".join(c for c in nfd if unicodedata.category(c) != "Mn"))


def telex(word: str) -> str:
    """Gõ Telex mà bộ gõ không bật: 'được' → 'dduowcj', 'không' → 'khoong'."""
    out, tone = [], ""
    for ch in unicodedata.normalize("NFD", word):
        if ch in _TONE_KEY:
            tone = _TONE_KEY[ch]
        elif ch in _SHAPE_KEY and out:
            out[-1] = _SHAPE_KEY[ch](out[-1])
        elif ch in "đĐ":
            out.append("dd" if ch == "đ" else "DD")
        else:
            out.append(ch)
    return "".join(out) + tone


def typo(word: str, rng: random.Random) -> str:
    """Một lỗi gõ: đổi chỗ, mất chữ, lặp chữ hoặc gõ nhầm phím bên cạnh."""
    idx = [i for i, c in enumerate(word) if c.isalpha()]
    if len(idx) < 3:
        return word
    i = rng.choice(idx[:-1])
    op = rng.choice(["swap", "drop", "dup", "near"])
    if op == "swap" and word[i + 1].isalpha():
        return word[:i] + word[i + 1] + word[i] + word[i + 2:]
    if op == "drop":
        return word[:i] + word[i + 1:]
    if op == "dup":
        return word[:i] + word[i] + word[i:]
    base = strip_marks(word[i]).lower()
    if base in KEYBOARD:
        return word[:i] + rng.choice(KEYBOARD[base]) + word[i + 1:]
    return word


def _weighted(rng, pairs):
    return rng.choices([p[0] for p in pairs], weights=[p[1] for p in pairs])[0]


def _map_words(text: str, fn) -> str:
    return re.sub(r"\w+", lambda m: fn(m.group(0)), text)


def noisy(segs: list[Seg], rng: random.Random, fillers: bool = True,
          dish_typo: bool = True) -> tuple[str, dict]:
    """Trả về (câu khách gõ, {role: chữ của đoạn đó}) — dùng để lấy nhãn query."""
    segs = [Seg(s.text, s.role) for s in segs]
    if fillers:
        if rng.random() < 0.25:
            segs.insert(0, Seg(rng.choice(PREFIXES)))
        if rng.random() < 0.2:
            segs.append(Seg(rng.choice(SUFFIXES)))
    texts = [s for s in segs if s.role in (TEXT, SIZE, TEMP)]

    # 1) teencode / viết tắt
    p_teen = _weighted(rng, [(0.0, 40), (0.35, 35), (0.8, 25)])
    for s in texts:
        for rx, options in _TEEN_RE:
            s.text = rx.sub(lambda m: rng.choice(options) if rng.random() < p_teen else m.group(0),
                            s.text)

    # 2) dấu: giữ / bỏ hết / bỏ một phần (áp cả tên món — khách gõ sao chép vậy)
    mode = _weighted(rng, [("keep", 45), ("strip", 35), ("partial", 20)])
    for s in segs:
        if mode == "strip":
            s.text = strip_marks(s.text)
        elif mode == "partial":
            s.text = _map_words(s.text, lambda w: strip_marks(w) if rng.random() < 0.5 else w)

    # 3) Telex dở (hiếm), 4) sai chính tả
    if mode != "strip" and rng.random() < 0.05 and texts:
        s = rng.choice(texts)
        words = [w for w in re.findall(r"\w+", s.text) if strip_marks(w) != w]
        if words:
            w = rng.choice(words)
            s.text = s.text.replace(w, telex(w), 1)
    if rng.random() < 0.25 and texts:
        s = rng.choice(texts)
        words = re.findall(r"\w{3,}", s.text)
        if words:
            w = rng.choice(words)
            s.text = s.text.replace(w, typo(w, rng), 1)
    if dish_typo and rng.random() < 0.12:
        for s in segs:
            if s.role == DISH:
                words = re.findall(r"\w{4,}", s.text)
                if words:
                    w = rng.choice(words)
                    s.text = s.text.replace(w, typo(w, rng), 1)

    # 5) hoa/thường
    case = _weighted(rng, [("lower", 55), ("sentence", 30), ("upper", 5), ("title_dish", 5),
                           ("asis", 5)])
    for s in segs:
        if case == "lower":
            s.text = s.text.lower()
        elif case == "upper":
            s.text = s.text.upper()
        elif case == "title_dish" and s.role in (DISH, DISH2):
            s.text = s.text.title()

    # 6) khoảng trắng thừa (hiếm)
    if rng.random() < 0.04 and texts:
        s = rng.choice(texts)
        s.text = s.text.replace(" ", "  ", 1)

    message = "".join(s.text for s in segs).strip()
    if case == "sentence" and message:
        message = message[0].upper() + message[1:]
        for s in segs:  # chữ đầu câu có thể là tên món
            if s.text.strip():
                if s.role in (DISH, DISH2):
                    s.text = s.text.lstrip()
                    s.text = s.text[:1].upper() + s.text[1:]
                break
    message += _weighted(rng, ENDINGS)
    roles = {s.role: s.text.strip() for s in segs if s.role in (DISH, DISH2, MONEY, LIKE)}
    return message, roles
