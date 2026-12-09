"""Dữ liệu chung cho test: menu thật chụp sẵn (fixtures/menu_snapshot.json), không đụng Firebase."""

import copy
import json
from pathlib import Path

import pytest

SNAPSHOT = Path(__file__).resolve().parents[1] / "fixtures" / "menu_snapshot.json"
# settings/shop giả (không chụp thông tin quán thật vào repo)
SHOP = {"name": "Meow Coffee", "address": "12 Đường Test, Quận 1", "phone": "0900000000",
        "open_time": "07:00", "close_time": "21:00", "online_paused": False}


@pytest.fixture(scope="session")
def _snapshot_products() -> list[dict]:
    return json.loads(SNAPSHOT.read_text(encoding="utf-8"))["products"]


@pytest.fixture
def products(_snapshot_products) -> list[dict]:
    """Bản sao sâu mỗi test → test có thể sửa giá/tắt món mà không ảnh hưởng test khác."""
    return copy.deepcopy(_snapshot_products)


@pytest.fixture
def menu(products):
    from app.menu import Menu

    return Menu(products, dict(SHOP))
