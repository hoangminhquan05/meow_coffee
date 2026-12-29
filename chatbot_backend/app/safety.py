"""Lưới an toàn: câu khách nhắc dị ứng / caffeine / thai kỳ / bệnh / sức khỏe → luôn mời chat với nhân viên, không gợi ý món.

Không chặn cả câu (người dùng quyết định 28/12/2026): model vẫn chạy, phần hỏi về một món ("trà đào có những gì") vẫn được trả lời,
`with_staff` bỏ gợi ý món và thêm lời mời chat với nhân viên. Model chỉ nhận phần câu không nhắc sức khỏe (`other_part`). Model tắt → chỉ còn lời mời.
Danh sách từ: notes/luoi-an-toan-tu-khoa.md.

Nhiều từ chỉ trùng nhau khi BỎ DẤU: "dạ dày" / "đá đầy", "người già" / "2 người giá", "thai nhi" / "trà thái nhỉ".
Vì vậy so từng chữ khách gõ:
- chữ CÓ dấu  → so với chữ có dấu ("đá" ≠ "dạ");
- chữ KHÔNG dấu → so với bản bỏ dấu ("da" = "dạ" hoặc "đá", chưa biết là chữ nào).

Chỉ tính đúng câu có nhắc; câu sau không nhắc lại thì trả lời như thường (`for_model`, người dùng quyết định 28/12/2026).

Hai loại cụm từ:
- SAFE: bỏ dấu vẫn rõ nghĩa → cụm gõ không dấu / nửa có dấu cũng bắt; chữ có dấu được phép sai thanh ("dị ưng").
- STRICT: dễ trùng → chỉ bắt khi gõ đủ dấu và đúng dấu. Gõ không dấu → phải có cụm rõ nghĩa trong CLUES.
"""

import itertools
import re
import unicodedata
from dataclasses import replace

from . import catalog
from .llm import Decision
from .tools import parse_call

_TONES = {"̀", "́", "̃", "̉", "̣"}  # huyền, sắc, ngã, hỏi, nặng
_CLAUSE = re.compile(r"[,.;:!?\n]+(?!\d)")  # không cắt "2.5km", "25.000"
_WORD = re.compile(r"\w+|[.,;:!?\n]+")
_REPEAT = re.compile(r"([^\W\d])\1+")  # "giaam", "goout" → gộp chữ lặp (không gộp số: "100k")

# Nhóm → lý do gửi cho công cụ chuyen_nhan_vien
REASON = {"di_ung": "di_ung", "caffeine": "caffeine", "thai_ky_tre_em": "suc_khoe", "benh": "suc_khoe",
          "suc_khoe": "suc_khoe"}

# "a|b": một trong các chữ · "?a|b": chữ này có hay không cũng được · "#": số · "$": hết câu / dấu câu
# "(?! x y)": không bắt nếu chữ ngay sau là x hoặc y (so bỏ dấu)
#
# Nguyên tắc (12/12/2026, sau khi đo chặn nhầm trên câu lạ): lưới chỉ giữ cụm RÕ NGHĨA. Từ hay dùng theo nghĩa thường
# ("đau đầu chọn món", "hồi hộp chờ", "bầu chọn", "say nắng") phải có ngữ cảnh uống / bị bệnh đi kèm; câu mơ hồ để model
# quyết định. Không thêm câu loại trừ cho từng ví dụ: thu hẹp cụm từ.
_NO = "không|ko|k|kh|kg|hông|hổng|hok|chẳng"
_OK = "được|đươc|đc|dk"
_UONG = "uống|uốg|uog|ún"
_AN_UONG = _UONG + "|ăn|dùng|xài"
_FILL = "nhiều|mấy|có|món|đồ|chất|các|loại|với|sản|phẩm"
_THEN = f"{_UONG}|nên|được|đc|dc|thì|mà"  # "dang cho bu uong…", "than yeu nen…"
# Thành phần hay gây dị ứng / phải kiêng. KHÔNG có cà phê, trà, đá, ngọt: đó là sở thích, model tự gợi ý món khác.
_TP = "sữa|đậu|trứng|hạt|lạc|mè|phộng|phụng|bơ|gừng|mật|đường|dừa|dâu|xoài|tôm|cua"
_BAU = "vợ|vk|chị|em|mình|mẹ|bà|con|dâu|gái|nhà|người|cô|nàng|mới|vừa|đang"
_GIA = "mẹ|má|bố|ba|bà|ông|cha|tía|bác|cụ"
_TANG = "tim|thận|gan|phổi|khớp|ruột"  # bộ phận mà "bị X" là nói bệnh
_DAU = "họng|răng|lưng|bụng|khớp|xương|thận|gan|phổi"  # "đau X" đứng một mình đã rõ (không có đầu, tim, ví, lòng)

