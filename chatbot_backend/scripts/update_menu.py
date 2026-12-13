"""Điền mô tả, thành phần, vị cho các món trên Firestore từ data/menu_details.json.

    . .\\scripts\\env.ps1
    .venv\\Scripts\\python.exe scripts\\update_menu.py            # chạy thử: chỉ in chỗ sẽ đổi, KHÔNG ghi
    .venv\\Scripts\\python.exe scripts\\update_menu.py --apply    # ghi thật (chỉ khi chủ quán đồng ý)
    .venv\\Scripts\\python.exe scripts\\update_menu.py --restore D:\\...\\menu_backup_….json --apply

Đây là script DUY NHẤT của backend được ghi vào `products` (backend lúc chạy chỉ đọc). Chỉ ghi 3 trường
description / ingredients / tastes; không đụng tên, giá, ảnh, danh mục, nóng/đá, còn bán.
Trước khi ghi: lưu bản cũ ra file ngoài repo. Ghi cả loạt một lần: lỗi thì không món nào đổi.

Nội dung do AI soạn theo công thức phổ biến, CHƯA được người pha chế xác nhận.
"""

import argparse
import json
import pathlib
import sys
from datetime import datetime

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

from app.catalog import normalize  # noqa: E402

DETAILS = ROOT / "data" / "menu_details.json"
BACKUP_DIR = ROOT.parents[1] / "backups"  # ngoài repo
FIELDS = ("description", "ingredients", "tastes")
TASTES = ("sour", "sweet", "less_sweet", "bitter", "creamy", "light")  # giống ProductTaste của app
MAX_INGREDIENTS, MAX_INGREDIENT_LENGTH = 15, 40  # giống Product của app


def problems(details: list[dict], current: dict[str, dict]) -> list[str]:
    """Lỗi trong file dữ liệu so với menu đang có; [] = ghi được."""
    out = []
    ids = [d["id"] for d in details]
    if len(ids) != len(set(ids)):
        out.append("có món bị lặp")
    for d in details:
        name, now = d["name"], current.get(d["id"])
        if now is None:
            out.append(f"{name}: không còn trên menu")
            continue
        if now.get("name") != name:
            out.append(f"{name}: menu đang ghi tên khác ({now.get('name')})")
        if not d["description"].strip():
            out.append(f"{name}: thiếu mô tả")
        tastes, items = d["tastes"], d["ingredients"]
        if not set(tastes) <= set(TASTES) or tastes != [t for t in TASTES if t in tastes]:
            out.append(f"{name}: vị sai hoặc sai thứ tự {tastes}")
        if {"sweet", "less_sweet"} <= set(tastes):
            out.append(f"{name}: vừa ngọt vừa ít ngọt")
        if not 1 <= len(items) <= MAX_INGREDIENTS or any(not 1 <= len(i) <= MAX_INGREDIENT_LENGTH for i in items):
            out.append(f"{name}: số lượng hoặc độ dài thành phần không hợp lệ")
        lost = {normalize(str(i)) for i in now.get("ingredients") or []} - {normalize(i) for i in items}
        if lost:  # bỏ một thành phần đang ghi có thể làm khách hiểu nhầm món không có thứ đó
            out.append(f"{name}: làm mất thành phần đang có {sorted(lost)}")
    return out


def changes(details: list[dict], current: dict[str, dict]) -> dict[str, dict]:
    """{id: chỉ các trường khác với bản đang có}."""
    out = {}
    for d in details:
        diff = {k: d[k] for k in FIELDS if k in d and current[d["id"]].get(k) != d[k]}
        if diff:
            out[d["id"]] = diff
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="ghi thật lên Firestore")
    ap.add_argument("--restore", type=pathlib.Path, help="trả lại nội dung cũ từ file sao lưu")
    args = ap.parse_args()

    from google.cloud.firestore import DELETE_FIELD

    from app import config, firebase

    firebase.init(config.load())
    docs = {d.id: d for d in firebase.products().stream()}
    current = {i: d.to_dict() or {} for i, d in docs.items()}

    if args.restore:
        old = json.loads(args.restore.read_text(encoding="utf-8"))
        todo = {i: {k: v.get(k, DELETE_FIELD) for k in FIELDS} for i, v in old.items() if i in current}
        print(f"Trả lại nội dung cũ cho {len(todo)} món")
    else:
        details = json.loads(DETAILS.read_text(encoding="utf-8"))
        if bad := problems(details, current):
            print("[STOP] " + "\n       ".join(bad))
            return 1
        todo = changes(details, current)
        for i, diff in todo.items():
            print(f"\n{current[i]['name']}")
            for k, v in diff.items():
                print(f"  {k}: {current[i].get(k)!r}\n    → {v!r}")
        print(f"\n{len(todo)}/{len(current)} món sẽ đổi")

    if not args.apply:
        print("[OK] Chạy thử, KHÔNG ghi gì. Thêm --apply để ghi thật.")
        return 0
    if not todo:
        return 0

    BACKUP_DIR.mkdir(exist_ok=True)
    backup = BACKUP_DIR / f"menu_backup_{datetime.now():%Y%m%d_%H%M%S}.json"
    backup.write_text(json.dumps({i: {k: current[i][k] for k in FIELDS if k in current[i]} for i in todo},
                                 ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Đã sao lưu: {backup}")

    batch = firebase.batch()
    client = firebase.products()._client
    for i, diff in todo.items():  # last_update_time: admin vừa sửa món đó thì dừng cả loạt, không ghi đè
        batch.update(docs[i].reference, diff, option=client.write_option(last_update_time=docs[i].update_time))
    batch.commit()
    print(f"[OK] Đã ghi {len(todo)} món.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
