"""Chấm model (Ollama — Kaggle hoặc máy local theo LLM_MODE trong .env) trên val/test.

    .venv\\Scripts\\python.exe scripts\\eval.py --split val              # không ép schema
    .venv\\Scripts\\python.exe scripts\\eval.py --split val --format     # ép JSON schema như lúc chạy thật
    .venv\\Scripts\\python.exe scripts\\eval.py --split val --limit 20   # thử nhanh

Chỉ số (trên mỗi câu):
- json_ok    : đầu ra parse được JSON
- schema_ok  : JSON đúng schema Intent (không trường lạ, giá trị hợp lệ)
- action_ok  : đúng action
- exact      : sau checked(), khớp nhãn TỪNG trường (query phải chép đúng chữ)
- same_reply : câu trả lời backend dựng ra GIỐNG HỆT câu từ nhãn (thước đo cuối cùng khách thấy;
               chấp nhận "flan" thay cho "Cacao dầm flan" nếu cùng ra một món)
- rec_fields : (chỉ câu nhãn recommend) đúng action VÀ đúng mọi điều kiện lọc; số tiền so theo GIÁ TRỊ
               backend đọc ra ("30k" = "30 nghìn"), sở thích so sau chuẩn hóa. Ngưỡng bộ gợi ý: action ≥ 90%,
               rec_fields ≥ 85%:  scripts\\eval.py --split test_recommend
Kết quả + từng câu sai lưu vào notes/eval_<model>_<split>[_format|_json][_local].json (đuôi _local khi
LLM_MODE=local → không ghi đè kết quả Kaggle, so được hai nơi). Token không bao giờ được in.
"""

import argparse
import json
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import httpx
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import answers  # noqa: E402
from app.llm import INTENT_SCHEMA  # noqa: E402
from app.config import load_llm  # noqa: E402
from app.llm_endpoint import EndpointFile, source  # noqa: E402
from app.catalog import normalize  # noqa: E402
from app.menu import Menu  # noqa: E402
from app.recommend import parse_budget  # noqa: E402
from app.schemas import Intent, checked  # noqa: E402
from datagen.build import DEMO_SHOP, SNAPSHOT  # noqa: E402
from datagen.check import parse_user  # noqa: E402

METRICS = ["json_ok", "schema_ok", "action_ok", "exact", "same_reply"]
REC_FIELDS = ("size", "temp", "budget_op", "no_coffee", "cheaper", "popular")


def rec_fields_ok(pred: dict | None, want: dict) -> bool:
    """Điều kiện gợi ý giống nhau về Ý NGHĨA (backend sẽ lọc y hệt)."""
    if not pred or pred.get("action") != "recommend":
        return False
    if any(pred.get(k) != want.get(k) for k in REC_FIELDS):
        return False
    if parse_budget(pred.get("budget_text")) != parse_budget(want.get("budget_text")):
        return False
    return normalize(pred.get("like") or "") == normalize(want.get("like") or "")


