"""Lịch sử mua của khách (giai đoạn 2, bước 5) → {product_id: số ly} cho tab "Dành cho bạn".

- Đọc tối đa 50 đơn online gần nhất của khách, giữ 20 đơn **hoàn tất** gần nhất.
- Chỉ trả số ly theo món: không gửi chi tiết đơn cho model, không lưu lại, không log.
- Đọc lỗi → {} (gợi ý vẫn chạy, chỉ không có yếu tố lịch sử).
"""

import logging
import math
from collections.abc import Callable, Iterable

log = logging.getLogger("chatbot.purchases")

FETCH_LIMIT = 50
RECENT_COMPLETED = 20


def _money(value) -> bool:
    """Giống `validMoney`: số hữu hạn, ≥ 0, không có phần lẻ."""
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value) and value >= 0 and value == int(value))


def valid_item(item) -> bool:
    """Giống `validOrderItem` (lib/models/order_validation.dart) — dòng hàng hợp lệ để thống kê."""
    if not isinstance(item, dict):
        return False
    pid, name, price = item.get("product_id"), item.get("name"), item.get("unit_price")
    return (isinstance(pid, str) and bool(pid.strip()) and isinstance(name, str) and bool(name.strip())
            and _money(price) and _money(item.get("quantity")) and item["quantity"] > 0)


def count_items(orders: Iterable[dict]) -> dict[str, int]:
    """Cộng số ly theo product_id trên các đơn `completed`, bỏ dòng hàng không hợp lệ."""
    counts: dict[str, int] = {}
    for order in orders:
        if not isinstance(order, dict) or order.get("status") != "completed":
            continue
        items = order.get("items")
        for item in items if isinstance(items, list) else ():
            if valid_item(item):
                pid = item["product_id"].strip()
                counts[pid] = counts.get(pid, 0) + int(item["quantity"])
    return counts


class PurchaseHistory:
    """`fetch(uid, limit)` = `firebase.customer_orders` (đơn mới nhất trước); test truyền hàm giả."""

    def __init__(self, fetch: Callable[[str, int], list[dict]]):
        self.fetch = fetch

    def counts(self, uid: str) -> dict[str, int]:
        try:
            orders = self.fetch(uid, FETCH_LIMIT)
        except Exception as e:  # noqa: BLE001 — lỗi Firestore không được làm hỏng câu trả lời
            log.warning("đọc lịch sử mua lỗi: %s", type(e).__name__)
            return {}
        completed = [o for o in orders if isinstance(o, dict) and o.get("status") == "completed"]
        return count_items(completed[:RECENT_COMPLETED])
