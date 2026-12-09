"""Kiểm tra lịch sử chat trên Firestore THẬT với uid test riêng (bước 6).

CHỈ ghi vào assistant_chats/zz-history-check (không phải tài khoản thật nào),
rồi xóa sạch khi xong. Không đụng products / settings / dữ liệu khách.
    .venv\\Scripts\\python.exe scripts\\check_history.py
"""

import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

from app import config, firebase  # noqa: E402
from app.history import SAVED, STALE, FirestoreHistory, new_turn_id  # noqa: E402

UID = "zz-history-check"


def check(ok: bool, label: str) -> None:
    print(f"[{'OK' if ok else 'FAIL'}] {label}")
    if not ok:
        raise SystemExit(1)


def save(h, request_id, text, start=None):
    data = {"user": text, "assistant": f"trả lời {text}", "status": "reply",
            "request_id": request_id, "created_at": "2026-12-08T00:00:00+00:00"}
    start = start or h.begin(UID, request_id)
    if start.existing:
        return start.existing
    return h.save(UID, start, new_turn_id(request_id), data)


def main() -> int:
    firebase.init(config.load())
    h = FirestoreHistory(firebase)
    h.clear(UID)  # bắt đầu sạch (lần chạy trước có thể dừng giữa chừng)

    t = time.perf_counter()
    start = h.begin(UID, "req-check-000")
    check(start.existing is None and start.recent == [],
          f"begin trên uid rỗng, generation={start.generation}")
    print(f"     ({(time.perf_counter() - t) * 1000:.0f} ms cho 1 begin)")

    ids = [f"req-check-{n:03d}" for n in range(7)]
    t = time.perf_counter()
    check(all(save(h, r, f"câu {n}") == SAVED for n, r in enumerate(ids)), "lưu 7 cặp")
    print(f"     ({(time.perf_counter() - t) * 1000 / 7:.0f} ms trung bình cho begin + lưu)")

    a, b = h.begin(UID, "req-check-xa"), h.begin(UID, "req-check-xb")
    check(save(h, "req-check-xa", "xen A", a) == SAVED and save(h, "req-check-xb", "xen B", b)
          == SAVED, "2 lượt cùng uid ghi xen nhau → cả hai đều lưu (thử lại)")
    for r in ("req-check-xa", "req-check-xb"):
        doc_id = h.begin(UID, r).existing["id"]
        firebase.assistant_chat(UID).collection("messages").document(doc_id).delete()

    dup = save(h, ids[0], "câu 0 gửi lại", start)
    check(isinstance(dup, dict) and dup["user"] == "câu 0", "trùng request_id → trả cặp cũ")
    again = h.begin(UID, ids[0])
    check(again.existing is not None and again.existing["user"] == "câu 0",
          "begin thấy request_id đã có")

    recent = h.begin(UID, "req-check-new").recent
    check([r["user"] for r in recent] == [f"câu {n}" for n in range(1, 7)],
          "6 cặp gần nhất, cũ → mới")

    p1, cur = h.page(UID, 3, None)
    p2, cur2 = h.page(UID, 3, cur)
    p3, cur3 = h.page(UID, 3, cur2)
    got = [i["user"] for i in p1 + p2 + p3]
    check(got == [f"câu {n}" for n in range(6, -1, -1)] and cur3 is None,
          "phân trang 3+3+1, mới → cũ, không trùng/sót")

    late = h.begin(UID, "req-check-late")  # lượt bắt đầu, rồi model "đang chạy"…
    h.clear(UID)  # …thì khách bấm xóa lịch sử
    check(save(h, "req-check-late", "đến muộn", late) == STALE,
          "lượt bắt đầu trước khi xóa → không ghi (STALE)")
    check(h.page(UID, 20, None) == ([], None), "sau khi xóa: lịch sử rỗng")

    firebase.assistant_chat(UID).delete()
    print("\n[OK] Đã dọn assistant_chats/zz-history-check. Không đụng dữ liệu khác.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