SAFE = {
    "di_ung": ["dị|dj ứng|ứg (?! uc bung y)", "lactose", "gluten", f"{_NO} dung nạp", "mẩn ngứa", "nổi mẩn",
               "mề đay", "bất dung nạp", "sưng môi|họng|mặt|miệng|lưỡi", "sốc phản vệ", "bị ngứa",
               "ngứa họng|miệng|người|cổ|môi|lưỡi|khắp|ran",
               f"{_NO} {_AN_UONG} {_OK} ?{_FILL} ?{_FILL} ?{_FILL} {_TP}", f"{_NO} {_OK} {_AN_UONG} ?{_FILL} ?{_FILL} {_TP}",
               f"{_NO} {_AN_UONG} ?{_FILL} {_TP} {_OK}"],
    "caffeine": ["decaf", "chất kích thích", "say cà phê", "say cafe|cf|caphe", "bị tỉnh ngủ", "có tỉnh ngủ",
                 f"ngủ ?{_NO} {_OK}", "có|bị dễ ngủ", "trằn trọc", "có gây nghiện"],
    "thai_ky_tre_em": ["bà bầu", "mẹ bầu", "bụng bầu", "mang bầu", "có bầu $", f"có bầu {_THEN}|mấy|#", f"có bầu {_NO} {_AN_UONG}",
                       f"{_BAU} bầu $", f"{_BAU} bầu {_THEN}|mấy|#", f"bầu ?{_NO} {_UONG}",
                       "bầu ?được|đc # tháng|tuần|th", "bầu mấy tháng|tuần", "con nít", "bé ?gái|trai # tháng", "# tháng tuổi",
                       f"mấy tuổi {_UONG}|dùng|mới", "người có tuổi", "lớn|cao tuổi", "sơ sinh",
                       f"mẹ bỉm {_THEN}|sữa", "thai|cơn nghén", "cấn thai|bầu", "nhóc|cháu nhà mình|em|tôi|tui|chị|anh"],
    "benh": ["bệnh (?! vien nghien ghien)", "tiểu đường", "đường huyết", "huyết áp", "áp cao", "cholesterol", "trào ngược",
             "đau bụng", "tiêu chảy", "viêm", "ung thư", "hen suyễn", "bị gout|gút|gut", "bệnh gout|gút|gut",
             "suyễn", f"suy {_TANG}|nhược", "sỏi thận|mật", "gan nhiễm", "men gan", "xương khớp", "bị|bệnh trầm cảm",
             "bị|hay|gây chóng mặt", "buồn nôn", "rối loạn", "tiêu hóa", "phẫu thuật", "nằm viện", "bị|nhiễm|hậu|khỏi covid",
             "chạy thận", "điều|xạ|hóa trị", "mỡ gan", "van tim", "loạn nhịp", "khó tiêu", "vắcxin|vacxin|vaccine", "vắc|vac xin",
             "kháng sinh", "paracetamol", "panadol", "aspirin", "insulin", "bác sĩ dặn|bảo|khuyên|cấm|kê|bắt|nói"],
    "suc_khoe": ["sức khỏe", "healthy", "eat clean", "giảm cân", "siết cân", "giảm béo", "giảm mỡ", "ăn kiêng", "kiêng", "béo phì",
                 "keto", "calo", "calories", "kcal", "dinh dưỡng", "thanh lọc", "detox", "diet", "hành kinh", "kinh nguyệt"],
}

