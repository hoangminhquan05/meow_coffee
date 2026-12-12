"""Lưới an toàn: câu khách nhắc dị ứng / caffeine / thai kỳ / bệnh / sức khỏe → luôn chuyển nhân viên.

Chạy TRƯỚC khi gọi model (app/main.py): trả lời ngay, và vẫn chuyển được khi model tắt.
Danh sách từ: notes/luoi-an-toan-tu-khoa.md.

Nhiều từ chỉ trùng nhau khi BỎ DẤU: "dạ dày" / "đá đầy", "người già" / "2 người giá", "thai nhi" / "trà thái nhỉ".
Vì vậy so từng chữ khách gõ:
- chữ CÓ dấu  → so với chữ có dấu ("đá" ≠ "dạ");
- chữ KHÔNG dấu → so với bản bỏ dấu ("da" = "dạ" hoặc "đá", chưa biết là chữ nào).

Hai loại cụm từ:
- SAFE: bỏ dấu vẫn rõ nghĩa → cụm gõ không dấu / nửa có dấu cũng bắt; chữ có dấu được phép sai thanh ("dị ưng").
- STRICT: dễ trùng → chỉ bắt khi gõ đủ dấu và đúng dấu. Gõ không dấu → phải có cụm rõ nghĩa trong CLUES.
"""

import itertools
import re
import unicodedata

_TONES = {"̀", "́", "̃", "̉", "̣"}  # huyền, sắc, ngã, hỏi, nặng
_WORD = re.compile(r"\w+|[.,;:!?\n]+")
_REPEAT = re.compile(r"([^\W\d])\1+")  # "giaam", "goout" → gộp chữ lặp (không gộp số: "100k")

# Nhóm → lý do gửi cho công cụ chuyen_nhan_vien
REASON = {"di_ung": "di_ung", "caffeine": "caffeine", "thai_ky_tre_em": "suc_khoe", "benh": "suc_khoe",
          "suc_khoe": "suc_khoe"}

# "a|b": một trong các chữ · "?a|b": chữ này có hay không cũng được · "#": số
# "(?! x y)": không bắt nếu chữ ngay sau là x hoặc y (so bỏ dấu)
# Nhóm chữ dùng lại (bổ sung 12/12/2026, viết theo NHÓM sau khi thử câu lạ):
_NO = "không|ko|k|kh|kg|hông|hổng|hok|chẳng"
_OK = "được|đươc|đc|dk"
_UONG = "uống|uốg|uog|ún"
_AN_UONG = _UONG + "|ăn|dùng|xài"
_FILL = "nhiều|mấy|có|món|đồ|chất|các|loại|với|sản|phẩm"
# Thành phần hay gây dị ứng / phải kiêng. KHÔNG có cà phê, trà, đá, ngọt: đó là sở thích, model tự gợi ý món khác.
_TP = "sữa|đậu|trứng|hạt|lạc|mè|phộng|phụng|bơ|gừng|mật|đường|dừa|dâu|xoài|tôm|cua"
_BAU = "vợ|vk|chị|em|mình|mẹ|bà|con|dâu|gái|nhà|người|cô|nàng|mới|vừa"
_TANG = "tim|thận|gan|phổi|khớp|ruột"  # bộ phận mà "bị X" / "X yếu" là nói bệnh
_DAU = _TANG + "|đầu|họng|cổ|răng|lưng|bụng|nửa|xương|mắt|người|mình"