def score(raw: str, expected: dict, menu: Menu) -> tuple[dict, dict | None]:
    flags = dict.fromkeys(METRICS, False)
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip())  # model gốc hay bọc ```json
    try:
        obj = json.loads(text)
        flags["json_ok"] = isinstance(obj, dict)
    except ValueError:
        return flags, None
    if not flags["json_ok"]:
        return flags, None
    try:
        intent = Intent.model_validate({k: v for k, v in obj.items() if v is not None})
    except ValidationError:
        flags["action_ok"] = obj.get("action") == expected["action"]
        return flags, obj
    flags["schema_ok"] = True
    pred = checked(intent)
    want = checked(Intent(**expected))
    flags["action_ok"] = pred.action == want.action
    flags["exact"] = pred.model_dump(exclude_none=True) == want.model_dump(exclude_none=True)
    flags["same_reply"] = answers.answer(pred, menu) == answers.answer(want, menu)
    return flags, pred.model_dump(exclude_none=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="val", choices=["val", "test", "test_recommend", "train"])
    ap.add_argument("--format", nargs="?", const="schema", choices=["schema", "json"],
                    help="ép đầu ra: schema = JSON schema đầy đủ; json = chỉ ép JSON hợp lệ")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--model", help="ghi đè tên model (kaggle_llm.json hoặc LOCAL_LLM_MODEL)")
    ap.add_argument("--endpoint", type=Path,
                    help="file JSON {url, token, model} của Kaggle — bỏ qua LLM_MODE trong .env")
    args = ap.parse_args()

    rows = [json.loads(line) for line in
            (ROOT / "dataset" / f"{args.split}.jsonl").read_text(encoding="utf-8").splitlines()]
    if args.limit:
        rows = rows[:args.limit]
    llm_cfg = load_llm()
    local = args.endpoint is None and llm_cfg.mode == "local"
    ep = (EndpointFile(args.endpoint) if args.endpoint else source(llm_cfg)).get()
    model = args.model or ep.model
    menu = Menu.from_snapshot(SNAPSHOT, shop=DEMO_SHOP)
    client = httpx.Client(timeout=120)

    totals, by_action, details, latencies = Counter(), defaultdict(Counter), [], []
    print(f"Chấm {len(rows)} câu {args.split} — model {model} ({'local' if local else 'kaggle'}) "
          f"— format={args.format or 'không'}")
    for i, row in enumerate(rows, 1):
        expected = json.loads(row["completion"][0]["content"])
        body = {"model": model, "stream": False, "keep_alive": -1,
                "options": {"temperature": 0, "num_predict": 128},
                "messages": row["prompt"]}
        if args.format:
            body["format"] = INTENT_SCHEMA if args.format == "schema" else "json"
        for attempt in range(3):
            try:
                t = time.perf_counter()
                r = client.post(f"{ep.url}/api/chat", headers=ep.headers(), json=body)
                r.raise_for_status()
                latencies.append(time.perf_counter() - t)
                raw = r.json()["message"]["content"]
                break
            except (httpx.HTTPError, KeyError, ValueError) as e:
                if attempt == 2:
                    sys.exit(f"Gọi model lỗi ở câu {i}: {type(e).__name__} {e}")
                time.sleep(3)
        flags, pred = score(raw, expected, menu)
        if expected["action"] == "recommend":
            totals["rec_n"] += 1
            totals["rec_fields"] += rec_fields_ok(pred, checked(Intent(**expected)).model_dump(
                exclude_none=True))
        totals.update({k: int(v) for k, v in flags.items()})
        by_action[expected["action"]].update({"n": 1, **{k: int(v) for k, v in flags.items()}})
        if not flags["exact"]:
            _, message = parse_user(row["prompt"][1]["content"])
            details.append({"message": message, "expected": expected, "pred": pred,
                            "raw": raw[:300], **flags})
        if i % 20 == 0 or i == len(rows):
            print(f"  {i}/{len(rows)}  exact {totals['exact'] / i:.1%}  "
                  f"same_reply {totals['same_reply'] / i:.1%}")

    n = len(rows)
    lat = sorted(latencies)
    summary = {
        "model": model, "where": "local" if local else "kaggle", "split": args.split,
        "format": args.format, "n": n,
        "date": time.strftime("%Y-%m-%d %H:%M"),
        **{k: round(totals[k] / n, 4) for k in METRICS},
        "rec_fields": (round(totals["rec_fields"] / totals["rec_n"], 4) if totals["rec_n"]
                       else None),
        "latency_s": {"p50": round(lat[n // 2], 3), "p95": round(lat[int(n * 0.95) - 1], 3)},
        "by_action": {a: {"n": c["n"], **{k: round(c[k] / c["n"], 3) for k in METRICS}}
                      for a, c in sorted(by_action.items())},
    }
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "-", model)
    out = ROOT / "notes" / f"eval_{safe}_{args.split}{'_format' if args.format == 'schema' else '_json' if args.format else ''}{'_local' if local else ''}.json"
    out.write_text(json.dumps({"summary": summary, "errors": details}, ensure_ascii=False,
                              indent=1) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    print(f"→ {out.relative_to(ROOT)} ({len(details)} câu không khớp hoàn toàn)")


if __name__ == "__main__":
    main()
