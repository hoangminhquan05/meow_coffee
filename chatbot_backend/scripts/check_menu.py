"""Kiểm tra dữ liệu món cho gợi ý món (giai đoạn 2, bước 1) — CHỈ ĐỌC Firestore.
    . .\\scripts\\env.ps1
    .venv\\Scripts\\python.exe scripts\\check_menu.py            # menu thật trên Firestore
    .venv\\Scripts\\python.exe scripts\\check_menu.py --snapshot # bản chụp fixtures/menu_snapshot.json

In bảng từng món × (danh mục, còn bán, nóng/đá, có cà phê?, giá rẻ nhất), các món thiếu trường,
và khác biệt giữa Firestore với bản chụp. KHÔNG ghi đè fixtures/menu_snapshot.json
(bản chụp đó gắn với dataset đã train; muốn chụp lại dùng scripts/snapshot_menu.py).
"""

import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

from app.recommend import has_coffee  # noqa: E402

SNAPSHOT = ROOT / "fixtures" / "menu_snapshot.json"
FIELDS = ("name", "category", "description", "price", "is_available", "ingredients", "temperature")
TEMP = {"hot": "nóng", "cold": "đá", "both": "nóng+đá"}


def from_firestore() -> list[dict]:
    from app import config, firebase

    firebase.init(config.load())
    out = []
    for doc in firebase.products().stream():
        data = doc.to_dict() or {}
        out.append({"id": doc.id, **{k: data[k] for k in FIELDS if k in data}})
    return out


def cheapest(p: dict) -> str:
    prices = {k: v for k, v in (p.get("price") or {}).items() if isinstance(v, int) and v > 0}
    if not prices:
        return "—"
    size, value = min(prices.items(), key=lambda kv: kv[1])
    return f"{value:,}đ ({size})".replace(",", ".")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", action="store_true", help="đọc bản chụp thay vì Firestore")
    args = ap.parse_args()

    snap = json.loads(SNAPSHOT.read_text(encoding="utf-8"))["products"]
    try:
        products = snap if args.snapshot else from_firestore()
    except Exception as e:  # thiếu env / key → báo rõ, không in chi tiết bí mật
        print(f"[STOP] Không đọc được Firestore ({type(e).__name__}). Đã chạy . .\\scripts\\env.ps1 chưa?")
        return 1
    source = "bản chụp" if args.snapshot else "Firestore"
    products = sorted(products, key=lambda p: (p.get("category", ""), p.get("name", "")))

    print(f"== {len(products)} món ({source})\n")
    print(f"{'Danh mục':<9}| {'Món':<24}| {'Bán':<4}| {'Nóng/đá':<8}| {'Cà phê?':<8}| Giá rẻ nhất")
    print("-" * 80)
    for p in products:
        coffee = {True: "có", False: "không", None: "? (thiếu)"}[has_coffee(p)]
        temp = TEMP.get(p.get("temperature"), "? (thiếu)")
        sale = "còn" if p.get("is_available") is not False else "HẾT"
        print(f"{p.get('category', '?'):<9}| {p.get('name', '?'):<24}| {sale:<4}| {temp:<8}| {coffee:<8}| "
              f"{cheapest(p)}")

    print("\nThiếu thành phần (không được coi là 'không cà phê'):",
          [p["name"] for p in products if has_coffee(p) is None] or "không có")
    print("Thiếu nóng/đá (bị loại khi khách chọn nóng/lạnh):",
          [p["name"] for p in products if p.get("temperature") not in TEMP] or "không có")
    print("Tạm hết (không bao giờ được gợi ý):",
          [p["name"] for p in products if p.get("is_available") is False] or "không có")
    print("Danh mục 'Cà phê' nhưng KHÔNG có cà phê:",
          [p["name"] for p in products if p.get("category") == "Cà phê" and has_coffee(p) is False]
          or "không có")

    if not args.snapshot:
        old = {p["id"]: p for p in snap}
        new = {p["id"]: p for p in products}
        added = [new[i]["name"] for i in new.keys() - old.keys()]
        removed = [old[i]["name"] for i in old.keys() - new.keys()]
        changed = [f"{new[i]['name']}: {', '.join(k for k in FIELDS if old[i].get(k) != new[i].get(k))}"
                   for i in new.keys() & old.keys()
                   if any(old[i].get(k) != new[i].get(k) for k in FIELDS)]
        print("\n== So với bản chụp", SNAPSHOT.name)
        print("Món mới:", added or "không có")
        print("Món đã xóa:", removed or "không có")
        print("Món đổi dữ liệu:", changed or "không có")
    print("\n[OK] Chỉ đọc, không ghi gì.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