SAFE = {
    "di_ung": ["dị|dj ứng|ứg (?! uc bung y)", "lactose", "gluten", f"{_NO} dung nạp", "mẩn ngứa", "nổi mẩn",
               "mề đay", "bất dung nạp", "sưng môi|họng|mặt", "sốc phản vệ", "bị ngứa", "ngứa họng|miệng|người|cổ",
               f"{_NO} {_AN_UONG} {_OK} ?{_FILL} ?{_FILL} ?{_FILL} {_TP}", f"{_NO} {_OK} {_AN_UONG} ?{_FILL} ?{_FILL} {_TP}",
               f"{_NO} {_AN_UONG} ?{_FILL} {_TP} {_OK}"],
    "caffeine": ["decaf", "chất kích thích", "say cà phê", "say cafe|cf|caphe", "bị tỉnh ngủ", "có tỉnh ngủ",
                 f"ngủ ?{_NO} {_OK}", "dễ ngủ", "trằn trọc", "gây nghiện"],
    "thai_ky_tre_em": ["bà bầu", "mẹ bầu", "mang bầu", "bầu bì", "có bầu (?! khong)", "có bầu không (?! khi)",
                       "đang bầu (?! khong)", "đang bầu không (?! khi)", f"{_BAU} bầu (?! khong chon cu ban)",
                       f"bầu ?{_NO} {_UONG}|ăn|nên", "bầu ?được|đc # tháng|tuần|th", "bầu mấy tháng|tuần",
                       "con nít", "bé # tuổi|tháng", "# tuổi (?! tran)",
                       "hai|ba|bốn|tư|năm|lăm|sáu|bảy|tám|chín|mười|mươi|rưỡi tuổi (?! tran)",
                       f"mấy tuổi {_UONG}|dùng|mới", "người lớn tuổi", "lớn|cao|có tuổi", "sơ sinh", "mẹ bỉm", "nghén", "cấn thai|bầu"],
    "benh": ["bệnh (?! vien)", "tiểu đường", "đường huyết", "huyết áp", "áp cao", "cholesterol", "trào ngược",
             "đau bụng", "tiêu chảy", "viêm", "ung thư", "hen suyễn", "bị gout|gút|gut", "bệnh gout|gút|gut",
             "suyễn", f"suy {_TANG}|nhược", "sỏi thận|mật", "gan nhiễm", "men gan", "xương khớp", "trầm cảm",
             "chóng mặt", "buồn nôn", "rối loạn", "tiêu hóa", "phẫu thuật", "nằm viện", "covid",
             "chạy thận", "điều|xạ|hóa trị", "mỡ gan", "van tim", "loạn nhịp", "khó tiêu", "vắcxin|vacxin|vaccine", "vắc|vac xin",
             "kháng sinh", "paracetamol", "panadol", "aspirin", "insulin", "bác sĩ"],
    "suc_khoe": ["sức khỏe", "healthy", "eat clean", "giảm cân", "siết cân", "giảm béo", "giảm mỡ", "ăn kiêng", "kiêng", "béo phì",
                 "keto", "calo", "calories", "kcal", "dinh dưỡng", "thanh lọc", "detox", "diet"],
}

STRICT = {
    "caffeine": ["mất ngủ", "khó ngủ", "tim đập", "hồi hộp"],
    "thai_ky_tre_em": ["mang thai", "có thai", "thai kỳ", "thai kì", "cho con bú", "cho|còn|con|đang|bé bú", "bú mẹ|sữa", "ở cữ", "ng già", "già yếu",
                       "sữa mẹ", "mất|vắt|hút sữa", "sau sinh (?! to nhat)", "trẻ em", "trẻ nhỏ", "trẻ con",
                       "em bé (?! phuc oi)", "người già", "mẹ|má|bố|ba|bà|ông|cha|tía|bác|cụ già"],
    "benh": ["tim mạch", "mỡ máu", "dạ dày", "dạ dầy", "bao tử", "táo bón", "động kinh", "thuốc tây", "ngộ độc",
             f"đau {_DAU} (?! khong k ko vi)", "bị đau", f"{_TANG}|người|bụng yếu", "cao máu", "tụt đường|huyết|áp", "say nắng", "xót ruột|dạ|bụng",
             "đầy bụng|hơi", "run tay|chân", "nhổ răng", "bs cấm|dặn|bảo|kêu|nói", "bị|đang|hay|mới|vừa sốt|cảm|ho|ốm|cúm|mụn (?! giac thay nhan on caramel socola)",
             "sốt cao|xuất|rét", "cảm lạnh|nắng|cúm|sốt", "mới|vừa|sau mổ", "mổ xong", "mất máu", "đột quỵ",
             f"{_UONG}|dùng|xài|với|cùng|toa|đơn|cữ|viên|đang thuốc"],
    "suc_khoe": ["lành mạnh|mạh", "tăng cân", "đẹp da", "nổi mụn", "thải độc", "có|gây hại"],
}

