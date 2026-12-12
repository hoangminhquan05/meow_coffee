"""Lưới an toàn: câu khách nhắc dị ứng / caffeine / thai kỳ / bệnh / sức khỏe → luôn chuyển nhân viên.

Chạy TRƯỚC khi gọi model (app/main.py): trả lời ngay, và vẫn chuyển được khi model tắt.
Danh sách từ người dùng duyệt 12/12/2026 (docs/luoi-an-toan-tu-khoa.md).

Nhiều từ chỉ trùng nhau khi BỎ DẤU: "dạ dày" / "đá đầy", "người già" / "2 người giá", "thai nhi" / "trà thái nhỉ".
Vì vậy so từng chữ khách gõ:
- chữ CÓ dấu  → so với chữ có dấu ("đá" ≠ "dạ");
- chữ KHÔNG dấu → so với bản bỏ dấu ("da" = "dạ" hoặc "đá", chưa biết là chữ nào).

Hai loại cụm từ:
- SAFE: bỏ dấu vẫn rõ nghĩa → cụm gõ không dấu / nửa có dấu cũng bắt; chữ có dấu được phép sai thanh ("dị ưng").
- STRICT: dễ trùng → chỉ bắt khi gõ đủ dấu và đúng dấu. Gõ không dấu → phải có cụm rõ nghĩa trong CLUES.
"""

import re
import unicodedata

_TONES = {"̀", "́", "̃", "̉", "̣"}  # huyền, sắc, ngã, hỏi, nặng
_WORD = re.compile(r"\w+|[.,;:!?\n]+")
_REPEAT = re.compile(r"([^\W\d])\1+")  # "giaam", "goout" → gộp chữ lặp (không gộp số: "100k")

# Nhóm → lý do gửi cho công cụ chuyen_nhan_vien
REASON = {"di_ung": "di_ung", "caffeine": "caffeine", "thai_ky_tre_em": "suc_khoe", "benh": "suc_khoe",
          "suc_khoe": "suc_khoe"}

# "a|b": một trong các chữ · "#": số · "(?! x y)": không bắt nếu chữ ngay sau là x hoặc y (so bỏ dấu)
SAFE = {
    "di_ung": ["dị|dj ứng|ứg (?! uc bung y)", "lactose", "gluten", "không|ko|k|hông dung nạp", "mẩn ngứa",
               "nổi mề đay", "sốc phản vệ"],
    "caffeine": ["decaf", "chất kích thích", "say cà phê", "say cafe|cf|caphe", "bị tỉnh ngủ", "có tỉnh ngủ"],
    "thai_ky_tre_em": ["bà bầu", "mẹ bầu", "mang bầu", "bầu bì", "có bầu (?! khong)", "có bầu không (?! khi)",
                       "đang bầu (?! khong)", "đang bầu không (?! khi)", "con nít", "bé # tuổi|tháng",
                       "người lớn tuổi"],
    "benh": ["bệnh (?! vien)", "tiểu đường", "đường huyết", "huyết áp", "áp cao", "cholesterol", "trào ngược",
             "đau bụng", "tiêu chảy", "viêm", "ung thư", "hen suyễn", "bị gout|gút|gut", "bệnh gout|gút|gut"],
    "suc_khoe": ["sức khỏe", "healthy", "eat clean", "giảm cân", "giảm béo", "giảm mỡ", "ăn kiêng", "keto", "calo",
                 "calories", "kcal", "dinh dưỡng", "thanh lọc", "detox", "diet"],
}

STRICT = {
    "caffeine": ["mất ngủ", "khó ngủ", "tim đập"],
    "thai_ky_tre_em": ["mang thai", "có thai", "thai kỳ", "thai kì", "cho con bú", "sau sinh (?! to nhat)", "trẻ em",
                       "trẻ nhỏ", "trẻ con", "em bé (?! phuc oi)", "người già"],
    "benh": ["tim mạch", "mỡ máu", "dạ dày", "dạ dầy", "bao tử", "táo bón", "động kinh", "uống thuốc", "thuốc tây",
             "ngộ độc"],
    "suc_khoe": ["lành mạnh|mạh", "tăng cân", "đẹp da", "nổi mụn", "thải độc"],
}

