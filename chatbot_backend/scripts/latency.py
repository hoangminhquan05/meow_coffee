"""Đo độ trễ lần gọi A đúng client của app, ở nơi LLM_MODE trong .env chọn:
kaggle (máy Windows → Cloudflare → Kaggle → Ollama) hoặc local (Ollama trên máy này).

    .venv\\Scripts\\python.exe scripts\\latency.py [--n 50]

Nửa số lượt là câu đơn (lịch sử rỗng), nửa còn lại kèm đủ 6 cặp lịch sử. Kết quả p50/p95/max
lưu vào notes/latency_<model>[_local].json. Token không bao giờ được in.
"""

import argparse
import json
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.llm import OllamaLLM  # noqa: E402
from app.config import load_llm  # noqa: E402
from app.llm_endpoint import describe, source  # noqa: E402

SINGLE = ["bạc xỉu size L bao nhiêu", "trà đào còn bán không", "cà phê muối có gì",
          "quán ở đâu", "atiso nóng giá sao", "matcha latte mấy size", "hi shop",
          "trà gừng có đá không", "đơn của mình tới đâu rồi", "cacao kem sữa size M nhiêu"]
HISTORY = [
    {"user": "bạc xỉu giá sao", "assistant": "Dạ, Bạc Xỉu có giá: S 25.000đ, M 30.000đ, L 35.000đ ạ."},
    {"user": "có nóng không", "assistant": "Dạ, Bạc Xỉu có cả nóng và đá ạ."},
    {"user": "trà đào có gì", "assistant": "Dạ, Trà Đào Cam Sả gồm: Hồng trà, Siro đào, Đào ngâm, Sả, Cam ạ."},
    {"user": "còn bán không", "assistant": "Dạ, Trà Đào Cam Sả vẫn đang bán ạ."},
    {"user": "quán ở đâu", "assistant": "Dạ, quán ở 12 Đường Test, Quận 1 ạ."},
    {"user": "matcha latte mấy size", "assistant": "Dạ, Matcha Latte có các size: S, M, L ạ."},
]
FOLLOW = ["món đó size L bao nhiêu", "còn không shop", "uống nóng được không", "có những gì",
          "size S thì sao"]


def pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, round(q * (len(xs) - 1)))]


def summary(xs):
    return {"n": len(xs), "p50": round(pct(xs, .5), 3), "p95": round(pct(xs, .95), 3),
            "max": round(max(xs), 3), "mean": round(statistics.mean(xs), 3)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=50)
    args = ap.parse_args()
    cfg = load_llm()
    local = cfg.mode == "local"
    ep_file = source(cfg)
    model = ep_file.get().model
    print("Model:", describe(cfg))
    llm = OllamaLLM(ep_file, timeout=120)  # đo thời gian thật, không cắt ở LLM_TIMEOUT
    llm.intent([], "chào shop")  # làm nóng (không tính)

    times = {"single": [], "history6": []}
    for i in range(args.n):
        kind = "single" if i % 2 == 0 else "history6"
        hist, msg = ([], SINGLE[i // 2 % len(SINGLE)]) if kind == "single" else \
            (HISTORY, FOLLOW[i // 2 % len(FOLLOW)])
        t = time.perf_counter()
        llm.intent(hist, msg)
        times[kind].append(time.perf_counter() - t)
        print(f"\r{i + 1}/{args.n}", end="", flush=True)
    print()

    allt = times["single"] + times["history6"]
    out = {"model": model, "measured_at": datetime.now().isoformat(timespec="seconds"),
           "where": ("Ollama trên máy này (LLM_MODE=local)" if local else
                     "máy Windows → Cloudflare quick tunnel → Kaggle GPU T4 (Ollama)"),
           "llm_timeout_s": cfg.timeout,
           "single": summary(times["single"]), "history6": summary(times["history6"]),
           "all": summary(allt), "suggested_timeout_s": round(pct(allt, .95) * 1.5, 1)}
    print(json.dumps(out, ensure_ascii=False, indent=1))
    safe = "".join(c if c.isalnum() or c in "._-" else "-" for c in model)
    (ROOT / "notes" / f"latency_{safe}{'_local' if local else ''}.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
