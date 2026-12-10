"""Ý định đang chờ vị trí (giai đoạn 2, bước 7): `pending_id → (uid, câu hỏi, intent)`.

Khi khách hỏi gợi ý mà app chưa gửi vị trí, backend trả `ask_location` + `pending_id` và giữ ý định model
vừa đọc trong bộ nhớ 5 phút. App gửi lại câu hỏi (request_id mới) kèm `pending_id` → backend lấy ý định này,
KHÔNG gọi model lần 2. Dùng 1 lần; sai uid / khác câu hỏi / hết hạn → coi như không có (gọi model như thường).
Chỉ trong bộ nhớ của 1 tiến trình: khởi động lại backend thì mất, app vẫn chạy đúng (gọi model lại).
"""

import secrets
import threading
import time
from dataclasses import dataclass

TTL_SECONDS = 300
MAX_ITEMS = 10_000


@dataclass(frozen=True)
class _Entry:
    uid: str
    message: str
    intent: object
    expires: float


class PendingIntents:
    def __init__(self, ttl: float = TTL_SECONDS, clock=time.monotonic):
        self.ttl, self.clock = ttl, clock
        self._items: dict[str, _Entry] = {}
        self._lock = threading.Lock()

    def put(self, uid: str, message: str, intent) -> str:
        pending_id = secrets.token_urlsafe(18)  # 24 ký tự, không đoán được
        now = self.clock()
        with self._lock:
            if len(self._items) >= MAX_ITEMS:
                self._items = {k: v for k, v in self._items.items() if v.expires > now}
                while len(self._items) >= MAX_ITEMS:  # vẫn đầy → bỏ cái cũ nhất
                    self._items.pop(next(iter(self._items)))
            self._items[pending_id] = _Entry(uid, message, intent, now + self.ttl)
        return pending_id

    def take(self, pending_id: str | None, uid: str, message: str):
        """Ý định đã lưu, hoặc None. Đúng uid mới xóa (uid khác không "đốt" được pending của người khác)."""
        if not pending_id:
            return None
        with self._lock:
            entry = self._items.get(pending_id)
            if entry is None or entry.uid != uid:
                return None
            del self._items[pending_id]
        if entry.expires <= self.clock() or entry.message != message:
            return None
        return entry.intent
