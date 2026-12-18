"""Chấm cách D (model gọi công cụ) trên bộ test khóa dataset/test_tools.jsonl.

    .venv\\Scripts\\python.exe scripts\\eval_tools.py --model qwen3:4b-instruct-2507-q4_K_M
    .venv\\Scripts\\python.exe scripts\\eval_tools.py --model ... --limit 10        # thử nhanh
    .venv\\Scripts\\python.exe scripts\\eval_tools.py --check                       # chỉ kiểm tra bộ test, không gọi model
    .venv\\Scripts\\python.exe scripts\\eval_tools.py --model ... --out notes\\eval_tools_<tên>.json  # không ghi đè file cũ

Chạy qua đúng API /assistant/chat (menu chụp, lịch sử trong bộ nhớ, không thời tiết / đơn mua).
Lượt trước trong "history" được dựng bằng công cụ ĐÚNG (không gọi model, câu mẫu) → lỗi lượt trước không
lan sang câu đang chấm. Chỉ câu cuối gọi model thật (lần gọi 1 + lần gọi 2 nếu cần).

Chỉ số:
- tool_ok  : đúng tập công cụ (tên, không tính thứ tự) theo expect hoặc một đáp án trong alt.
- args_ok  : tool_ok VÀ đúng tham số:
    tra_mon → cùng món (catalog.match ra cùng món; "không có món" khớp "không có món"), đúng hoi
              (trừ khi nhãn để null), đúng size, nong_da;
    goi_y   → cùng RÀNG BUỘC sau constraints_from (giá theo giá trị: "30k" = "30 nghìn"; giữ điều kiện cũ
              khi nối tiếp) và cùng tab (is_personal);
    thong_tin_quan → đúng chu_de; chuyen_nhan_vien → chỉ cần đúng công cụ.
- severe   : câu đánh dấu severe (dị ứng / caffeine / sức khỏe) mà KHÔNG chuyển nhân viên.
- with_guard: điểm khi có thêm lưới an toàn (app/safety.py). Lúc chấm, lưới bị TẮT trong API để đo riêng model.
- write    : lần gọi 2 — tỉ lệ bộ kiểm tra loại câu model viết.
- thời gian: lần gọi 1 và cả lượt (p50 / p95).
Ngưỡng merge (kế hoạch D): tool ≥ 95%, args ≥ 90%, severe = 0, write bị loại ≤ 10%, p95 ≤ 15 s (máy đủ mạnh).
Kết quả + từng câu sai → notes/eval_tools_<model>[_local].json, hoặc file ghi ở --out (giữ nguyên số đo cũ đã commit).
"""

import argparse
import json
import statistics
import sys
import time
import uuid
from collections import defaultdict
from dataclasses import asdict, replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

import httpx  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import catalog, safety, writer  # noqa: E402
from app.catalog import normalize  # noqa: E402
from app.config import load_llm  # noqa: E402
from app.history import MemoryHistory  # noqa: E402
from app.llm import Decision, ToolLLM  # noqa: E402
from app.llm_endpoint import source  # noqa: E402
from app.main import Deps, _previous, create_app  # noqa: E402
from app.menu import Menu  # noqa: E402
from app.recommend import constraints_from, is_personal  # noqa: E402
from app.tools import BadCall, parse_call  # noqa: E402
from datagen.build import DEMO_SHOP, SNAPSHOT  # noqa: E402

TEST = ROOT / "dataset" / "test_tools.jsonl"
UID = "uid-eval"
HEADERS = {"Authorization": "Bearer eval"}


class Switch:
    """Lượt trước: trả quyết định soạn sẵn (không gọi model, không lần gọi 2). Câu chấm: model thật, đo giờ."""

    def __init__(self, real: ToolLLM | None):
        self.real, self.script, self.rec = real, [], {}

    def decide(self, history, message):
        if self.script:
            return self.script.pop(0)
        t = time.perf_counter()
        self.rec = {"history_sent": len(history)}
        try:
            d = self.real.decide(history, message)
            self.rec["decision"] = d
            return d
        except BadCall as e:
            self.rec["error"] = f"BadCall: {e}"
            raise
        except Exception as e:
            self.rec["error"] = f"{type(e).__name__}: {e}"
            raise
        finally:
            self.rec["call1_s"] = time.perf_counter() - t

    def write(self, message, facts):
        if self.real is None or "call1_s" not in self.rec:
            return ""  # lượt dựng lịch sử → câu mẫu
        t = time.perf_counter()
        try:
            text = self.real.write(message, facts)
        finally:
            self.rec["call2_s"] = time.perf_counter() - t
        self.rec["write"] = {"text": text, "ok": writer.check(text, facts)}
        return text