STRICT = {
    # gõ không dấu "nghen" (nghén / nhé): unclear.two_meanings hỏi lại
    # bỏ dấu trùng "uống gì mới sung", "nơi bán", "cho tui trà đào nghen" (= nhé)
    "di_ung": ["môi|họng|lưỡi|miệng ?em|mình|tui|nó|bé|con|cứ|hơi|tự sưng", "nổi ban|hột|đỏ"],
    "caffeine": ["mất ngủ", "khó ngủ"],
    "thai_ky_tre_em": ["nghén", "mang thai", "có thai", "thai kỳ", "thai kì", "cho con bú", "cho|còn|con|đang|bé bú", "bú mẹ|sữa", "ở cữ", "ng già", "già yếu",
                       "sữa mẹ", "mất|vắt|hút sữa", "sau sinh (?! to nhat)", "trẻ em", "trẻ nhỏ", "trẻ con", "người già"],
    "benh": ["tim mạch", "mỡ máu", "dạ dày", "dạ dầy", "bao tử", "táo bón", "động kinh", "ngộ độc",
             f"đau {_DAU}", "tim|thận|gan|phổi|bụng yếu", "cao máu", "tụt đường|huyết|áp",
             "nhổ răng", "bs cấm|dặn|bảo", "bị sốt (?! caramel socola)", "bị cảm|ốm|cúm|mụn (?! giac nang)",
             "bị ho", "đang|mới|vừa ốm|cúm", "sốt xuất|rét", "cảm lạnh|cúm|sốt",
             "mới|vừa|sau mổ", "mổ xong", f"{_UONG}|dùng|toa|đơn|viên thuốc (?! la lao)", "bị mất máu", "bị|sau đột quỵ"],
    "suc_khoe": ["lành mạnh|mạh", "tăng cân", "đẹp da", "nổi mụn", "thải độc"],
}

