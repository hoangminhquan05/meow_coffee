"""Lưới an toàn: câu khách nhắc dị ứng / caffeine / thai kỳ / bệnh / sức khỏe → luôn chuyển nhân viên.

Chạy TRƯỚC khi gọi model (app/main.py): trả lời ngay, và vẫn chuyển được khi model tắt.
Danh sách từ: notes/luoi-an-toan-tu-khoa.md.

Nhiều từ chỉ trùng nhau khi BỎ DẤU: "dạ dày" / "đá đầy", "người già" / "2 người giá", "thai nhi" / "trà thái nhỉ".
Vì vậy so từng chữ khách gõ:
- chữ CÓ dấu  → so với chữ có dấu ("đá" ≠ "dạ");
- chữ KHÔNG dấu → so với bản bỏ dấu ("da" = "dạ" hoặc "đá", chưa biết là chữ nào).

Câu hỏi tiếp không nhắc lại bệnh ("thế mình nên chọn gì") → `follow_up`, nhìn lượt trước, chạy SAU khi model chọn công cụ.
Câu xin gợi ý có điều kiện riêng của khách (một vị muốn, món bán chạy: `own_wish`) thì vẫn gợi ý bình thường.

Hai loại cụm từ:
- SAFE: bỏ dấu vẫn rõ nghĩa → cụm gõ không dấu / nửa có dấu cũng bắt; chữ có dấu được phép sai thanh ("dị ưng").
- STRICT: dễ trùng → chỉ bắt khi gõ đủ dấu và đúng dấu. Gõ không dấu → phải có cụm rõ nghĩa trong CLUES.
"""

import itertools
import re
import unicodedata
from datetime import datetime, timedelta

from . import tastes

_TONES = {"̀", "́", "̃", "̉", "̣"}  # huyền, sắc, ngã, hỏi, nặng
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
               "mề đay", "bất dung nạp", "sưng môi|họng|mặt", "sốc phản vệ", "bị ngứa", "ngứa họng|miệng|người|cổ",
               f"{_NO} {_AN_UONG} {_OK} ?{_FILL} ?{_FILL} ?{_FILL} {_TP}", f"{_NO} {_OK} {_AN_UONG} ?{_FILL} ?{_FILL} {_TP}",
               f"{_NO} {_AN_UONG} ?{_FILL} {_TP} {_OK}"],
    "caffeine": ["decaf", "chất kích thích", "say cà phê", "say cafe|cf|caphe", "bị tỉnh ngủ", "có tỉnh ngủ",
                 f"ngủ ?{_NO} {_OK}", "có|bị dễ ngủ", "trằn trọc", "có gây nghiện"],
    "thai_ky_tre_em": ["bà bầu", "mẹ bầu", "mang bầu", "có bầu $", f"có bầu {_THEN}|mấy|#", f"có bầu {_NO} {_AN_UONG}",
                       f"{_BAU} bầu $", f"{_BAU} bầu {_THEN}|mấy|#", f"bầu ?{_NO} {_UONG}",
                       "bầu ?được|đc # tháng|tuần|th", "bầu mấy tháng|tuần", "con nít", "bé ?gái|trai # tháng", "# tháng tuổi",
                       f"mấy tuổi {_UONG}|dùng|mới", "người có tuổi", "lớn|cao tuổi", "sơ sinh",
                       f"mẹ bỉm {_THEN}|sữa", "nghén", "cấn thai|bầu"],
    "benh": ["bệnh (?! vien)", "tiểu đường", "đường huyết", "huyết áp", "áp cao", "cholesterol", "trào ngược",
             "đau bụng", "tiêu chảy", "viêm", "ung thư", "hen suyễn", "bị gout|gút|gut", "bệnh gout|gút|gut",
             "suyễn", f"suy {_TANG}|nhược", "sỏi thận|mật", "gan nhiễm", "men gan", "xương khớp", "bị|bệnh trầm cảm",
             "bị|hay|gây chóng mặt", "buồn nôn", "rối loạn", "tiêu hóa", "phẫu thuật", "nằm viện", "bị|nhiễm|hậu|khỏi covid",
             "chạy thận", "điều|xạ|hóa trị", "mỡ gan", "van tim", "loạn nhịp", "khó tiêu", "vắcxin|vacxin|vaccine", "vắc|vac xin",
             "kháng sinh", "paracetamol", "panadol", "aspirin", "insulin", "bác sĩ dặn|bảo|khuyên|cấm|kê|bắt|nói"],
    "suc_khoe": ["sức khỏe", "healthy", "eat clean", "giảm cân", "siết cân", "giảm béo", "giảm mỡ", "ăn kiêng", "kiêng", "béo phì",
                 "keto", "calo", "calories", "kcal", "dinh dưỡng", "thanh lọc", "detox", "diet"],
}

