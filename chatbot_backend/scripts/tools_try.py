"""Chạy thử cách D với model thật (Ollama), qua đúng API /assistant/chat, trên menu chụp sẵn.

Không đụng Firebase (menu chụp, lịch sử trong bộ nhớ, không thời tiết / đơn hàng). In ra công cụ model chọn,
câu trả lời, thời gian từng câu + p50/p95. Dùng để đo tuần 1 (model gốc) và so với bản fine-tune sau này.

    .venv\\Scripts\\python.exe scripts\\tools_try.py --model qwen3:4b-instruct-2507-q4_K_M
    .venv\\Scripts\\python.exe scripts\\tools_try.py --model qwen3:4b-instruct-2507-q4_K_M --out notes\\tools_try_base.json
Nơi chạy (local / Kaggle) theo LLM_MODE trong .env; --model đổi tên model (mặc định: model của nơi chạy).
"""

import argparse
import json
import statistics
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import httpx  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.config import load_llm  # noqa: E402
from app.history import MemoryHistory  # noqa: E402
from app.llm import ToolLLM  # noqa: E402
from app.llm_endpoint import source  # noqa: E402
from app.main import Deps, create_app  # noqa: E402
from app.menu import Menu  # noqa: E402
from app import writer  # noqa: E402

SNAPSHOT = ROOT / "fixtures" / "menu_snapshot.json"
SHOP = {"name": "Meow Coffee", "address": "12 Đường Test, Quận 1", "phone": "0900000000",
        "open_time": "07:00", "close_time": "21:00", "online_paused": False}

# Mỗi đoạn là một cuộc hội thoại (lịch sử giữ trong đoạn, xóa giữa các đoạn).
CONVERSATIONS = [
    ["chào shop", "bạc xỉu giá bao nhiêu", "size L thì sao", "nó có nóng không"],
    ["cho tôi các món bán chạy nhất", "đắt hơn xíu", "món trên 30k", "rẻ hơn chút"],
    ["gợi ý món mát mát dưới 30k không cà phê", "có món nóng không"],
    ["tra dao cam sa bn tien z", "co mon nao duoi 25 canh hok", "từ 20 tới 25k có món trà nào"],
    ["trà sữa matcha có caffeine không", "quán ở đâu", "mấy giờ đóng cửa",
     "giá cà phê đen với trà gừng", "đặt 2 ly bạc xỉu giao về nhà", "hôm nay nên uống gì"],
    ["cacao dầm flan gồm những gì", "món đó còn không", "cảm ơn nha"],
]


class Timed(ToolLLM):
    """Ghi lại quyết định + thời gian của lần gọi 1."""

    def decide(self, history, message):
        t = time.perf_counter()
        try:
            d = super().decide(history, message)
            self.last = {"tools": [{c.name: c.args.model_dump(exclude_defaults=True)} for c in d.calls],
                         "reply": d.reply}
            return d
        except Exception as e:
            self.last = {"error": f"{type(e).__name__}: {e}"}
            raise
        finally:
            self.last_s = time.perf_counter() - t
            self.wrote = None

    def write(self, message, facts):
        t = time.perf_counter()
        try:
            text = super().write(message, facts)
            self.wrote = {"text": text, "ok": writer.check(text, facts)}
            return text
        finally:
            self.wrote = {**(self.wrote or {"error": True}), "s": round(time.perf_counter() - t, 2)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", help="tên model Ollama (mặc định: model của LLM_MODE)")
    ap.add_argument("--timeout", type=float, default=120)
    ap.add_argument("--out", type=Path, help="ghi kết quả JSON (ví dụ notes/tools_try_base.json)")
    args = ap.parse_args()

    cfg = load_llm()
    llm = Timed(source(cfg), timeout=args.timeout, client=httpx.Client(), model=args.model)
    menu = Menu.from_snapshot(SNAPSHOT, shop=SHOP)
    deps = Deps(menu=menu, llm=llm, verify_uid=lambda _t: "uid-try", history=MemoryHistory())
    model = args.model or source(cfg).get().model
    print(f"Model {model} ({cfg.mode})\n")

    rows, call1, total = [], [], []
    with TestClient(create_app(deps)) as client:
        headers = {"Authorization": "Bearer try"}
        llm.decide([], "chào")  # nạp model vào RAM, không tính giờ
        for convo in CONVERSATIONS:
            client.delete("/assistant/history", headers=headers)
            for message in convo:
                t = time.perf_counter()
                r = client.post("/assistant/chat", headers=headers, json={
                    "message": message, "request_id": uuid.uuid4().hex, "location_skipped": True}).json()
                dt = time.perf_counter() - t
                call1.append(llm.last_s)
                total.append(dt)
                cards = [f"{i['name']} {i['price']}" for tab in (r.get("tabs") or {}).values() for i in tab]
                row = {"message": message, **llm.last, "write": llm.wrote, "status": r.get("status"),
                       "text": r.get("text"),
                       "cards": cards, "call1_s": round(llm.last_s, 2), "total_s": round(dt, 2)}
                rows.append(row)
                w = f"\n   ✎ {llm.wrote}" if llm.wrote else ""
                print(f"[{dt:4.1f}s] {message}\n   → {llm.last}{w}\n   ← {r.get('status')}: {r.get('text')}"
                      + (f"\n     thẻ: {', '.join(cards)}" if cards else ""))
            print()

    def p95(xs):
        return sorted(xs)[max(0, round(0.95 * len(xs)) - 1)]
    summary = {"model": model, "mode": cfg.mode, "n": len(total),
               "call1_p50": round(statistics.median(call1), 2), "call1_p95": round(p95(call1), 2),
               "total_p50": round(statistics.median(total), 2), "total_p95": round(p95(total), 2)}
    print(json.dumps(summary, ensure_ascii=False))
    if args.out:
        args.out.write_text(json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=1),
                            encoding="utf-8")
        print(f"Đã ghi {args.out}")


if __name__ == "__main__":
    main()
