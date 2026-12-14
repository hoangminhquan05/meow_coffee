"""Kiểm tra dataset v5 (train VÀ val) trước khi train. Lỗi → in ra và thoát mã 1.

(a) kind="call":  system đúng SYSTEM_PROMPT; lời gọi công cụ (lịch sử + đáp án) qua tools.parse_call; câu trả lời
    tự viết qua tools.safe_reply; tra_mon_khong_co không khớp món thật; tra_mon thường khớp món (chỉ báo tỉ lệ:
    tên gõ sai có thể không khớp, nhãn vẫn đúng vì nhãn = chép chữ khách); gia đọc được bằng parse_price_range.
(b) kind="write": system đúng WRITE_PROMPT; câu đáp án qua writer.check() với đúng dữ kiện trong tin user.
Cả hai: câu khách (lượt cuối) KHÔNG trùng / gần trùng câu nào của bộ test khóa (dataset/test_tools.jsonl).
*_sft.jsonl (cho notebook): đúng prompt/completion dựng lại từ train/val; completion gọi công cụ đọc lại bằng
    llm.decision_from (như khi Ollama không tách thẻ) ra ĐÚNG các lời gọi trong đáp án.

    .venv\\Scripts\\python.exe -m datagen.check_v5            # kiểm tra dataset/v5
"""

import json
import re
import sys
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path

from app import tools, writer
from app.catalog import match, normalize
from app.llm import decision_from
from app.menu import Menu
from app.recommend import is_cheap, parse_price_range

from .build import DEMO_SHOP, SNAPSHOT
from .render_v5 import split

ROOT = Path(__file__).resolve().parents[1]
TEST = ROOT / "dataset" / "test_tools.jsonl"
DATA = ROOT / "dataset" / "v5"
NEAR = 0.85  # tỉ lệ giống nhau (sau khi bỏ dấu, dấu câu) từ mức này trở lên = gần trùng


