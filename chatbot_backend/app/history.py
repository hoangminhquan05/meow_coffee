"""Lịch sử chat AI theo uid: lưu cặp hỏi–đáp, chống gửi trùng, phân trang, xóa an toàn.

Cấu trúc Firestore:
    assistant_chats/{uid}                 { generation, clearing, last_turn_at }
    assistant_chats/{uid}/messages/{id}   { user, assistant, status, request_id,
                                            generation, created_at }
`id` = "<10^16 - epoch_µs, 16 số>-<request_id>": thời gian ĐẢO NGƯỢC, nên sắp id TĂNG dần
(Firestore có sẵn, không cần tạo index) = mới → cũ.

Nhanh vì mạng tới Firestore ~0,3 s/lượt (đo 08/12/2026):
- `begin`: 3 lượt đọc chạy SONG SONG (hồ sơ chat, request_id trùng, 6 cặp gần nhất);
- `save`: MỘT lần ghi nguyên khối (batch), kèm điều kiện "hồ sơ chat chưa đổi từ lúc
  begin đọc" (update_time). DELETE đổi hồ sơ → lượt đang chờ model ghi thất bại → bỏ.
  Không dùng transaction (4 lượt đi-về).

Hai bản cài đặt cùng hành vi, chung logic `save`:
- `FirestoreHistory`: chạy thật (qua allowlist trong firebase.py);
- `MemoryHistory`: Firestore giả trong bộ nhớ cho test.
"""

import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

RECENT_PAIRS = 6  # số cặp gần nhất đưa cho model làm ngữ cảnh
MAX_PAGE = 50
DELETE_BATCH = 200
SAVE_ATTEMPTS = 2
TURN_ID = re.compile(r"^\d{16}-[A-Za-z0-9_-]{8,64}$")
_EPOCH_CAP = 10**16
_last_us = 0
_id_lock = threading.Lock()


