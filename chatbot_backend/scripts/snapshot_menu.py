"""Chụp menu thật (CHỈ ĐỌC) thành fixture cho test tự động.

Chạy lại mỗi khi menu trên Firestore thay đổi (sau khi sửa dữ liệu demo ở bước 3):
    .venv\\Scripts\\python.exe scripts\\snapshot_menu.py
Ghi ra fixtures/menu_snapshot.json (dùng cho Firestore giả trong test).
Không ghi gì lên Firestore. Không chụp settings/shop: test dùng giá trị giả,
script chỉ báo trường nào của settings/shop đang trống để bạn kiểm tra FAQ.
"""

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

from app import config, firebase  # noqa: E402

OUT = ROOT / "fixtures" / "menu_snapshot.json"
FIELDS = ("name", "category", "description", "price", "is_available", "ingredients", "temperature")
FAQ_FIELDS = ("address", "phone", "open_time", "close_time", "online_paused")


def main() -> int:
    try:
        cfg = config.load()
    except config.ConfigError as e:
        print(f"[STOP] {e}")
        return 1
    firebase.init(cfg)

    products = []
    for doc in firebase.products().stream():
        data = doc.to_dict() or {}
        item = {"id": doc.id, **{k: data[k] for k in FIELDS if k in data}}
        if isinstance(item.get("price"), dict):
            item["price"] = dict(sorted(item["price"].items()))
        products.append(item)
    products.sort(key=lambda p: p["id"])

    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps({"products": products}, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8")
    print(f"[OK] {len(products)} món -> {OUT.relative_to(ROOT)}")

    by_name = sorted(products, key=lambda p: (p.get("category", ""), p.get("name", "")))
    print("\nDanh mục:", sorted({p.get("category", "") for p in products}))
    print("Tạm hết (is_available=False):", [p["name"] for p in by_name if p.get("is_available") is False])
    print("Thiếu thành phần:", [p["name"] for p in by_name if not p.get("ingredients")])
    print("Thiếu nhiệt độ:", [p["name"] for p in by_name if p.get("temperature") not in ("hot", "cold", "both")])
    print("Không đủ 3 size S/M/L:",
          [f"{p['name']} {sorted(p.get('price') or {})}" for p in by_name
           if sorted(p.get("price") or {}) != ["L", "M", "S"]])

    shop = firebase.shop_settings().get().to_dict() or {}
    empty = [k for k in FAQ_FIELDS if k not in shop or shop[k] in ("", None)]
    print("\nsettings/shop: trường FAQ còn trống:", empty or "không có",
          f"| online_paused={shop.get('online_paused')}")
    print("\n[OK] Chỉ đọc, không ghi gì lên Firestore.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