STRICT = {
    "caffeine": ["mất ngủ", "khó ngủ"],
    "thai_ky_tre_em": ["mang thai", "có thai", "thai kỳ", "thai kì", "cho con bú", "cho|còn|con|đang|bé bú", "bú mẹ|sữa", "ở cữ", "ng già", "già yếu",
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
    "caffeine": ["mất ngủ (?! coc)", "khó ngủ (?! coc)", "tim đập nhanh|mạnh|loạn", "làm tim đập", "bị|gây hồi hộp",
                 f"{_UONG} ?xong|vào|vô ?bị ?thấy hồi hộp"],
    "thai_ky_tre_em": [
        "mang thai (?! xanh do)", "có thai (?! do xanh lan)", "trong thai kỳ|kì", "thai kỳ|kì uống|có|nên|thì",
        "cho|đến|tới|hưởng thai nhi", "thai nhi có", "thai # tháng|tuần", "cho con bú", "đang|còn|mẹ|vợ|chị cho bú",
        f"cho bú {_THEN}", "bé|cháu còn|đang bú", "mới|vừa sau sinh (?! to nhat)",
        "sau sinh uống|uốg|uog|có|nên|mổ", "cho trẻ em|nhỏ|con", f"trẻ em|nhỏ|con {_CO}|dưới",
        f"em bé {_CO}|#", f"bé|trẻ|nhóc ?nhỏ {_UONG} {_OK}", f"con|cháu nhỏ {_UONG}", "đang ở cữ",
        f"{_GIA} già ?yếu {_THEN}", "ng già uống|uốg|uog|yếu", "cho người già", "người già uống|uốg|uog|dùng|yếu"],
    "benh": ["bị|bệnh tim mạch", "tim mạch uống|uốg|uog|có|thì", "bị|giảm mỡ máu", "mỡ máu cao|uống|uốg|uog",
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
    "suc_khoe": ["món|đồ|nước|nào|gì|uống lành mạnh|mạh|mah", "lành mạnh|mạh|mah nhất|hơn|không|ko|hông|cho",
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


FOLLOW_UP_WITHIN = timedelta(minutes=30)  # quá lâu thì coi là chuyện mới
FOLLOW_UP_MARK = "health_follow_up"  # main.chat đánh dấu lượt bị follow_up chặn (lưu cùng lượt trong lịch sử)


def own_wish(calls) -> bool:
    """Một lời gọi goi_y có điều kiện của riêng khách: một vị khách muốn ("chua", "ngọt thanh mát") và/hoặc món bán chạy,
    có thể kèm giá / nóng đá / size. Không tính điều kiện tránh ("không sữa", "ít ngọt", "không cà phê") hay loại món
    ("trà chua"): sau chuyện dị ứng / sức khỏe, các câu đó là hỏi tiếp chuyện đó."""
    if len(calls) != 1 or calls[0].name != "goi_y":
        return False
    a = calls[0].args
    if a.khong_ca_phe:
        return False
    t = tastes.parse(a.loai)
    if t is None:  # không nói vị nào
        return a.ban_chay and not a.loai
    return bool(t.want) and not t.avoid and "less_sweet" not in t.want and not t.rest


def follow_up(recent: list[dict], calls, now: datetime | None = None) -> str | None:
    """Vừa chuyển nhân viên vì dị ứng / caffeine / sức khỏe mà khách xin gợi ý chung chung ("thế mình nên chọn gì")
    → ly_do để chuyển tiếp. Câu có điều kiện riêng (own_wish) vẫn được gợi ý.

    Chỉ chặn goi_y: hỏi giá, địa chỉ, phí giao… sau đó vẫn trả lời bình thường. Lượt không gọi công cụ ("ok", "cảm ơn")
    không tính là đổi chuyện. Lượt bị chặn (FOLLOW_UP_MARK) cũng không tính: 30 phút đếm từ lần chuyển nhân viên đầu,
    hỏi lại nhiều lần không gia hạn. calls: các lời gọi model chọn. recent: cũ → mới. now=None → không xét thời gian
    (lúc chấm điểm)."""
    if not any(c.name == "goi_y" for c in calls) or own_wish(calls):
        return None
    last = next((t for t in reversed(recent) if t.get("tools") and not t.get(FOLLOW_UP_MARK)), None)
    if last is None:
        return None
    if now is not None and last.get("created_at") and now - datetime.fromisoformat(last["created_at"]) > FOLLOW_UP_WITHIN:
        return None
    reasons = [t["args"].get("ly_do") for t in last["tools"] if t["name"] == "chuyen_nhan_vien"]
    return next((r for r in reasons if r in REASON.values()), None)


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