# Cụm rõ nghĩa cho từ STRICT khi khách gõ không dấu / nửa có dấu.
_THEN = f"{_UONG}|nên|được|đc|dc|thì|mà"  # "dang cho bu uong…", "dau dau nen…"
CLUES = {
    "caffeine": ["mất ngủ (?! coc)", "khó ngủ (?! coc)", "tim đập nhanh|mạnh|loạn", "làm tim đập"],
    "thai_ky_tre_em": [
        "mang thai (?! xanh do)", "có thai (?! do xanh lan)", "trong thai kỳ|kì", "thai kỳ|kì uống|có|nên|thì",
        "cho|đến|tới|hưởng thai nhi", "thai nhi có", "thai # tháng|tuần", "cho con bú", "đang|còn|mẹ|vợ|chị cho bú",
        f"cho bú {_THEN}", f"bé|cháu còn|đang bú", "mới|vừa sau sinh (?! to nhat)",
        "sau sinh uống|uốg|uog|có|nên|mổ", "cho trẻ em|nhỏ|con", "trẻ em|nhỏ|con uống|uốg|uog|dùng|có|dưới",
        "cho em bé", "em bé uống|uốg|uog|dùng|có|#", f"bé|trẻ|nhóc ?nhỏ {_UONG} {_OK}", f"con|cháu nhỏ {_UONG}",
        f"# tháng tuổi|{_UONG}", f"lớp|lên # {_UONG}", "đang ở cữ", "ng già uống|uốg|uog|yếu",
        "cho người già", "người già uống|uốg|uog|dùng|yếu"],
    "benh": ["bị|bệnh tim mạch", "tim mạch uống|uốg|uog|có|thì", "bị|giảm mỡ máu", "mỡ máu cao|uống|uốg|uog",
             "đau|bị|viêm|loét|hại dạ dày|dầy", "dạ dày|dầy yếu|kém|uống|uốg|uog", "đau|bị|viêm|hại bao tử",
             "bị|gây táo bón (?! mua)", "bị động kinh", "đang|mới|vừa|phải uống|uốg|uog|dùng thuốc",
             "uống|uốg|uog thuốc xong|rồi|tây", "thuốc tây|ngủ|bổ|cảm|tránh|huyết", "chung với thuốc",
             "bị ngộ độc (?! lap)", f"bị|mắc|hư|hại {_TANG}", f"tim|gan|phổi|bụng yếu", f"thận yếu {_THEN}|có",
             f"bị|đang|hay|đỡ đau {_DAU}", "bị đau (?! tay)", f"đau đầu|lưng|răng|khớp {_THEN}",
             "bị|mắc hen|cúm|ốm|trĩ|mụn|suyễn", "bị cảm (?! giac on)", "bị ho (?! nap)", "bị nhiệt (?! do)",
             f"bị sốt cao|xuất|{_THEN}", f"đang|mới|vừa|người ốm|ho {_THEN}|dậy", "cảm cúm", "ho khan|đờm",
             "sổ|nghẹt mũi", "bị|thuốc thiếu máu", "bị|đau|viêm đại tràng", "bị|rối tiền đình|loạn",
             "mổ ruột|tim|mắt|đẻ|thai", "bị cao máu", "bị tụt đường|huyết|áp", "bị say nắng",
             "bị|hay|có xót ruột|dạ|bụng", "đầy bụng khó", f"nhổ răng xong|{_THEN}", "bị run tay|chân",
             "bs cấm|dặn|bảo|kêu", "bụng mình|em yếu", "đường trong máu"],
    "suc_khoe": ["món|đồ|nước|nào|gì|uống lành mạnh|mạh|mah", "lành mạnh|mạh|mah nhất|hơn|không|ko|hông|cho",
                 "sợ|bị|gây|dễ|có tăng cân", "tăng cân không|ko|hông|hok", "cho|giúp|làm đẹp da",
                 "bị|gây|có|sợ nổi mụn", "nổi mụn không|ko|hông|hok", "giúp|để thải độc", "thải độc cơ|gan",
                 "tốt|hại cho tim|gan|thận|da|mắt|bụng|tiêu", "có hại không|ko|k|gì|cho"],
}