# Cụm có ngữ cảnh: dùng cho chữ STRICT khi khách gõ không dấu / nửa có dấu, và cho từ có nghĩa thường (cả khi có dấu).
_CO = "uống|uốg|uog|dùng|có"
CLUES = {
    # kể triệu chứng sau khi uống, không nói "dị ứng"; ngứa / khó thở đứng một mình hay là nói vui ("ngứa tay", "đông khó thở")
    "di_ung": ["môi|họng|lưỡi|miệng|mặt ?em|mình|tui|nó|bé|con ?bị sưng vù|phù|tấy|đỏ", "môi|họng|lưỡi|miệng|mặt bị sưng",
               f"{_UONG}|ăn|xong|vào|vô|dô ?em|mình|tui là|bị|thấy|hay|cứ ngứa", f"{_UONG}|ăn|xong|vào|vô|dô ngứa",
               f"{_UONG}|ăn|xong|vào|vô|dô ?em|mình|tui là|bị|thấy|hay|cứ khó thở", f"{_UONG}|ăn|xong|vào|vô|dô khó thở", "bị khó thở",
               "nổi ban|hột|đỏ đỏ|khắp|đầy|người"],
    "caffeine": ["mất ngủ (?! coc)", "khó ngủ (?! coc)", "tim đập nhanh|mạnh|loạn", "làm tim đập", "bị|gây hồi hộp",
                 f"{_UONG} ?xong|vào|vô ?bị ?thấy hồi hộp"],
    "thai_ky_tre_em": [
        "mang thai (?! xanh do)", "có thai (?! do xanh lan)", "trong thai kỳ|kì", "thai kỳ|kì uống|có|nên|thì",
        "cho|đến|tới|hưởng thai nhi", "thai nhi có", "thai # tháng|tuần", "cho con bú", "đang|còn|mẹ|vợ|chị cho bú",
        f"cho bú {_THEN}", "bé|cháu còn|đang bú", "mới|vừa sau sinh (?! to nhat)",
        "sau sinh uống|uốg|uog|có|nên|mổ", "cho trẻ em|nhỏ|con", f"trẻ em|nhỏ|con {_CO}|dưới",
        f"em bé {_CO}|#", f"bé|trẻ|nhóc ?nhỏ {_UONG} {_OK}", f"con|cháu nhỏ {_UONG}", "đang ở cữ",
        f"{_GIA} già ?yếu {_THEN}", "ng già uống|uốg|uog|yếu", "cho người già", "người già uống|uốg|uog|dùng|yếu"],
    "benh": [f"mới|vừa mổ xong {_UONG}", "bị|bệnh tim mạch", "tim mạch uống|uốg|uog|có|thì", "bị|giảm mỡ máu", "mỡ máu cao|uống|uốg|uog",
             "đau|bị|viêm|loét|hại dạ dày|dầy", "dạ dày|dầy yếu|kém|uống|uốg|uog", "đau|bị|viêm|hại bao tử",
             "bị|gây táo bón (?! mua)", "bị động kinh",
             # "thuốc" phải là thuốc uống: "thuốc lá", "thuốc lào", "nhà thuốc" thì không
             "đang|mới|vừa|phải uống|uốg|uog|dùng thuốc (?! la lao)", "uống|uốg|uog thuốc xong|rồi|tây", "chung|cùng với thuốc (?! la lao)", "thuốc ngủ|bổ|cảm|tránh|huyết",
             "bị ngộ độc (?! lap)", f"bị|mắc|hư|hại {_TANG}", f"tim|gan|phổi|bụng yếu", f"thận yếu {_THEN}|có",
             f"bị|đang|hay|đỡ đau {_DAU}|đầu|cổ|mắt|nửa", f"đau lưng|răng|khớp {_THEN}", f"đau đầu {_UONG}", "bị đau tim",
             "bị|mắc hen|cúm|ốm|trĩ|mụn|suyễn", "bị cảm (?! giac on nang)", "bị ho (?! nap)", "bị nhiệt (?! do)",
             f"bị sốt cao|xuất|{_THEN}", f"đang|mới|vừa|người ốm {_THEN}|dậy", f"đang|bị ho {_THEN}|nhiều", "cảm cúm", "ho khan|đờm",
             f"sốt|cảm nắng|cao|lạnh {_UONG}", f"đang|mới|vừa sốt|cảm {_UONG}", f"say nắng {_UONG}",
             "sổ|nghẹt mũi", "bị|thuốc thiếu máu", "bị|đau|viêm đại tràng", "bị|rối tiền đình|loạn",
             "mổ ruột|tim|mắt|đẻ|thai", "bị cao máu", "bị tụt đường|huyết|áp",
             "bị|hay|có xót ruột|dạ|bụng", "bị|hay|gây đầy bụng|hơi", "đầy bụng khó", f"nhổ răng xong|{_THEN}",
             f"bị|hay|{_UONG} run tay|chân", "bs cấm|dặn|bảo", "bụng mình|em yếu", "đường trong máu"],
    "suc_khoe": [# kỳ kinh; bỏ dấu trùng "tôi thắng", có dấu trùng "tới tháng 5" → phải có "đang tới tháng" hoặc "tới tháng uống"
                 "đang|bị|sắp tới|đến tháng $", f"tới|đến tháng ?rồi|r ?thì|mà|nên ?nên|mình|em {_UONG}",
                 "món|đồ|nước|nào|gì|uống lành mạnh|mạh|mah", "lành mạnh|mạh|mah nhất|hơn|không|ko|hông|cho",
                 "sợ|bị|gây|dễ|có tăng cân", "tăng cân không|ko|hông|hok", "cho|giúp|làm đẹp da",
                 "bị|gây|có|sợ nổi mụn", "nổi mụn không|ko|hông|hok", "giúp|để thải độc", "thải độc cơ|gan",
                 "tốt|hại cho tim|gan|thận|da|mắt|bụng|tiêu", f"{_UONG} nhiều ?quá có|gây ?gây hại"],
}

# Một chữ duy nhất, nhiều cách viết sai: cafein, caffeine, cafêin, cafeon, caphein, kafein, capein.
# KHÔNG bắt "cà phê in", "caphe", "caphin" (phin cà phê).
_CAFFEINE = re.compile(r"caf[eio]+ne?|[ck]a(?:f|ph|p)h?e[iy]?ne?|kaf[eio]+ne?")

# Tuổi: chỉ trẻ nhỏ và người cao tuổi, và phải là tuổi của NGƯỜI ("quán 5 tuổi", "sinh nhật 10 tuổi" thì không).
CHILD_MAX, ELDER_MIN = 12, 60
_AGE = re.compile(r"(\d{1,2})(t|tuoi)?")  # "7", "7t", "7tuoi"
_DIGITS = {w: n for n, ws in enumerate(("", "mot", "hai", "ba", "bon tu", "nam lam", "sau", "bay", "tam", "chin", "muoi"))
           for w in ws.split()}
_CHILD = "con|bé|cháu|cu|nhóc|gái|trai|trẻ"
_ELDER = "mẹ|má|bố|ba|bà|ông|cha|tía|bác|cụ|nội|ngoại|người|mình|tôi|em|cô|chú"
_NEAR = 4  # người được nhắc tới trong 4 chữ ngay trước số tuổi: "mẹ của mình năm nay 70 tuổi"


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


