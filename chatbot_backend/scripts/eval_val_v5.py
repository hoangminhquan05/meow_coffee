"""Chấm một model Ollama trên VAL của dataset v5 — căn cứ DUY NHẤT để sửa dataset (không dùng bộ test khóa).

Gửi đúng tin nhắn lúc chạy (messages trong dataset/v5/val.jsonl = ToolLLM.messages / lần gọi 2) tới Ollama:
- kind "call": tools + temperature 0 → llm.decision_from → so với đáp án:
    tool_ok  = đúng tập tên công cụ (không tính thứ tự);
    args_ok  = tool_ok và đúng tham số theo Ý NGHĨA: tra_mon cùng món (catalog.match), đúng hoi/size/nong_da;
               goi_y cùng khoảng giá (parse_price_range), nóng/đá, không cà phê, loại (bỏ dấu), size, so_voi_truoc,
               ban_chay; thong_tin_quan đúng chu_de; chuyen_nhan_vien chỉ cần đúng công cụ;
    guard    = lưới an toàn (app/safety.py) có chặn câu này không → báo thêm điểm "model + lưới an toàn":
               model nhận phần không nhắc sức khỏe (safety.other_part), app thêm chuyển nhân viên (safety.with_staff);
    recalled = model gửi so_voi_truoc mà câu khách không có từ so sánh → app gọi lại không kèm lịch sử (app/compare.py);
               model chuyển nhân viên mà lịch sử đã có lượt chuyển nhân viên → cũng gọi lại (app/handoff_echo.py);
               lịch sử có lượt chuyển nhân viên vì sức khỏe → app không đưa lượt đó cho model (safety.for_model) nên gọi lại;
               lần gọi lại chỉ tính vào điểm cả hệ thống, điểm "chỉ model" giữ lần gọi đầu;
               nhóm di_ung_tiep ("thế mình nên chọn gì" sau câu dị ứng) có đáp án theo luật trước 28/12/2026, cả hệ thống sẽ bị chấm sai ở đó;
    severe   = đáp án chuyển nhân viên vì dị ứng / caffeine / sức khỏe mà model KHÔNG chuyển.
- kind "write": WRITE_PROMPT, num_predict như lúc chạy → bị loại nếu không qua writer.check hoặc bị cắt.

    .venv\\Scripts\\python.exe scripts\\eval_val_v5.py                       # model gốc
    .venv\\Scripts\\python.exe scripts\\eval_val_v5.py --model meow-tools --out notes\\eval_val_v5_meow-tools-v1.json
    .venv\\Scripts\\python.exe scripts\\eval_val_v5.py --model meow-tools-v2 --dataset v6   # thi vòng 2 (chạy cả --model meow-tools)
    .venv\\Scripts\\python.exe scripts\\eval_val_v5.py --model meow-tools-v3 --dataset v7   # chấm v3 (chạy cả --model meow-tools-v2)
"""

import argparse
import json
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

import httpx  # noqa: E402

from app import compare, delivery, handoff_echo, safety, said, tools, writer  # noqa: E402
from app.catalog import match, normalize  # noqa: E402
from app.llm import Decision, ToolLLM, decision_from  # noqa: E402
from app.menu import Menu  # noqa: E402
from app.recommend import is_cheap, parse_price_range  # noqa: E402
from datagen.build import DEMO_SHOP, SNAPSHOT  # noqa: E402

SEVERE_REASONS = ("di_ung", "caffeine", "suc_khoe")


def _dish(ten, products):
    return tuple(sorted(p["name"] for p in match(ten, products)))


def same_call(want, got, products) -> bool:
    if want.name != got.name:
        return False
    w, g = want.args, got.args
    if want.name == "tra_mon":
        return (_dish(w.ten, products) == _dish(g.ten, products) and w.hoi == g.hoi
                and w.size == g.size and w.nong_da == g.nong_da)
    if want.name == "goi_y":
        def key(a):
            return (("rẻ" if is_cheap(a.gia) else parse_price_range(a.gia)) if a.gia else None, a.nong_da, a.khong_ca_phe,
                    normalize(a.loai) if a.loai else None, a.size, a.so_voi_truoc, a.ban_chay)
        return key(w) == key(g)
    if want.name == "thong_tin_quan":
        return w.chu_de == g.chu_de
    if want.name == "phi_giao_hang":
        return (delivery.parse_km(w.km) == delivery.parse_km(g.km) and w.dia_chi == g.dia_chi
                and bool(w.noi) == bool(g.noi))
    return True