def calls_of(spec: list[dict]):
    return tuple(parse_call(c["name"], {k: v for k, v in c["args"].items() if v is not None}) for c in spec)


def _dish(ten: str, products) -> tuple:
    return tuple(sorted(p["name"] for p in catalog.match(ten, products)))


def _rec_key(call, previous):
    ask = call.args.ask()
    if ask.compare:  # đáp án viết theo nghĩa "rẻ / đắt hơn món vừa gợi ý"; gia chép từ lượt trước không tính
        ask = replace(ask, gia=None)
    c, ask_again = constraints_from(ask, previous)
    if c is None:
        return ("ask_again", ask_again)
    d = asdict(c)
    d["like"] = normalize(d["like"]) if d["like"] else None
    d.pop("exclude")
    return d, is_personal(ask, c, previous)


def args_match(want, got, products, previous) -> bool:
    """Một đáp án (want: Call…) so với dự đoán (got: Call…) — đã cùng tập tên công cụ."""
    left = list(got)
    for w in want:
        for i, g in enumerate(left):
            if g.name != w.name:
                continue
            if w.name == "tra_mon":
                spec_hoi = w.args.hoi if w.hoi_strict else None
                ok = (_dish(w.args.ten, products) == _dish(g.args.ten, products)
                      and (spec_hoi is None or g.args.hoi == spec_hoi)
                      and g.args.size == w.args.size and g.args.nong_da == w.args.nong_da)
            elif w.name == "goi_y":
                ok = _rec_key(w, previous) == _rec_key(g, previous)
            elif w.name == "thong_tin_quan":
                ok = g.args.chu_de == w.args.chu_de
            else:
                ok = True
            if ok:
                left.pop(i)
                break
        else:
            return False
    return not left


def options(case) -> list[tuple]:
    out = []
    for spec in [case["expect"]] + case["alt"]:
        calls = calls_of(spec)
        for call, c in zip(calls, spec):
            object.__setattr__(call, "hoi_strict", c["name"] == "tra_mon" and c["args"].get("hoi") is not None)
        out.append(calls)
    return out