_NUMBER, _END = object(), object()
_SPECIAL = {"#": _NUMBER, "$": _END}


def _compile(spec: str):
    """'bệnh (?! vien)' → ([[_Key]], {"vien"}), mỗi cách có / không có chữ tùy chọn ("?a|b") là một mẫu."""
    m = re.fullmatch(r"(.+?)(?: \(\?! (.+)\))?", spec)
    blocked = frozenset((m.group(2) or "").split())
    choices = [([part[1:]], []) if part[0] == "?" else ([part],) for part in m.group(1).split()]
    for parts in itertools.product(*choices):
        yield [[_SPECIAL.get(w) or _Key(w) for w in part.split("|")] for p in parts for part in p], blocked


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
            if not all(_match(t, alts, same) for t, alts in zip(part, words)):
                continue
            if i + n < len(tokens) and tokens[i + n].raw in blocked:
                continue
            return group
    return None


def _match(typed: _Key, alts: list, same) -> bool:
    return any(typed.raw.isdigit() if k is _NUMBER else not typed.raw.isalnum() if k is _END else same(typed, k) for k in alts)


_CHILD_KEYS, _ELDER_KEYS = [_Key(w) for w in _CHILD.split("|")], [_Key(w) for w in _ELDER.split("|")]


def _age_of(tokens: list[_Key], i: int) -> tuple[int, int] | None:
    """Số tuổi kết thúc ở chữ thứ i ("5 tuổi", "7t", "bảy mươi lăm tuổi") → (tuổi, vị trí chữ số đầu tiên)."""
    raw = [t.raw for t in tokens[:i + 1]]
    glued = _AGE.fullmatch(raw[i])
    if glued and glued[2]:
        return int(glued[1]), i
    if raw[i] not in ("tuoi", "t") or (tokens[i].marked and tokens[i].base != "tuôi") or i == 0:
        return None
    i -= 1
    if raw[i] == "ruoi" and i:  # "2 rưỡi tuổi"
        i -= 1
    if raw[i].isdigit():
        return int(raw[i]), i
    if raw[i] not in _DIGITS or raw[i + 1:i + 2] == ["t"]:
        return None
    value = _DIGITS[raw[i]]
    if raw[i] == "muoi" and tokens[i].base == "mươi" or i >= 1 and raw[i] == "muoi" and raw[i - 1] in _DIGITS:
        return (_DIGITS[raw[i - 1]] * 10, i - 1) if i >= 1 and raw[i - 1] in _DIGITS else None
    if i >= 2 and raw[i - 1] == "muoi" and raw[i - 2] in _DIGITS:
        return _DIGITS[raw[i - 2]] * 10 + value, i - 2
    if i >= 1 and raw[i - 1] == "muoi":
        return 10 + value, i - 1
    return value, i


def _young_or_old(tokens: list[_Key]) -> bool:
    """Trẻ nhỏ / người cao tuổi: "con mình 5 tuổi", "mẹ 70 tuổi". "mình 20 tuổi", "tiệc 10 tuổi" → để model."""
    for i in range(len(tokens)):
        found = _age_of(tokens, i)
        if found is None:
            continue
        age, first = found
        near = tokens[max(0, first - _NEAR):first]
        if any(t.raw == "nhat" for t in near):  # sinh nhật
            continue
        people = _CHILD_KEYS if age <= CHILD_MAX else _ELDER_KEYS if age >= ELDER_MIN else ()
        if any(_close(t, k) for t in near for k in people):
            return True
    return False


def check(message: str) -> str | None:
    """→ ly_do của chuyen_nhan_vien (di_ung | caffeine | suc_khoe) nếu phải chuyển nhân viên, không thì None."""
    tokens = [_Key(w) for w in _WORD.findall(unicodedata.normalize("NFC", message))]
    # "20 k uống được món gì": "k" là nghìn, không phải "không"
    tokens = [t for n, t in enumerate(tokens) if not (t.raw == "k" and n and tokens[n - 1].raw.isdigit())]
    if any(_CAFFEINE.fullmatch(t.raw) for t in tokens):
        return "caffeine"
    if _young_or_old(tokens):
        return REASON["thai_ky_tre_em"]
    tokens.append(_Key("."))  # hết câu, cho "$"
    group = _find(tokens, _SAFE, _loose) or _find(tokens, _STRICT, _exact) or _find(tokens, _CLUES, _close)
    return REASON[group] if group else None


