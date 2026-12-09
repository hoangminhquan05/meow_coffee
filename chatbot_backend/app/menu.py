"""Menu + thông tin quán giữ trong bộ nhớ, luôn khớp Firestore nhờ listener.

Firestore gửi toàn bộ `products` và `settings/shop` một lần khi bật backend, sau đó
chỉ gửi lại khi admin sửa → mỗi câu hỏi tra giá/thành phần KHÔNG tốn lượt đọc,
mà giá vẫn là giá mới nhất. Test dùng `Menu.from_snapshot(...)` (không đụng Firebase).
"""

import json
import logging
import threading
from pathlib import Path

log = logging.getLogger("chatbot.menu")


class Menu:
    def __init__(self, products: list[dict] | None = None, shop: dict | None = None):
        self._products: list[dict] = list(products or [])
        self._shop: dict = dict(shop or {})
        self._has_products = threading.Event()
        self._has_shop = threading.Event()
        if products is not None:
            self._has_products.set()
        if shop is not None:
            self._has_shop.set()

    @classmethod
    def from_snapshot(cls, path: Path, shop: dict | None = None) -> "Menu":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(data["products"], shop if shop is not None else {})

    # Gán cả danh sách mới (không sửa tại chỗ) → luồng đang đọc không thấy dữ liệu dở dang.
    def set_products(self, products: list[dict]) -> None:
        self._products = list(products)
        self._has_products.set()

    def set_shop(self, shop: dict) -> None:
        self._shop = dict(shop)
        self._has_shop.set()

    def products(self) -> list[dict]:
        return self._products

    def shop(self) -> dict:
        return self._shop

    @property
    def ready(self) -> bool:
        return self._has_products.is_set() and self._has_shop.is_set()

    def wait_ready(self, timeout: float) -> bool:
        return self._has_products.wait(timeout) and self._has_shop.wait(timeout)


def watch(menu: Menu, fb) -> list:
    """Gắn listener `on_snapshot` (fb = module app.firebase). Trả về watch để gỡ khi tắt."""

    def on_products(docs, _changes, _read_time):
        menu.set_products([{"id": d.id, **(d.to_dict() or {})} for d in docs])
        log.info("products cập nhật: %d món", len(docs))

    def on_shop(docs, _changes, _read_time):
        doc = docs[0] if docs else None
        menu.set_shop((doc.to_dict() or {}) if doc is not None and doc.exists else {})
        log.info("settings/shop cập nhật")

    return [fb.products().on_snapshot(on_products), fb.shop_settings().on_snapshot(on_shop)]