def new_turn_id(request_id: str) -> str:
    """Id tăng chặt theo thời gian trong tiến trình (2 câu cùng µs vẫn đúng thứ tự)."""
    global _last_us
    with _id_lock:
        _last_us = max(time.time_ns() // 1000, _last_us + 1)
        return f"{_EPOCH_CAP - _last_us:016d}-{request_id}"


@dataclass
class Start:
    """Đọc một lần TRƯỚC khi gọi model (không giữ khóa/transaction lúc chờ model)."""

    generation: int = 0
    clearing: bool = False
    version: object = None  # dấu phiên bản hồ sơ chat lúc đọc; None = chưa có hồ sơ
    existing: dict | None = None  # request_id này đã có cặp → trả lại, không gọi model
    recent: list[dict] = field(default_factory=list)  # cũ → mới


SAVED, STALE = "saved", "stale"


def public(turn_id: str, data: dict) -> dict:
    """Các trường trả cho client (không lộ generation / request_id)."""
    out = {"id": turn_id, "user": data["user"], "assistant": data["assistant"],
           "status": data["status"], "created_at": data["created_at"]}
    if data.get("tabs") is not None:  # lượt gợi ý món: thẻ món để app vẽ lại (không lộ constraints)
        out.update(tabs=data["tabs"], default_tab=data.get("default_tab"))
        if data.get("based_on") is not None:
            out["based_on"] = data["based_on"]
    return out


class _Base:
    def begin(self, uid: str, request_id: str) -> Start:
        raise NotImplementedError

    def _commit(self, uid: str, start: Start, turn_id: str, data: dict) -> bool:
        """Ghi cặp + chạm hồ sơ chat, nguyên khối. False nếu hồ sơ đã đổi từ lúc `start`."""
        raise NotImplementedError

    def save(self, uid: str, start: Start, turn_id: str, data: dict):
        """SAVED | STALE (lịch sử bị xóa trong lúc chờ model) | dict cặp cũ (trùng request_id)."""
        for _ in range(SAVE_ATTEMPTS):
            if start.clearing:
                return STALE
            if self._commit(uid, start, turn_id, data):
                return SAVED
            # Hồ sơ đã đổi: do DELETE, do lượt trùng request_id, hoặc lượt khác cùng uid
            fresh = self.begin(uid, data["request_id"])
            if fresh.existing is not None:
                return fresh.existing
            if fresh.generation != start.generation:
                return STALE
            start = fresh  # chỉ là lượt khác ghi xen → thử lại với phiên bản mới
        return STALE


# ---------------------------------------------------------------------------

_POOL = ThreadPoolExecutor(max_workers=16, thread_name_prefix="firestore")


class FirestoreHistory(_Base):
    def __init__(self, fb):
        self.fb = fb  # module app.firebase (allowlist)

    def _refs(self, uid):
        chat = self.fb.assistant_chat(uid)
        return chat, chat.collection("messages")

    def begin(self, uid: str, request_id: str) -> Start:
        from google.cloud.firestore import FieldFilter
        from google.cloud.firestore_v1.field_path import FieldPath

        chat, msgs = self._refs(uid)
        dup_q = msgs.where(filter=FieldFilter("request_id", "==", request_id)).limit(1)
        recent_q = msgs.order_by(FieldPath.document_id()).limit(RECENT_PAIRS)
        meta_f = _POOL.submit(chat.get)
        dup_f = _POOL.submit(lambda: list(dup_q.stream()))
        recent_f = _POOL.submit(lambda: list(recent_q.stream()))

        snap = meta_f.result()
        meta = (snap.to_dict() or {}) if snap.exists else {}
        start = Start(generation=int(meta.get("generation", 0)),
                      clearing=bool(meta.get("clearing")),
                      version=snap.update_time if snap.exists else None)
        if dup := dup_f.result():
            start.existing = public(dup[0].id, dup[0].to_dict())
        elif not start.clearing:
            start.recent = [d.to_dict() for d in recent_f.result()][::-1]  # → cũ → mới
        return start

    def _commit(self, uid, start, turn_id, data) -> bool:
        from google.api_core import exceptions as gexc
        from google.cloud.firestore import SERVER_TIMESTAMP, LastUpdateOption

        chat, msgs = self._refs(uid)
        batch = self.fb.batch()
        if start.version is None:  # lượt đầu tiên của uid: tạo hồ sơ (lỗi nếu đã có)
            batch.create(chat, {"generation": 0, "clearing": False,
                                "last_turn_at": SERVER_TIMESTAMP})
        else:
            batch.update(chat, {"last_turn_at": SERVER_TIMESTAMP},
                         option=LastUpdateOption(start.version))
        batch.create(msgs.document(turn_id), {**data, "generation": start.generation})
        try:
            batch.commit()
            return True
        except (gexc.FailedPrecondition, gexc.AlreadyExists, gexc.NotFound, gexc.Aborted):
            return False

    def page(self, uid: str, limit: int, cursor: str | None):
        from google.cloud.firestore import FieldFilter
        from google.cloud.firestore_v1.field_path import FieldPath

        chat, msgs = self._refs(uid)
        q = msgs.order_by(FieldPath.document_id())  # id tăng = mới → cũ
        if cursor:
            q = q.where(filter=FieldFilter(FieldPath.document_id(), ">", msgs.document(cursor)))
        meta_f = _POOL.submit(chat.get)
        docs = list(q.limit(limit + 1).stream())
        if (meta_f.result().to_dict() or {}).get("clearing"):
            return [], None
        items = [public(d.id, d.to_dict()) for d in docs[:limit]]
        return items, (items[-1]["id"] if len(docs) > limit else None)

    def clear(self, uid: str) -> None:
        from google.cloud import firestore

        chat, msgs = self._refs(uid)
        # 1) tăng generation + bật clearing (đổi hồ sơ) → lượt đang chờ model ghi thất bại
        chat.set({"generation": firestore.Increment(1), "clearing": True}, merge=True)
        # 2) xóa theo lô; lỗi giữa chừng → 500, gọi lại DELETE là làm tiếp
        while docs := list(msgs.limit(DELETE_BATCH).stream()):
            batch = self.fb.batch()
            for d in docs:
                batch.delete(d.reference)
            batch.commit()
        # 3) tắt clearing
        chat.set({"clearing": False}, merge=True)


# ---------------------------------------------------------------------------


class MemoryHistory(_Base):
    """Firestore giả: cùng hành vi với FirestoreHistory (`rev` thay cho update_time)."""

    def __init__(self):
        self.lock = threading.Lock()
        self.meta: dict[str, dict] = {}
        self.msgs: dict[str, dict[str, dict]] = {}

    def _find(self, uid, request_id):
        for tid, d in self.msgs.get(uid, {}).items():
            if d["request_id"] == request_id:
                return public(tid, d)
        return None

    def begin(self, uid, request_id):
        with self.lock:
            meta = self.meta.get(uid)
            start = Start(generation=(meta or {}).get("generation", 0),
                          clearing=bool((meta or {}).get("clearing")),
                          version=meta["rev"] if meta else None,
                          existing=self._find(uid, request_id))
            if start.existing is None and not start.clearing:
                msgs = self.msgs.get(uid, {})
                start.recent = [msgs[k] for k in sorted(msgs)[:RECENT_PAIRS]][::-1]
            return start

    def _commit(self, uid, start, turn_id, data) -> bool:
        with self.lock:
            meta = self.meta.get(uid)
            if (meta["rev"] if meta else None) != start.version:
                return False
            if meta is None:
                meta = self.meta[uid] = {"generation": 0, "clearing": False, "rev": 0}
            meta["rev"] += 1
            self.msgs.setdefault(uid, {})[turn_id] = {**data, "generation": start.generation}
            return True

    def page(self, uid, limit, cursor):
        with self.lock:
            if self.meta.get(uid, {}).get("clearing"):
                return [], None
            msgs = self.msgs.get(uid, {})
            ids = [k for k in sorted(msgs) if cursor is None or k > cursor]
            items = [public(k, msgs[k]) for k in ids[:limit]]
            return items, (items[-1]["id"] if len(ids) > limit else None)

    def clear(self, uid):
        with self.lock:
            meta = self.meta.setdefault(uid, {"generation": 0, "clearing": False, "rev": 0})
            meta.update(generation=meta["generation"] + 1, clearing=True, rev=meta["rev"] + 1)
        with self.lock:
            self.msgs.pop(uid, None)
            meta.update(clearing=False, rev=meta["rev"] + 1)