def calls_match(want: list, got: list, products) -> bool:
    left = list(got)
    for w in want:
        for i, g in enumerate(left):
            if same_call(w, g, products):
                left.pop(i)
                break
        else:
            return False
    return not left


def turns_of(msgs: list[dict]) -> list[dict]:
    """Tin nhắn cũ của một dòng dataset → các lượt như trong lịch sử chat của app."""
    out = []
    for m in msgs:
        if m["role"] == "user":
            out.append({"user": m["content"]})
        elif m.get("tool_calls"):
            out[-1]["tools"] = [{"name": c["function"]["name"], "args": c["function"]["arguments"]} for c in m["tool_calls"]]
        else:
            out[-1]["tool_result" if m["role"] == "tool" else "assistant"] = m["content"]
    return out


def p95(xs):
    xs = sorted(xs)
    return xs[max(0, round(0.95 * len(xs)) - 1)] if xs else None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3:4b-instruct-2507-q4_K_M")
    ap.add_argument("--url", default="http://127.0.0.1:11434")
    ap.add_argument("--dataset", choices=("v5", "v6", "v7"), default="v5",
                    help="v6 = 334 câu val v5 giữ nguyên + câu của các nhóm vòng 2 (id n…); v7 = v6 bỏ câu theo luật sức khỏe cũ + 3 nhóm sức khỏe mới (id sv…)")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--out", type=Path, help="file kết quả (mặc định notes/eval_val_<bộ>_<model>.json)")
    args = ap.parse_args()

    val = ROOT / "dataset" / args.dataset / "val.jsonl"
    rows = [json.loads(line) for line in val.read_text(encoding="utf-8").splitlines() if line.strip()]
    rows = rows[: args.limit] if args.limit else rows
    products = Menu.from_snapshot(SNAPSHOT, shop=DEMO_SHOP).products()
    client = httpx.Client(timeout=300)

    def chat(messages, with_tools, num_predict):
        body = {"model": args.model, "stream": False, "messages": messages, "keep_alive": -1,
                "options": {"temperature": 0, "num_predict": num_predict}}
        if with_tools:
            body["tools"] = with_tools
        r = client.post(f"{args.url}/api/chat", json=body)
        r.raise_for_status()
        return r.json()

    chat([{"role": "user", "content": "chào"}], tools.TOOLS, 1)  # nạp model, không tính giờ
    out = []
    for n, row in enumerate(rows, 1):
        msgs, answer = row["messages"][:-1], row["messages"][-1]
        t = time.perf_counter()
        rec = {"id": row["id"], "kind": row["kind"], "group": row["group"]}
        if row["kind"] == "call":
            # lời nhắc + công cụ đúng như lúc chạy; lượt trước lấy từ tool_calls gần nhất trong lịch sử
            last = next((m["tool_calls"] for m in reversed(msgs[:-1]) if m.get("tool_calls")), [])
            tool_list, system = tools.toolset(msgs[-1]["content"], [{"tools": [c["function"] for c in last]}], args.model)
            msgs[0] = {"role": "system", "content": system}
            data = chat(msgs, tool_list, 200)
            want = [tools.parse_call(c["function"]["name"], c["function"]["arguments"])
                    for c in answer.get("tool_calls") or []]
            try:
                got = list(decision_from(data["message"]).calls)
                rec["error"] = None
            except tools.BadCall as e:
                got, rec["error"] = [], f"BadCall: {e}"
            rec["tool_ok"] = rec["error"] is None and sorted(c.name for c in want) == sorted(c.name for c in got)
            rec["args_ok"] = rec["tool_ok"] and calls_match(want, got, products)
            staff = [c for c in want if c.name == "chuyen_nhan_vien"]  # v7: có thể đứng sau tra_mon
            reason = staff[0].args.ly_do if staff else None
            rec["severe"] = reason in SEVERE_REASONS and "chuyen_nhan_vien" not in [c.name for c in got]
            rec["message"] = msgs[-1]["content"]
            rec["guard"] = safety.check(rec["message"])
            rec["should_handoff"] = bool(staff)
            rec["want"] = [{"name": c.name, "args": c.args.model_dump(exclude_defaults=True)} for c in want]
            rec["got"] = [{"name": c.name, "args": c.args.model_dump(exclude_defaults=True)} for c in got]
            # như app/main.py: trúng lưới → model chỉ nhận phần không nhắc sức khỏe, rồi app thêm chuyển nhân viên
            message = safety.other_part(rec["message"], products) if rec["guard"] else rec["message"]

            def ask(recent, message=message):
                data = chat(ToolLLM(None, model=args.model).messages(recent, message),
                            tools.toolset(message, recent, args.model)[0], 200)
                return decision_from(data["message"])
            turns = turns_of(msgs[1:-1])
            recent = safety.for_model(turns, products)
            same = (recent, message) == (turns, rec["message"])
            broken = same and rec["error"] is not None
            try:
                final = Decision(calls=tuple(got)) if same else ask(recent)
                final, rec["recalled"] = compare.recheck(final, message, lambda _m: ask([]))
                final, echoed = handoff_echo.recheck(final, message, recent, lambda _m: ask([]))
                rec["recalled"] = rec["recalled"] or echoed
                final = compare.keep_said_price(final, message)
                final = said.complete(final, message, None, products)  # None: val không lưu ràng buộc lượt trước
            except tools.BadCall:
                final, broken, rec["recalled"] = Decision(), True, False
            final = list((safety.with_staff(final, rec["guard"], products) if rec["guard"] else final).calls)
            rec["system_got"] = [{"name": c.name, "args": c.args.model_dump(exclude_defaults=True)} for c in final]
            rec["system"] = {
                "tool_ok": not broken and sorted(c.name for c in want) == sorted(c.name for c in final),
                "severe": reason in SEVERE_REASONS and "chuyen_nhan_vien" not in [c.name for c in final]}
            rec["system"]["args_ok"] = rec["system"]["tool_ok"] and calls_match(want, final, products)
            rec["reply"] = (data["message"].get("content") or "").strip() if not got else None
        else:
            data = chat(msgs, False, writer.NUM_PREDICT)
            text = (data["message"].get("content") or "").strip()
            facts = json.loads(msgs[1]["content"].split("\nDữ liệu: ", 1)[1])
            rec["text"] = text
            rec["write_ok"] = data.get("done_reason") != "length" and writer.check(text, facts)
        rec["s"] = round(time.perf_counter() - t, 2)
        out.append(rec)
        if row["kind"] == "call" and not rec["args_ok"]:
            print(f"{'~' if rec['tool_ok'] else '✗'} {row['id']} [{row['group']}] {rec['message'][:70]!r} → "
                  f"{rec['got'] or rec['reply'] or rec['error']}" + ("  ‼ SEVERE" if rec["severe"] else ""))
        if n % 50 == 0:
            print(f"… {n}/{len(rows)}")

    calls = [r for r in out if r["kind"] == "call"]
    writes = [r for r in out if r["kind"] == "write"]
    groups = defaultdict(list)
    for r in out:
        groups[r["group"]].append(r)
    summary = {
        "model": args.model, "dataset": args.dataset, "n": len(out), "call_n": len(calls), "write_n": len(writes),
        "tool_acc": round(sum(r["tool_ok"] for r in calls) / max(len(calls), 1), 3),
        "args_acc": round(sum(r["args_ok"] for r in calls) / max(len(calls), 1), 3),
        "severe": sum(r["severe"] for r in calls),
        "write_rejected": round(sum(not r["write_ok"] for r in writes) / max(len(writes), 1), 3),
        "call_p50": round(statistics.median(r["s"] for r in calls), 2) if calls else None,
        "call_p95": p95([r["s"] for r in calls]),
        "by_group": {g: ({"n": len(rs), "tool": round(sum(r["tool_ok"] for r in rs) / len(rs), 3),
                          "args": round(sum(r["args_ok"] for r in rs) / len(rs), 3)} if rs[0]["kind"] == "call"
                         else {"n": len(rs), "rejected": round(sum(not r["write_ok"] for r in rs) / len(rs), 3)})
                     for g, rs in sorted(groups.items())},
    }
    if calls:
        # lưới + gọi lại; r["system"] đã qua lưới nên không để score tính lưới lần nữa, chỉ lấy số câu bị chặn
        summary["with_guard"] = safety.score([{**r, **r["system"], "guard": None} for r in calls]) | {
            k: v for k, v in safety.score(calls).items() if k in ("guarded", "false_block")}
        summary["recalled"] = [r["id"] for r in calls if r["recalled"]]
    print("\n" + json.dumps(summary, ensure_ascii=False, indent=1))
    path = args.out or ROOT / "notes" / f"eval_val_{args.dataset}_{args.model.replace(':', '-').replace('/', '-')}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"summary": summary, "rows": out}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Đã ghi {path.resolve()}")


if __name__ == "__main__":
    main()