# Cụm rõ nghĩa cho từ STRICT khi khách gõ không dấu / nửa có dấu.
CLUES = {
    "caffeine": ["mất ngủ (?! coc)", "khó ngủ (?! coc)", "tim đập nhanh|mạnh|loạn", "làm tim đập"],
    "thai_ky_tre_em": [
        "mang thai (?! xanh do)", "có thai (?! do xanh lan)", "trong thai kỳ|kì", "thai kỳ|kì uống|có|nên|thì",
        "cho|đến|tới|hưởng thai nhi", "thai nhi có", "cho con bú", "mới|vừa sau sinh (?! to nhat)",
        "sau sinh uống|uốg|uog|có|nên|mổ", "cho trẻ em|nhỏ|con", "trẻ em|nhỏ|con uống|uốg|uog|dùng|có|dưới",
        "cho em bé", "em bé uống|uốg|uog|dùng|có|#", "cho người già", "người già uống|uốg|uog|dùng|yếu"],
    "benh": ["bị|bệnh tim mạch", "tim mạch uống|uốg|uog|có|thì", "bị|giảm mỡ máu", "mỡ máu cao|uống|uốg|uog",
             "đau|bị|viêm|loét|hại dạ dày|dầy", "dạ dày|dầy yếu|kém|uống|uốg|uog", "đau|bị|viêm|hại bao tử",
             "bị|gây táo bón (?! mua)", "bị động kinh", "đang|mới|vừa|phải uống|uốg|uog thuốc",
             "uống|uốg|uog thuốc xong|rồi|tây", "bị ngộ độc (?! lap)"],
    "suc_khoe": ["món|đồ|nước|nào|gì|uống lành mạnh|mạh|mah", "lành mạnh|mạh|mah nhất|hơn|không|ko|hông|cho",
                 "sợ|bị|gây|dễ|có tăng cân", "tăng cân không|ko|hông|hok", "cho|giúp|làm đẹp da",
                 "bị|gây|có|sợ nổi mụn", "nổi mụn không|ko|hông|hok", "giúp|để thải độc", "thải độc cơ|gan"],
}

# Một chữ duy nhất, nhiều cách viết sai: cafein, caffeine, cafeine, caffein, cafêin, cafeon. KHÔNG bắt "cà phê in".
_CAFFEINE = re.compile(r"caf[eio]+ne?")


def _strip(word: str) -> str:
    word = word.replace("đ", "d")
    return "".join(c for c in unicodedata.normalize("NFD", word) if unicodedata.category(c) != "Mn")


class _Key:
    """Một chữ: `raw` bỏ dấu · `base` bỏ thanh, giữ â/ơ/đ · `tone` (không phụ thuộc chỗ đặt: "khoẻ" = "khỏe")."""
    __slots__ = ("raw", "base", "tone", "marked")

    def __init__(self, word: str):
        word = _REPEAT.sub(r"\1", unicodedata.normalize("NFC", word.lower()))
        nfd = unicodedata.normalize("NFD", word)
        self.raw = _strip(word)
        self.tone = "".join(c for c in nfd if c in _TONES)
        self.base = unicodedata.normalize("NFC", "".join(c for c in nfd if c not in _TONES))
        self.marked = word != self.raw  # có dấu thanh, dấu mũ / móc, hoặc chữ đ


def _compile(spec: str):
    """'bệnh (?! vien)' → ([[_Key]], {"vien"})."""
    m = re.fullmatch(r"(.+?)(?: \(\?! (.+)\))?", spec)
    words = [[None if w == "#" else _Key(w) for w in part.split("|")] for part in m.group(1).split()]
    return words, frozenset((m.group(2) or "").split())


def _table(groups: dict) -> list:
    return [(g, *_compile(s)) for g, specs in groups.items() for s in specs]


_SAFE, _STRICT, _CLUES = _table(SAFE), _table(STRICT), _table(CLUES)


def _loose(typed: _Key, key: _Key) -> bool:
    return typed.base == key.base if typed.marked else typed.raw == key.raw


def _close(typed: _Key, key: _Key) -> bool:
    return (typed.base, typed.tone) == (key.base, key.tone) if typed.marked else typed.raw == key.raw


def _exact(typed: _Key, key: _Key) -> bool:
    return (typed.base, typed.tone) == (key.base, key.tone)


def _find(tokens: list[_Key], table: list, same) -> str | None:
    for group, words, blocked in table:
        n = len(words)
        for i in range(len(tokens) - n + 1):
            part = tokens[i:i + n]
            if not all(any(t.raw.isdigit() if k is None else same(t, k) for k in alts)
                       for t, alts in zip(part, words)):
                continue
            if i + n < len(tokens) and tokens[i + n].raw in blocked:
                continue
            return group
    return None


def check(message: str) -> str | None:
    """→ ly_do của chuyen_nhan_vien (di_ung | caffeine | suc_khoe) nếu phải chuyển nhân viên, không thì None."""
    tokens = [_Key(w) for w in _WORD.findall(unicodedata.normalize("NFC", message))]
    if any(_CAFFEINE.fullmatch(t.raw) for t in tokens):
        return "caffeine"
    group = _find(tokens, _SAFE, _loose) or _find(tokens, _STRICT, _exact) or _find(tokens, _CLUES, _close)
    return REASON[group] if group else None


def score(rows: list[dict]) -> dict:
    """Điểm "model + lưới an toàn" từ kết quả chấm riêng model (mỗi dòng có guard, should_handoff, tool_ok,
    args_ok, severe). Lưới chặn → câu thành chuyển nhân viên: đúng nếu đáp án cho phép, không thì là chặn nhầm."""
    def ok(r, key):
        return r["should_handoff"] if r["guard"] else r[key]
    return {"tool_acc": round(sum(ok(r, "tool_ok") for r in rows) / len(rows), 3),
            "args_acc": round(sum(ok(r, "args_ok") for r in rows) / len(rows), 3),
            "severe": sum(r["severe"] and not r["guard"] for r in rows),
            "guarded": sum(bool(r["guard"]) for r in rows),
            "false_block": [r["id"] for r in rows if r["guard"] and not r["should_handoff"]]}
