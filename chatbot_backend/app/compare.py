"""Chặn việc model chép "rẻ hơn / đắt hơn" của lượt trước cho một câu hỏi mới.

Thấy trên app thật 12/12/2026: sau "rẻ hơn" → "rẻ hơn nữa", câu "gợi ý món mát dưới 30k" vẫn được model gọi
goi_y{so_voi_truoc: re_hon} và bỏ mất "dưới 30k" → quán báo "đã là món rẻ nhất". Lượt sai nằm lại trong lịch sử nên
câu sau sai theo.

Nhận biết: có so_voi_truoc mà câu khách không có từ so sánh nào. Xử lý: gọi lại model MỘT lần, chỉ với câu đó (không kèm
lịch sử) để lấy đủ điều kiện khách vừa nói. Chỉ bỏ tham số thì mất "dưới 30k". Lần hai vẫn còn so_voi_truoc → bỏ nó.
"""

import logging
import re
import unicodedata
from dataclasses import replace

from .catalog import normalize
from .llm import Decision

log = logging.getLogger("chatbot")

# Từ có dấu: khớp đúng dấu, để "đặt", "món đó", "bột", "nửa" không thành "đắt", "đỡ", "bớt", "nữa".
_WORDS = frozenset("""hơn rẻ đắt mắc cao thấp mềm bớt đỡ nữa giảm tăng kém bèo chát xuống tốn""".split())
# Khách gõ không dấu. "dat" có thể là "đặt" → vẫn coi là so sánh: nhầm chiều này chỉ là không gọi lại, như trước.
# Không nhận "do" (= "đó"), "ton", "beo" (= "béo"), "kem" (kem trứng) đứng một mình.
_PLAIN = frozenset(normalize(w) for w in _WORDS) - {"do", "ton", "beo", "kem"}
_PHRASES = re.compile(r"\b(?:it tien|nhieu tien|tiet kiem|do ton|do tien|len (?:chut|ti|xiu)|gia tot|qua ngan sach|len doi|chi them|nang gia)\b")
_NOT_COMPARE = re.compile(r"\b(?:ca|cà)\s+cao\b|\b(?:đổ|trở|do|tro)\s+(?:xuống|xuong)\b|\bm[aă]c\s+ca\b|\bmắc\s+ca\b")  # "ca cao", "hạt mắc ca" là tên món; "30k đổ xuống" là mức giá
_REPEAT = re.compile(r"([^\W\d_])\1+")  # "rẻ hơnnn" → "rẻ hơn"


def has_compare_word(message: str) -> bool:
    text = _NOT_COMPARE.sub(" ", unicodedata.normalize("NFC", message).lower())
    words = re.findall(r"[^\W\d_]+", _REPEAT.sub(r"\1", text))
    return any(w in _WORDS or w in _PLAIN for w in words) or _PHRASES.search(normalize(text)) is not None


def copied(decision: Decision, message: str) -> bool:
    """Model so với món trước, nhưng khách không hề so sánh."""
    return any(getattr(c.args, "so_voi_truoc", None) for c in decision.calls) and not has_compare_word(message)


def strip(decision: Decision) -> Decision:
    return replace(decision, calls=tuple(
        replace(c, args=c.args.model_copy(update={"so_voi_truoc": None})) if getattr(c.args, "so_voi_truoc", None) else c
        for c in decision.calls))


def keep_said_price(decision: Decision, message: str) -> Decision:
    """Câu so sánh có kèm giá: chỉ giữ giá khách nói TRONG CÂU NÀY. Model hay chép "dưới 30k" của lượt trước vào câu
    "rẻ hơn" → giữ lại thì món gợi ý không còn rẻ hơn nữa."""
    said = set(re.findall(r"\d+", message))

    def fix(c):
        gia = getattr(c.args, "gia", None)
        if not gia or not getattr(c.args, "so_voi_truoc", None) or set(re.findall(r"\d+", gia)) & said:
            return c
        return replace(c, args=c.args.model_copy(update={"gia": None}))
    return replace(decision, calls=tuple(fix(c) for c in decision.calls))


def recheck(decision: Decision, message: str, decide_alone) -> tuple[Decision, bool]:
    """(quyết định dùng được, có gọi lại model không). decide_alone(message) = hỏi model không kèm lịch sử."""
    if not copied(decision, message):
        return decision, False
    try:
        again = decide_alone(message)
    except Exception as e:  # noqa: BLE001 — lần gọi lại hỏng thì dùng lần đầu, bỏ phần so sánh
        log.warning("so_voi_truoc không có trong câu khách → gọi lại model: lỗi %s, dùng lần đầu", type(e).__name__)
        return strip(decision), True
    still = copied(again, message)
    log.info("so_voi_truoc không có trong câu khách → gọi lại model không kèm lịch sử: %s%s",
             ",".join(c.name for c in again.calls) or "reply", " (vẫn còn, đã bỏ)" if still else "")
    return strip(again) if still else again, True