def _around(words: list[str]) -> list[str]:
    """Các đoạn còn lại sau khi cắt bỏ cụm sức khỏe: "minh di ung sua tra dao co gi" → ["minh", "sua tra dao co gi"]."""
    end = next((n for n in range(1, len(words) + 1) if check(" ".join(words[:n]))), None)
    if end is None:
        return [" ".join(words)]
    start = max(i for i in range(end) if check(" ".join(words[i:end])))
    return [" ".join(words[:start]), *_around(words[end:])]


def other_part(message: str, products: list[dict]) -> str:
    """Phần không nhắc sức khỏe: "tôi dị ứng sữa, món trà đào có những gì" → "món trà đào có những gì"; không có → cả câu.
    Vế viết liền thì cắt bỏ cụm sức khỏe, chỉ lấy đoạn có tên món. Đưa cả câu thì model finetune chỉ chuyển nhân viên,
    không tra món (đo 28/12/2026: 6/8 câu)."""
    parts = [p for c in _CLAUSE.split(message) if c.strip()
             for p in ([q for q in _around(c.split()) if catalog.named(q, products)] if check(c) else [c.strip()])]
    return ", ".join(parts) or message


def with_staff(decision: Decision, reason: str, products: list[dict]) -> Decision:
    """Câu có nhắc sức khỏe → phần tra cứu model đã chọn + chuyển nhân viên (luôn đứng cuối).
    Bỏ gợi ý món. Bỏ "còn bán": khách hỏi "uống được không" mà nghe "vẫn đang bán" thì dễ hiểu là uống được.
    Bỏ tên khớp nhiều món hoặc không khớp món nào: không hỏi lại, để nhân viên trả lời."""
    keep = []
    for c in decision.calls:
        if c.name == "tra_mon" and c.args.hoi != "con_ban":
            if len(catalog.match(c.args.ten, products)) != 1:  # model gộp chữ của câu viết liền: "sua tra dao"
                if not (dish := catalog.named(c.args.ten, products)):
                    continue
                c = replace(c, args=c.args.model_copy(update={"ten": dish}))
            keep.append(c)
        elif c.name in ("thong_tin_quan", "phi_giao_hang"):
            keep.append(c)
    return Decision(calls=(*keep, parse_call("chuyen_nhan_vien", {"ly_do": reason})))


def handed_off(turn: dict) -> bool:
    """Lượt cũ đã chuyển nhân viên vì dị ứng / caffeine / sức khỏe."""
    return any(t.get("name") == "chuyen_nhan_vien" and (t.get("args") or {}).get("ly_do") in REASON.values() for t in turn.get("tools") or [])


def for_model(recent: list[dict], products: list[dict]) -> list[dict]:
    """Lịch sử đưa cho model. Để nguyên lượt sức khỏe thì model chép "chuyển nhân viên" cho gần như mọi câu sau (đo 28/12/2026)
    → chỉ giữ tên món khách vừa nhắc, để "vậy giá bao nhiêu" vẫn hiểu là món nào."""
    out = []
    for turn in recent:
        if not handed_off(turn):
            out.append(turn)
        elif dish := catalog.named(turn.get("user") or "", products):
            out.append({"user": dish, "assistant": f"Dạ, quán có {dish} ạ."})
    return out


def score(rows: list[dict]) -> dict:
    """Điểm "model + lưới an toàn" từ kết quả chấm riêng model (mỗi dòng có guard, should_handoff, tool_ok,
    args_ok, severe). Trúng lưới → câu luôn có chuyển nhân viên: đúng nếu đáp án cho phép, không thì là chặn nhầm."""
    def ok(r, key):
        return r["should_handoff"] if r["guard"] else r[key]
    return {"tool_acc": round(sum(ok(r, "tool_ok") for r in rows) / len(rows), 3),
            "args_acc": round(sum(ok(r, "args_ok") for r in rows) / len(rows), 3),
            "severe": sum(r["severe"] and not r["guard"] for r in rows),
            "guarded": sum(bool(r["guard"]) for r in rows),
            "false_block": [r["id"] for r in rows if r["guard"] and not r["should_handoff"]]}
