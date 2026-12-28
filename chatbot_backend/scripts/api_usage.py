"""Cộng số lần gọi API, token, lỗi theo ngày và ước tính tiền (đọc logs/api_usage.jsonl, không gọi mạng).

    .venv\\Scripts\\python.exe scripts\\api_usage.py [--vao 0.30 --ra 2.50 --ty-gia 26000]
Giá mặc định là gói trả phí của gemini-3.5-flash-lite (USD / 1 triệu token, xem lại trang giá trước khi tin); gói miễn phí thì bằng 0.
"""

import argparse
import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.api_llm import USAGE_PATH  # noqa: E402


def summary(lines: list[str], price_in: float, price_out: float, rate: float) -> list[str]:
    days = defaultdict(list)
    for row in map(json.loads, lines):
        days[row["gio"][:10], row["model"]].append(row)
    out = []
    for (day, model), rows in sorted(days.items()):
        tokens_in, tokens_out = (sum(r.get(k, 0) for r in rows) for k in ("token_vao", "token_ra"))  # sai khuôn vẫn tính tiền
        money = (tokens_in * price_in + tokens_out * price_out) / 1e6 * rate
        errors = Counter(r["ket_qua"] for r in rows if r["ket_qua"] != "ok")
        out.append(f"{day} {model}: {len(rows)} lần gọi, giữa {statistics.median(r['giay'] for r in rows):.1f}s, "
                   f"token {tokens_in} vào / {tokens_out} ra, khoảng {money:,.0f}đ, lỗi: {dict(errors) or 'không'}")
    return out


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--vao", type=float, default=0.30)
    ap.add_argument("--ra", type=float, default=2.50)
    ap.add_argument("--ty-gia", type=float, default=26000)
    a = ap.parse_args()
    print("\n".join(summary(USAGE_PATH.read_text(encoding="utf-8").splitlines(), a.vao, a.ra, a.ty_gia)) if USAGE_PATH.is_file()
          else f"Chưa có {USAGE_PATH} (chưa chạy LLM_MODE=api lần nào)")
