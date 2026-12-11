"""Kiểm tra dataset bước 7 (không đụng Firebase):
    .venv\\Scripts\\python.exe scripts\\check_dataset.py
Báo lỗi từng dòng, trùng lặp giữa train/val/test, thống kê phân bố. Có lỗi → exit 1.
"""

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

from app.menu import Menu  # noqa: E402
from datagen.check import check_file, overlap, stats  # noqa: E402

DATA = ROOT / "dataset"


def main() -> int:
    products = Menu.from_snapshot(ROOT / "fixtures" / "menu_snapshot.json").products()
    splits, errors = {}, []
    for name in ("train", "val", "test", "test_recommend"):
        path = DATA / f"{name}.jsonl"
        if not path.exists():
            if name in ("train", "val"):
                errors.append(f"thiếu {path.name}")
            continue
        splits[name], errs = check_file(path)
        errors += errs
        dup = len(splits[name]) - len({r["prompt"][1]["content"] for r in splits[name]})
        if dup:
            errors.append(f"{name}: {dup} dòng trùng nhau")

    for a, b in (("train", "val"), ("train", "test"), ("val", "test"),
                 ("train", "test_recommend"), ("val", "test_recommend"), ("test", "test_recommend")):
        if a in splits and b in splits:
            same_prompt, same_msg = overlap(splits[a], splits[b])
            if same_prompt:
                errors.append(f"{a} và {b} trùng {same_prompt} prompt y hệt")
            print(f"[..] {a}↔{b}: {same_msg} câu hỏi giống nhau sau chuẩn hóa (khác lịch sử)")

    manifest = json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))
    for name in ("train", "val"):
        if name in splits and manifest["sizes"].get(name) != len(splits[name]):
            errors.append(f"manifest ghi {name}={manifest['sizes'].get(name)} "
                          f"nhưng file có {len(splits[name])}")

    for name, rows in splits.items():
        print(f"\n== {name}: {len(rows)} mẫu")
        for k, v in stats(rows, products).items():
            print(f"   {k:<24}{v:>5}  ({v / len(rows):.0%})")

    print()
    for e in errors[:50]:
        print(f"[LỖI] {e}")
    if len(errors) > 50:
        print(f"... và {len(errors) - 50} lỗi khác")
    print(f"[{'OK' if not errors else 'STOP'}] {len(errors)} lỗi")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
