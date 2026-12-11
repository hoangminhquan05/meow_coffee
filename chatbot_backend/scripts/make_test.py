"""Chuyển bảng câu hỏi test (dataset/test_draft.csv) thành dataset/test.jsonl.

Bộ test gợi ý món (giai đoạn 2) dùng cùng script:
    .venv\\Scripts\\python.exe scripts\\make_test.py --draft dataset\\test_recommend_draft.csv --out dataset\\test_recommend.jsonl

Bạn viết câu hỏi (cột "câu khách hỏi", và "câu trước" nếu hỏi nối tiếp); Claude gán nhãn
(2 cột nhãn, dạng JSON); bạn duyệt; rồi chạy:
    .venv\\Scripts\\python.exe scripts\\make_test.py
Câu trả lời của quán cho "câu trước" được dựng bằng backend thật (app/answers.py, menu chụp)
→ lịch sử giống hệt lúc chạy. Dòng có stt bắt đầu bằng "VD" là ví dụ, bị bỏ qua.
"""

import argparse
import csv
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

from app import answers  # noqa: E402
from app.llm import SYSTEM_PROMPT, user_prompt  # noqa: E402
from app.menu import Menu  # noqa: E402
from app.recommend import ask_from_intent, recommend  # noqa: E402
from app.schemas import Intent  # noqa: E402
from datagen.build import DEMO_SHOP, SNAPSHOT  # noqa: E402
from datagen.check import check_row  # noqa: E402

DRAFT = ROOT / "dataset" / "test_draft.csv"
OUT = ROOT / "dataset" / "test.jsonl"


def reply(intent: Intent, menu: Menu) -> str:
    """Câu quán trả lời "câu trước". Gợi ý món: khách mới, không có thời tiết → cố định, tái lập được."""
    if intent.action == "recommend":
        return recommend(menu.products(), ask_from_intent(intent)).text
    return answers.answer(intent, menu)[1]


def build(draft: pathlib.Path, group: str = "test") -> tuple[list[dict], list[str]]:
    menu = Menu.from_snapshot(SNAPSHOT, shop=DEMO_SHOP)
    rows, errors = [], []
    with draft.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        next(reader)  # tiêu đề
        for line, cells in enumerate(reader, 2):
            cells = (cells + [""] * 6)[:6]
            no, prev, message, prev_label, label = (c.strip() for c in cells[:5])
            if not message or no.upper().startswith("VD"):
                continue
            try:
                intent = Intent.model_validate_json(label)
                history = []
                if prev:
                    prev_intent = Intent.model_validate_json(prev_label)
                    history = [{"user": prev, "assistant": reply(prev_intent, menu)}]
            except ValueError as e:
                errors.append(f"dòng {line} (stt {no}): nhãn trống hoặc sai JSON — {e}")
                continue
            row = {
                "prompt": [{"role": "system", "content": SYSTEM_PROMPT},
                           {"role": "user", "content": user_prompt(history, message)}],
                "completion": [{"role": "assistant",
                                "content": intent.model_dump_json(exclude_none=True)}],
                "meta": {"group": group, "template": f"stt {no}", "turns": len(history) + 1},
            }
            errors += [f"dòng {line} (stt {no}): {e}" for e in check_row(row)]
            rows.append(row)
    return rows, errors


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--draft", type=pathlib.Path, default=DRAFT)
    ap.add_argument("--out", type=pathlib.Path, default=OUT)
    args = ap.parse_args()
    out = args.out.resolve()
    rows, errors = build(args.draft, out.stem)
    for e in errors:
        print(f"[LỖI] {e}")
    if errors:
        print(f"[STOP] {len(errors)} lỗi — chưa ghi file")
        return 1
    if not rows:
        print("[STOP] Bảng chưa có câu hỏi nào (ngoài dòng VD) — chưa ghi file")
        return 1
    with out.open("w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"[OK] {len(rows)} câu → {out.relative_to(ROOT)}. Chạy tiếp scripts\\check_dataset.py "
          "để kiểm tra trùng với train/val.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
