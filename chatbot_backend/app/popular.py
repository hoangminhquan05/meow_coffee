"""Món bán chạy 30 ngày (giai đoạn 2, bước 5b) → {product_id: số ly} cho tab "Bán chạy".

Cùng cách tính "Top món" ở màn Thống kê admin: đơn `completed`, cả online và tại quầy, cộng
`items[].quantity` theo `product_id`, bỏ dòng hàng không hợp lệ (xem `purchases.count_items`).

Cache 1 bản cho cả quán (mặc định 1 giờ, `POPULAR_CACHE_SECONDS`): đọc 30 ngày đơn tốn 1 lượt đọc
Firestore mỗi đơn, mà xếp hạng gần như không đổi trong 1 giờ. Đọc lỗi → dùng bản cũ nếu có, không có → {}
(tab "Bán chạy" xếp theo tên, lý do không ghi số ly); lần lỗi được thử lại sau 1 phút.
"""

import logging
import threading
import time
from collections.abc import Callable
from datetime import datetime, timedelta, timezone

from .purchases import count_items

log = logging.getLogger("chatbot.popular")

WINDOW = timedelta(days=30)
RETRY_SECONDS = 60


class PopularItems:
    """`fetch(start)` = `firebase.orders_since`; `clock` (giây, đơn điệu) và `now` (giờ UTC) để test."""

    def __init__(self, fetch: Callable[[datetime], list[dict]], *, cache_seconds: int = 3600,
                 clock=time.monotonic, now=lambda: datetime.now(timezone.utc)):
        self.fetch, self.ttl, self.clock, self.now = fetch, cache_seconds, clock, now
        self._counts: dict[str, int] | None = None
        self._expires = float("-inf")
        self._lock = threading.Lock()  # nhiều khách cùng lúc → chỉ 1 lần đọc Firestore

    def counts(self) -> dict[str, int]:
        with self._lock:
            if self.clock() < self._expires:
                return dict(self._counts or {})
            try:
                counts = count_items(self.fetch(self.now() - WINDOW))
            except Exception as e:  # noqa: BLE001 — lỗi Firestore không được làm hỏng câu trả lời
                log.warning("đọc món bán chạy lỗi: %s%s", type(e).__name__,
                            " — dùng bản cũ" if self._counts is not None else "")
                self._expires = self.clock() + min(self.ttl, RETRY_SECONDS)
                return dict(self._counts or {})
            self._counts, self._expires = counts, self.clock() + self.ttl
            return dict(counts)