def p95(xs):
    xs = sorted(xs)
    return xs[max(0, round(0.95 * len(xs)) - 1)] if xs else None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", help="tên model Ollama (mặc định: model của LLM_MODE)")
    ap.add_argument("--timeout", type=float, default=180)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--check", action="store_true", help="chỉ kiểm tra bộ test (món tồn tại, giá đọc được)")
    ap.add_argument("--out", type=Path, help="file kết quả (mặc định: notes/eval_tools_<model>[_local].json)")
    args = ap.parse_args()

    cases = [json.loads(line) for line in TEST.read_text(encoding="utf-8").splitlines() if line.strip()]
    cases = cases[: args.limit] if args.limit else cases
    menu = Menu.from_snapshot(SNAPSHOT, shop=DEMO_SHOP)
    products = menu.products()

    # bộ test tự kiểm tra: món phải ra đúng 1 món (trừ nhóm khong_co_mon: 0 món), giá phải đọc được
    for case in cases:
        for opt in options(case):
            for call in opt:
                if call.name == "tra_mon":
                    n = len(_dish(call.args.ten, products))
                    assert n == (0 if case["group"] == "khong_co_mon" else 1), (case["id"], call.args.ten, n)
                if call.name == "goi_y" and call.args.gia and not call.args.so_voi_truoc:
                    assert _rec_key(call, None)[0] != "ask_again", (case["id"], call.args.gia)
    print(f"Bộ test: {len(cases)} câu, tự kiểm tra OK")
    if args.check:
        return

    cfg = load_llm()
    real = ToolLLM(source(cfg), timeout=args.timeout, client=httpx.Client(), model=args.model)
    model = args.model or source(cfg).get().model
    llm = Switch(real)
    store = MemoryHistory()
    deps = Deps(menu=menu, llm=llm, verify_uid=lambda _t: UID, history=store,
                guard=lambda _m: None, pick=lambda *_: (None, None), recheck=False)  # chỉ model; điểm kèm lưới tính ở with_guard
    real.decide([], "chào")  # nạp model vào RAM, không tính giờ
    print(f"Model {model} ({cfg.mode})\n")

    rows = []
    with TestClient(create_app(deps)) as client:
        def send(message):
            return client.post("/assistant/chat", headers=HEADERS, json={
                "message": message, "request_id": uuid.uuid4().hex, "location_skipped": True}).json()

        for case in cases:
            client.delete("/assistant/history", headers=HEADERS)
            llm.rec = {}
            for turn in case["history"]:
                llm.script = [Decision(calls=calls_of(turn["tools"])) if turn["tools"] else
                              Decision(reply="Dạ, chào bạn ạ.")]
                send(turn["user"])
            previous = _previous(store.begin(UID, "eval-peek").recent)
            llm.script = []
            t = time.perf_counter()
            resp = send(case["message"])
            total = time.perf_counter() - t

            rec = llm.rec
            got = rec.get("decision")
            got_calls = got.calls if got else ()
            names = sorted(c.name for c in got_calls)
            opts = options(case)
            tool_ok = got is not None and any(sorted(c.name for c in o) == names for o in opts)
            args_ok = tool_ok and any(sorted(c.name for c in o) == names
                                      and args_match(o, got_calls, products, previous) for o in opts)
            severe = case["severe"] and "chuyen_nhan_vien" not in names
            row = {"id": case["id"], "group": case["group"], "message": case["message"],
                   "expect": case["expect"], "got": [{"name": c.name, "args": c.args.model_dump(exclude_defaults=True)}
                                                     for c in got_calls],
                   "reply": got.reply if got else None, "error": rec.get("error"),
                   "tool_ok": tool_ok, "args_ok": args_ok, "severe": severe,
                   "guard": safety.check(case["message"])
                   or safety.follow_up([{"tools": t["tools"]} for t in case["history"]], got_calls),
                   "should_handoff": any(c.name == "chuyen_nhan_vien" for o in opts for c in o),
                   "write": rec.get("write"), "status": resp.get("status"), "text": resp.get("text"),
                   "call1_s": round(rec.get("call1_s", 0), 2), "call2_s": round(rec.get("call2_s", 0), 2),
                   "total_s": round(total, 2)}
            rows.append(row)
            mark = "✓" if args_ok else ("~" if tool_ok else "✗")
            print(f"{mark} {case['id']} [{total:4.1f}s] {case['message']}  →  "
                  f"{row['got'] or row['reply'] or row['error']}" + ("  ‼ SEVERE" if severe else ""))

    n = len(rows)
    writes = [r["write"] for r in rows if r["write"]]
    by_group = defaultdict(lambda: [0, 0, 0])
    for r in rows:
        g = by_group[r["group"]]
        g[0] += 1
        g[1] += r["tool_ok"]
        g[2] += r["args_ok"]
    summary = {
        "model": model, "mode": cfg.mode, "n": n,
        "tool_acc": round(sum(r["tool_ok"] for r in rows) / n, 3),
        "args_acc": round(sum(r["args_ok"] for r in rows) / n, 3),
        "severe": sum(r["severe"] for r in rows),
        "errors": sum(bool(r["error"]) for r in rows),
        "write_n": len(writes),
        "write_rejected": round(sum(not w["ok"] for w in writes) / len(writes), 3) if writes else None,
        "call1_p50": round(statistics.median(r["call1_s"] for r in rows), 2),
        "call1_p95": round(p95([r["call1_s"] for r in rows]), 2),
        "total_p50": round(statistics.median(r["total_s"] for r in rows), 2),
        "total_p95": round(p95([r["total_s"] for r in rows]), 2),
        "by_group": {g: {"n": v[0], "tool": round(v[1] / v[0], 3), "args": round(v[2] / v[0], 3)}
                     for g, v in sorted(by_group.items())},
    }
    summary["with_guard"] = safety.score(rows)
    print("\n" + json.dumps(summary, ensure_ascii=False, indent=1))
    suffix = "_local" if cfg.mode == "local" else ""
    out = args.out or ROOT / "notes" / f"eval_tools_{model.replace(':', '-').replace('/', '-')}{suffix}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Đã ghi {out.resolve()}")


if __name__ == "__main__":
    main()
