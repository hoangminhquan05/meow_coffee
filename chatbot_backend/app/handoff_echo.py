"""Chặn việc model chuyển nhân viên chỉ vì lịch sử vừa có một lần chuyển nhân viên.

Thấy trên iPhone thật 15/12/2026 (máy RTX, meow-tools-v2): sau một câu bị lưới an toàn chuyển nhân viên, các câu xin gợi ý
theo vị ("món có vị chua", "có món nào ngọt không", "có món nào đắng không") đều bị model chọn chuyen_nhan_vien. Hỏi riêng
từng câu (không kèm lịch sử) thì model gọi goi_y đúng. Mỗi lượt chuyển nhân viên lại nằm trong lịch sử nên câu sau càng dễ
bị chuyển theo, tới khi các lượt đó trôi khỏi 6 lượt gần nhất.

Model chép cả lý do: sau câu "dị ứng sữa", câu "có món nào ngọt không" cũng thành chuyen_nhan_vien{ly_do: di_ung}.

Xử lý: model chỉ gọi chuyen_nhan_vien và 6 lượt gần nhất đã có chuyen_nhan_vien → gọi lại model MỘT lần chỉ với câu đó
(không kèm lịch sử). Lần hai vẫn chuyển nhân viên, chỉ trả lời bằng chữ, hay lỗi thì giữ lần đầu (chuyển nhân viên là đường
an toàn). Lần hai gọi công cụ khác thì:
- lý do lần đầu KHÔNG phải sức khỏe (đơn hàng, khiếu nại, ngoài phạm vi) → dùng lần hai;
- lý do lần đầu là dị ứng / caffeine / sức khỏe → chỉ dùng lần hai khi đó là goi_y theo MỘT vị khách muốn ("chua", "ngọt",
  "đắng", "béo", "thanh"), không kèm chữ nào khác, không "ít ngọt", không "không cà phê". Hỏi riêng thì "món nào không có sữa"
  hay "vậy uống gì được" cũng thành goi_y (đo 15/12/2026) — gợi ý món cho người vừa nói bị dị ứng là không được.

Không gọi lại khi lượt có công cụ gần nhất là chuyển nhân viên vì sức khỏe (trong 30 phút): câu này là câu hỏi tiếp của
chuyện đó ("thế mình nên chọn gì" sau "mình dị ứng sữa"), cùng điều kiện với safety.follow_up.
Lưới an toàn (safety.check) vẫn chạy trước model như cũ; câu bị lưới chặn không tới bước này.
"""

import logging
from datetime import datetime

from . import safety, tastes
from .llm import Decision

log = logging.getLogger("chatbot")

HEALTH = frozenset(safety.REASON.values())  # di_ung, caffeine, suc_khoe


def _handed_off(turn: dict) -> bool:
    return any(t.get("name") == "chuyen_nhan_vien" for t in turn.get("tools") or [])


def copied(decision: Decision, recent: list[dict], now: datetime | None = None) -> bool:
    """Lần gọi này có thể là model chép lần chuyển nhân viên trong lịch sử không. recent: cũ → mới."""
    calls = decision.calls
    if not calls or any(c.name != "chuyen_nhan_vien" for c in calls):
        return False
    if not any(_handed_off(t) for t in recent):
        return False
    return safety.follow_up(recent, ["goi_y"], now) is None


def _health(decision: Decision) -> bool:
    return any(c.name == "chuyen_nhan_vien" and c.args.ly_do in HEALTH for c in decision.calls)


def _taste_wish(decision: Decision) -> bool:
    """goi_y chỉ theo vị khách muốn ("chua", "ngọt ngọt"), có thể kèm giá / nóng đá / size / bán chạy."""
    if len(decision.calls) != 1 or decision.calls[0].name != "goi_y":
        return False
    a = decision.calls[0].args
    t = tastes.parse(a.loai)
    return (t is not None and bool(t.want) and not t.avoid and "less_sweet" not in t.want and not t.rest
            and not a.khong_ca_phe)


def usable(first: Decision, again: Decision) -> bool:
    """Lần gọi lại (không kèm lịch sử) có được dùng thay lần đầu (chuyển nhân viên) không."""
    if not again.calls or any(c.name == "chuyen_nhan_vien" for c in again.calls):
        return False
    return _taste_wish(again) if _health(first) else True


def recheck(decision: Decision, message: str, recent: list[dict], decide_alone,
            now: datetime | None = None) -> tuple[Decision, bool]:
    """(quyết định dùng được, có gọi lại model không). decide_alone(message) = hỏi model không kèm lịch sử."""
    if not copied(decision, recent, now):
        return decision, False
    try:
        again = decide_alone(message)
    except Exception as e:  # noqa: BLE001 — lần gọi lại hỏng thì giữ lần đầu (chuyển nhân viên)
        log.warning("Chuyển nhân viên sau lượt chuyển nhân viên → gọi lại model: lỗi %s, giữ lần đầu", type(e).__name__)
        return decision, True
    use = usable(decision, again)
    log.info("Chuyển nhân viên sau lượt chuyển nhân viên → gọi lại model không kèm lịch sử: %s%s",
             ",".join(c.name for c in again.calls) or "reply", "" if use else " (giữ chuyển nhân viên)")
    return (again if use else decision), True
