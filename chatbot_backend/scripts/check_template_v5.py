"""So chuỗi train của dataset v5 (datagen/render_v5.py) với chuỗi Ollama THẬT dựng lúc chạy — phải giống từng ký tự.

Ollama dựng prompt bằng khuôn chat của model (GGUF) qua `_debug_render_only` (không chạy model). Lệch khuôn giữa lúc
train và lúc chạy làm model fine-tune trả lời sai mà không báo lỗi → chạy script này:
  - trước khi train, với model gốc (khuôn sẽ được nhúng lại vào GGUF fine-tune);
  - sau khi `ollama create meow-tools`, với --model meow-tools (GGUF fine-tune phải mang đúng khuôn đó).

    .venv\\Scripts\\python.exe scripts\\check_template_v5.py
    .venv\\Scripts\\python.exe scripts\\check_template_v5.py --model meow-tools --per-group 5
Cần Ollama đang chạy (mặc định http://127.0.0.1:11434). Thoát mã 1 nếu có mẫu lệch.
"""

import argparse
import difflib
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

import httpx  # noqa: E402

from datagen.render_v5 import split  # noqa: E402


def ollama_render(url: str, model: str, messages: list[dict], tools: list[dict] | None) -> str:
    body = {"model": model, "stream": False, "messages": messages, "_debug_render_only": True}
    if tools:
        body["tools"] = tools
    r = httpx.post(f"{url}/api/chat", json=body, timeout=120)
    r.raise_for_status()
    return r.json()["_debug_info"]["rendered_template"]


def first_diff(a: str, b: str) -> str:
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op != "equal":
            return f"{op}: ollama={a[max(0, i1 - 40):i2 + 40]!r}\n          train ={b[max(0, j1 - 40):j2 + 40]!r}"
    return ""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3:4b-instruct-2507-q4_K_M")
    ap.add_argument("--url", default="http://127.0.0.1:11434")
    ap.add_argument("--per-group", type=int, default=3, help="số mẫu mỗi nhóm, mỗi tập (train, val)")
    ap.add_argument("--dataset", choices=("v5", "v6", "v7"), help="mặc định: v7 cho meow-tools-v3, v6 cho meow-tools-v2, còn lại v5")
    args = ap.parse_args()
    data = ROOT / "dataset" / (args.dataset or {"meow-tools-v2": "v6", "meow-tools-v3": "v7"}.get(args.model.split(":")[0], "v5"))

    tools = json.loads((data / "tools.json").read_text(encoding="utf-8"))
    rng = random.Random(0)
    picked = []
    for split_name in ("train", "val"):
        by_group = defaultdict(list)
        for line in (data / f"{split_name}.jsonl").read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            by_group[row["group"]].append(row)
        for rows in by_group.values():
            picked += rng.sample(rows, min(args.per_group, len(rows)))

    bad = 0
    for row in picked:
        t = tools if row["kind"] == "call" else None
        prompt, completion = split(row["messages"], t)
        got = ollama_render(args.url, args.model, row["messages"][:-1], t)
        if got != prompt:
            bad += 1
            print(f"✗ {row['id']} [{row['group']}]\n   {first_diff(got, prompt)}")
    print(f"{len(picked) - bad}/{len(picked)} mẫu khớp từng ký tự với khuôn Ollama của {args.model}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
