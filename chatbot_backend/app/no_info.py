"""Câu hỏi về quán mà dữ liệu không có (wifi, chỗ đậu xe, đặt bàn, thú cưng, bánh…): nói chưa có thông tin, đưa số điện thoại, không đoán.

Model không có công cụ cho các câu này nên hay chọn bừa địa chỉ hoặc phí giao hàng (khách giả 27/12/2026). Câu chỉ hỏi chuyện đó → trả lời luôn,
không gọi model. Câu hỏi kèm việc khác ("trà đào nhiêu tiền, quán có wifi không") → model vẫn chạy, `keep` bỏ lời gọi không ăn nhập.
Có dữ liệu thật cho chủ đề nào thì xóa chủ đề đó khỏi TOPICS.
"""

import re
import unicodedata
from dataclasses import replace

from . import answers, catalog, safety, said
from .catalog import normalize
from .llm import Decision
from .tools import parse_call

# Cách viết cụm từ giống app/safety.py. Chữ có dấu phải đúng dấu, chữ không dấu so với bản bỏ dấu.
TOPICS = {
    "wifi": ["wifi|wiffi|wf", "wi fi"],
    "chỗ đậu xe": ["đậu|đỗ|gửi|giữ|để|đổ xe|oto|ôtô", "đậu|đỗ|gửi|để ô tô", "bãi|hầm|chỗ xe"],
    "đặt bàn": ["đặt|giữ|book bàn (?! oi a nhi ha)", "đặt|giữ chỗ trước|ngồi", "còn bàn trống"],
    "thú cưng": ["thú cưng|nuôi", "chó mèo", "mèo chó", "pet", "mang|dẫn|dắt|đem|bế|cho ?theo ?bé|em|con mèo", "có|nuôi ?con ?bé mèo"],
    "bánh": ["bánh ngọt|mì|kem|tráng|bông|su|quy|mặn|bao|que|tiramisu|croissant|crepe|mousse|tart|donut|sinh|trung", "tiramisu", "croissant",
             "bán|mua|thêm|kèm|ăn|món ?món bánh (?! flan)", "có ?bán ?món ?loại bánh (?! flan)", "bánh gì|nào|không|ko|k|hông|hong|khum"],
    "đồ ăn": ["đồ|món ăn vặt|sáng|nhẹ|kèm|trưa|tối|gì|nào|không|ko|k|hông"],
    "chỗ ngồi": ["chỗ|ghế ngồi", "ổ cắm|điện", "phòng riêng|họp|lạnh|vip", "sân vườn|thượng", "không gian", "sức chứa"],
    "chi nhánh": ["mấy|nhiêu|có|thêm chi nhánh (?! hon)", "chi nhánh nào|khác|ở|gần|#", "mấy|có|còn cơ sở", "cơ sở nào|khác|#"],
    "khuyến mãi": ["khuyến|khuyển mãi|mại", "giảm giá", "mã giảm", "voucher", "ưu đãi", "tích điểm", "mua # tặng #", "thẻ thành viên"],
    "tuyển dụng": ["tuyển nhân|phục|người|part|thêm|không|ko|dụng", "tuyển ?thêm nhân viên", "part time"],
    "hình thức thanh toán": ["nhận|có|được|trả|bằng chuyển khoản", "quẹt|bằng thẻ", "tiền mặt", "momo", "zalopay"],
}
# Chỉ tính khi cả câu không xin món: "ngồi học nhóm uống gì cho tỉnh" là hỏi món
SOFT = {"chỗ ngồi": ["ngồi ?lại ?tại ?ở ?quán học|làm|lâu|nhóm|họp", "ngồi ?được mấy|bao|#", "học nhóm|bài", "quán ?có rộng|yên|ồn|chật|thoáng|đông", "máy lạnh", "điều hòa"],
        "tổ chức tiệc": ["tổ chức|làm|đãi tiệc|sinh nhật", "sinh nhật ở|tại"]}
STRICT = {"đặt bàn": ["đặt|giữ chỗ"], "thú cưng": ["mang|dẫn|dắt|đem|cho ?theo chó"], "đồ ăn": ["có|bán ?bán đồ ăn"]}
_TOPICS, _SOFT, _STRICT = (safety._table(t) for t in (TOPICS, SOFT, STRICT))

_DRINK = r"uong|mon|goi y|tu van|menu|nuoc uong|tra(?! tien| bang| the| loi| lai)|ca phe|cafe|cf|latte|matcha|bac xiu|cacao|size|ngon"
_ABOUT = {"dia_chi": r"dia chi|o dau|cho nao|duong nao|khu nao|dau (?:vay|a|z)", "gio_mo_cua": r"may gio|mo cua|dong cua|gio (?:mo|dong|nao)|con mo",
          "so_dien_thoai": r"sdt|dien thoai|hotline|so (?:cua|quan|shop)"}