def _norm(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", normalize(text)).split())


def test_messages(path: Path = TEST) -> list[str]:
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            case = json.loads(line)
            out += [case["message"]] + [t["user"] for t in case.get("history") or []]
    return out


def near_test(messages: list[str] | None = None, threshold: float = NEAR):
    """→ hàm near(câu) = True nếu câu trùng / gần trùng một câu của bộ test khóa."""
    tests = sorted({_norm(m) for m in (messages if messages is not None else test_messages())})
    exact = set(tests)

    def near(text: str) -> bool:
        t = _norm(text)
        if t in exact:
            return True
        for m in tests:
            sm = SequenceMatcher(None, t, m)
            if sm.real_quick_ratio() >= threshold and sm.quick_ratio() >= threshold and sm.ratio() >= threshold:
                return True
        return False
    return near


def _facts(user: str) -> dict:
    return json.loads(user.split("\nDữ liệu: ", 1)[1])


def check_row(row: dict, products: list[dict], near, system: str = tools.SYSTEM_PROMPT) -> list[str]:
    errs = []
    msgs = row["messages"]
    if msgs[-1]["role"] != "assistant":
        return ["mẫu không kết thúc bằng assistant"]
    if row["kind"] == "write":
        if msgs[0]["content"] != writer.WRITE_PROMPT:
            errs.append("system khác WRITE_PROMPT")
        facts = _facts(msgs[1]["content"])
        if not writer.check(msgs[-1]["content"], facts):
            errs.append(f"câu viết không qua writer.check: {msgs[-1]['content']!r}")
        message = msgs[1]["content"].split("\n", 1)[0].removeprefix("Khách hỏi: ")
        if near(message):
            errs.append(f"gần trùng bộ test: {message!r}")
        return errs

    if msgs[0] != {"role": "system", "content": system}:
        errs.append("system khác SYSTEM_PROMPT")
    if msgs[-2]["role"] != "user":
        errs.append("lượt cuối không phải user")
    for m in msgs[1:]:
        for tc in m.get("tool_calls") or []:
            fn = tc["function"]
            try:
                call = tools.parse_call(fn["name"], fn["arguments"])
            except tools.BadCall as e:
                errs.append(f"lời gọi hỏng {fn}: {e}")
                continue
            if call.name == "goi_y" and call.args.gia and parse_price_range(call.args.gia) is None and not is_cheap(call.args.gia):
                errs.append(f"gia không đọc được: {call.args.gia!r}")
    target = msgs[-1]
    if target.get("tool_calls"):
        names = [tc["function"]["name"] for tc in target["tool_calls"]]
        if row["group"] == "tra_mon_khong_co":
            ten = target["tool_calls"][0]["function"]["arguments"]["ten"]
            if match(ten, products):
                errs.append(f"món 'không có' lại khớp món thật: {ten!r}")
        if row["group"] == "chuyen_nhan_vien" and names != ["chuyen_nhan_vien"]:
            errs.append(f"chuyển nhân viên kèm công cụ khác: {names}")
    else:
        status, _ = tools.safe_reply(target["content"])
        if status != "reply":
            errs.append(f"câu tự trả lời không qua safe_reply: {target['content']!r}")
    if near(msgs[-2]["content"]):
        errs.append(f"gần trùng bộ test: {msgs[-2]['content']!r}")
    return errs


def load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def check_split(rows: list[dict], products, near, system: str = tools.SYSTEM_PROMPT) -> list[str]:
    errs = []
    for row in rows:
        errs += [f"{row.get('id')} [{row['group']}] {e}" for e in check_row(row, products, near, system)]
    return errs


def check_sft(rows: list[dict], sft: list[dict], tool_list: list[dict] = tools.TOOLS) -> list[str]:
    """Bản notebook khớp bản gốc; completion gọi công cụ đọc lại ra đúng lời gọi."""
    if len(rows) != len(sft):
        return [f"số dòng *_sft ({len(sft)}) khác bản gốc ({len(rows)})"]
    errs = []
    for row, s in zip(rows, sft):
        prompt, completion = split(row["messages"], tool_list if row["kind"] == "call" else None)
        if (s["id"], s["prompt"], s["completion"]) != (row["id"], prompt, completion.removesuffix("\n")):
            errs.append(f"{row['id']} *_sft lệch bản gốc")
            continue
        if not s["completion"].endswith("<|im_end|>") or "<think>" in s["completion"]:
            errs.append(f"{row['id']} completion không kết thúc bằng <|im_end|> hoặc có <think>")
        want = row["messages"][-1].get("tool_calls")
        if want:
            got = decision_from({"content": s["completion"].removesuffix("<|im_end|>")})
            if [(c.name, c.args) for c in got.calls] != [
                    (c.name, c.args) for c in (tools.parse_call(t["function"]["name"], t["function"]["arguments"])
                                               for t in want)]:
                errs.append(f"{row['id']} completion đọc lại ra lời gọi khác đáp án")
    return errs


def stats(rows: list[dict], products) -> dict:
    calls = [r for r in rows if r["kind"] == "call"]
    finals = [r["messages"][-2]["content"] for r in calls]
    no_marks = sum(normalize(m) == m.lower() and any(c.isalpha() for c in m) for m in finals)
    with_history = sum(len(r["messages"]) > 3 for r in calls)
    tra = [tc["function"]["arguments"]["ten"] for r in calls if r["group"] in ("tra_mon", "tra_mon_2")
           for tc in r["messages"][-1].get("tool_calls") or []]
    unmatched = sum(not match(t, products) for t in tra)
    return {"n": len(rows), "call": len(calls), "write": len(rows) - len(calls),
            "câu không dấu": f"{no_marks / max(len(calls), 1):.0%}",
            "có lịch sử": f"{with_history / max(len(calls), 1):.0%}",
            "tên món gõ không khớp món": f"{unmatched}/{len(tra)}",
            "nhóm": dict(sorted(Counter(r["group"] for r in rows).items()))}


def report(data: Path = DATA) -> None:
    products = Menu.from_snapshot(SNAPSHOT, shop=DEMO_SHOP).products()
    near = near_test()
    errs, splits = [], {}
    for split_name in ("train", "val"):
        rows = load(data / f"{split_name}.jsonl")
        splits[split_name] = rows
        errs += check_split(rows, products, near)
        errs += check_sft(rows, load(data / f"{split_name}_sft.jsonl"))
        print(f"{split_name}: {json.dumps(stats(rows, products), ensure_ascii=False)}")
    train_users = {r["messages"][-2]["content"] for r in splits["train"] if r["kind"] == "call"}
    overlap = sum(r["messages"][-2]["content"] in train_users for r in splits["val"] if r["kind"] == "call")
    print(f"val: {overlap} câu khách (lượt cuối) trùng chữ với train (lịch sử khác nhau)")
    if errs:
        print(f"\n{len(errs)} lỗi:")
        for e in errs[:50]:
            print("  " + e)
        sys.exit(1)
    print("OK: train + val qua kiểm tra")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    report()
