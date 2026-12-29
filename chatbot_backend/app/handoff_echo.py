"""Chặn việc model chuyển nhân viên chỉ vì lịch sử vừa có một lần chuyển nhân viên.

Thấy trên iPhone thật 15/12/2026 (máy RTX, meow-tools-v2): sau một câu bị lưới an toàn chuyển nhân viên, các câu xin gợi ý
theo vị ("món có vị chua", "có món nào ngọt không", "có món nào đắng không") đều bị model chọn chuyen_nhan_vien. Hỏi riêng
từng câu (không kèm lịch sử) thì model gọi goi_y đúng. Mỗi lượt chuyển nhân viên lại nằm trong lịch sử nên câu sau càng dễ
bị chuyển theo, tới khi các lượt đó trôi khỏi 6 lượt gần nhất.

Xử lý: model chỉ gọi chuyen_nhan_vien và 6 lượt gần nhất đã có chuyen_nhan_vien → gọi lại model MỘT lần chỉ với câu đó
(không kèm lịch sử). Lần hai gọi công cụ khác → dùng lần hai. Lần hai vẫn chuyển nhân viên, chỉ trả lời bằng chữ, hay lỗi thì giữ
lần đầu (chuyển nhân viên là đường an toàn).

Lượt chuyển nhân viên vì dị ứng / caffeine / sức khỏe không nằm trong `recent` (safety.for_model bỏ ra, 28/12/2026).
Vì vậy model chọn lý do sức khỏe là nói về chính câu này, không phải chép → giữ, không gọi lại.
Câu trúng lưới an toàn vẫn đi qua đây, sau đó safety.with_staff luôn thêm chuyển nhân viên.
"""

import logging

from . import safety
from .llm import Decision

log = logging.getLogger("chatbot")

HEALTH = frozenset(safety.REASON.values())  # di_ung, caffeine, suc_khoe


def _handed_off(turn: dict) -> bool:
    return any(t.get("name") == "chuyen_nhan_vien" for t in turn.get("tools") or [])


def copied(decision: Decision, recent: list[dict]) -> bool:
    """Lần gọi này có thể là model chép lần chuyển nhân viên trong lịch sử không. recent: cũ → mới."""
    calls = decision.calls
    if not calls or any(c.name != "chuyen_nhan_vien" or c.args.ly_do in HEALTH for c in calls):
        return False
    return any(_handed_off(t) for t in recent)


def usable(again: Decision) -> bool:
    """Lần gọi lại (không kèm lịch sử) có được dùng thay lần đầu (chuyển nhân viên) không."""
    return bool(again.calls) and all(c.name != "chuyen_nhan_vien" for c in again.calls)


def recheck(decision: Decision, message: str, recent: list[dict], decide_alone) -> tuple[Decision, bool]:
    """(quyết định dùng được, có gọi lại model không). decide_alone(message) = hỏi model không kèm lịch sử."""
    if not copied(decision, recent):
        return decision, False
    try:
        again = decide_alone(message)
    except Exception as e:  # noqa: BLE001 — lần gọi lại hỏng thì giữ lần đầu (chuyển nhân viên)
        log.warning("Chuyển nhân viên sau lượt chuyển nhân viên → gọi lại model: lỗi %s, giữ lần đầu", type(e).__name__)
        return decision, True
    use = usable(again)
    log.info("Chuyển nhân viên sau lượt chuyển nhân viên → gọi lại model không kèm lịch sử: %s%s",
             ",".join(c.name for c in again.calls) or "reply", "" if use else " (giữ chuyển nhân viên)")
    return (again if use else decision), True