_FEE = r"ship|giao|van chuyen|phi"
_PAID = re.compile(r"(?<!\w)(?:roi|chua|don|nham|hoan|loi|tru tien)(?!\w)")  # "chuyển khoản rồi mà chưa thấy đơn": việc của nhân viên


def _says(pattern: str, text: str) -> bool:
    return re.search(rf"(?<!\w)(?:{pattern})(?!\w)", text) is not None


def _all(tokens: list, table: list, same) -> set[str]:
    return {t for t in {row[0] for row in table} if safety._find(tokens, [row for row in table if row[0] == t], same)}


# Câu có hỏi quán mở / đóng / còn bán, còn nhận đơn lúc nào không ("đóng gói", "còn bàn", "đông" thì không phải)
_HOURS = re.compile(r"(?<!\w)(?:(?:mở|mo|đóng|dong)(?! (?:gói|goi|nắp|nap|app|miệng|mieng)(?!\w))|ngưng|ngung|(?:quán|quan|shop|tiệm|tiem) (?:có |co )?(?:nghỉ|nghi)"
                    r"|(?:giờ|gio) (?:bán|ban|nhận|nhan|làm|lam|hoạt|hoat)|(?:còn|con|hết|het) (?:bán|ban|nhận|nhan|đặt|dat|làm|lam|phục vụ|phuc vu)"
                    r"|(?:bán|ban) (?:chưa|chua|tới|toi|đến|den|từ|tu|lúc|luc|không|khong)|(?:quán|quan|shop) bán)(?!\w)")


def _is_hours(name: str, args: dict) -> bool:
    return name == "thong_tin_quan" and args.get("chu_de") == "gio_mo_cua"


def hours_if_asked(decision: Decision, message: str, recent: list[dict]) -> Decision:
    """Cứ thấy chữ chỉ giờ là model hay chọn "giờ mở cửa" ("2h chiều giao kịp ko"). Câu không hỏi giờ quán → nhân viên."""
    if not any(_is_hours(c.name, c.args.model_dump()) for c in decision.calls):
        return decision
    text = said._clean(message)
    just_told = any(_is_hours(t["name"], t.get("args") or {}) for t in (recent[-1].get("tools") or [] if recent else []))
    if _HOURS.search(text) or just_told and _says("thi sao", normalize(text)):  # "còn chủ nhật thì sao" ngay sau khi nói giờ mở cửa
        return decision
    return replace(decision, calls=(*(c for c in decision.calls if not _is_hours(c.name, c.args.model_dump())), *STAFF.calls))


def topics(message: str) -> list[str]:
    """Các chủ đề chưa có dữ liệu mà khách hỏi, theo thứ tự trong TOPICS."""
    text = normalize(message)
    tokens = [safety._Key(w) for w in safety._WORD.findall(unicodedata.normalize("NFC", message))]
    found = _all(tokens, _TOPICS, safety._close) | _all(tokens, _STRICT, safety._exact)
    if not needs_more(message):
        found |= _all(tokens, _SOFT, safety._close)
    if "flan" in text:  # "cacao dầm flan có bánh không"
        found.discard("bánh")
    if _PAID.search(text):
        found.discard("hình thức thanh toán")
    return [t for t in dict.fromkeys((*TOPICS, *SOFT)) if t in found]


def needs_more(message: str) -> bool:
    """Câu còn hỏi việc bot làm được (món, giá, địa chỉ, giờ, giao hàng) → phải gọi model."""
    return _says("|".join((_DRINK, *_ABOUT.values(), _FEE)), normalize(message))


def text(found: list[str], shop: dict) -> str:
    phone = shop.get("phone")
    ask = f"Bạn gọi quán theo số {phone} để hỏi giúp mình nhé." if phone else answers.HANDOFF
    return f"Dạ, mình chưa có thông tin về {' và '.join(found)} ạ. {ask}"


STAFF = Decision(calls=(parse_call("chuyen_nhan_vien", {"ly_do": "ngoai_pham_vi"}),))


def keep(decision: Decision, message: str, products: list[dict]) -> Decision:
    """Bỏ lời gọi model chọn bừa cho phần chưa có dữ liệu; không còn lời gọi nào → STAFF."""
    said = normalize(message)

    def fits(c) -> bool:
        if c.name == "tra_mon":
            return bool(catalog.match(c.args.ten, products))
        if c.name == "goi_y":
            return _says(_DRINK, said) and not _says("banh|do an", normalize(c.args.loai or ""))
        if c.name == "thong_tin_quan":
            return _says(_ABOUT[c.args.chu_de], said)
        if c.name == "phi_giao_hang":
            return _says(_FEE, said)
        return c.args.ly_do != "ngoai_pham_vi"
    calls = tuple(c for c in decision.calls if fits(c))
    return replace(decision, calls=calls) if calls else STAFF