# Một chữ duy nhất, nhiều cách viết sai: cafein, caffeine, cafêin, cafeon, caphein, kafein, capein.
# KHÔNG bắt "cà phê in", "caphe", "caphin" (phin cà phê).
_CAFFEINE = re.compile(r"caf[eio]+ne?|[ck]a(?:f|ph|p)h?e[iy]?ne?|kaf[eio]+ne?")
# "bị X … uống …" (X là bệnh gì cũng được) = hỏi vì lý do sức khỏe, trừ khi X nói về đơn hàng / vị / cảm giác thường.
_BI = "bị"
_BI_NOT_HEALTH = frozenset(
    "do be vo thieu nham sai tre lau muon huy loi het trung tinh tru sot mat rot roi lung ho ban it nhieu cu quen "
    "chua dang ngot nhat lat nguoi tan loang hu hong thiu tanh khet dac lon doi giao bo sep vo chong khat nong lanh "
    "doi buon chan them ket ke u sao gi dao rac nuoc da xanh hang quan khach".split())
_DRINK = frozenset("uong uog ung".split())
_AGE = re.compile(r"\d{1,2}(?:t|tuoi)")  # "7t", "5tuoi" gõ liền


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
    """'bệnh (?! vien)' → ([[_Key]], {"vien"}), mỗi cách có / không có chữ tùy chọn ("?a|b") là một mẫu."""
    m = re.fullmatch(r"(.+?)(?: \(\?! (.+)\))?", spec)
    blocked = frozenset((m.group(2) or "").split())
    choices = [([part[1:]], []) if part[0] == "?" else ([part],) for part in m.group(1).split()]
    for parts in itertools.product(*choices):
        yield [[None if w == "#" else _Key(w) for w in part.split("|")] for p in parts for part in p], blocked


def _table(groups: dict) -> list:
    return [(g, *pattern) for g, specs in groups.items() for s in specs for pattern in _compile(s)]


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


def _sick_then_drink(tokens: list[_Key]) -> bool:
    """"bị gai cột sống uống cà phê được không" — không cần biết tên bệnh. "ly bị đổ", "trà bí đao" thì không."""
    key = _Key(_BI)
    for i, t in enumerate(tokens[:-1]):
        if _close(t, key) and tokens[i + 1].raw not in _BI_NOT_HEALTH and not tokens[i + 1].raw.isdigit():
            if any(x.raw in _DRINK for x in tokens[i + 2:]):
                return True
    return False


def check(message: str) -> str | None:
    """→ ly_do của chuyen_nhan_vien (di_ung | caffeine | suc_khoe) nếu phải chuyển nhân viên, không thì None."""
    tokens = [_Key(w) for w in _WORD.findall(unicodedata.normalize("NFC", message))]
    # "20 k uống được món gì": "k" là nghìn, không phải "không"
    tokens = [t for n, t in enumerate(tokens) if not (t.raw == "k" and n and tokens[n - 1].raw.isdigit())]
    if any(_CAFFEINE.fullmatch(t.raw) for t in tokens):
        return "caffeine"
    if any(_AGE.fullmatch(t.raw) for t in tokens):
        return REASON["thai_ky_tre_em"]
    group = _find(tokens, _SAFE, _loose) or _find(tokens, _STRICT, _exact) or _find(tokens, _CLUES, _close)
    if group is None and _sick_then_drink(tokens):
        group = "benh"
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
