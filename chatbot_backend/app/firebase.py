"""Kết nối Firebase thật bằng service account, kèm danh sách cho phép (allowlist).

Admin SDK bỏ qua firestore.rules nên backend tự giới hạn phạm vi:
- CHỈ ĐỌC: `products`, `settings/shop`;
- CHỈ ĐỌC, đúng 2 truy vấn cố định (giai đoạn 2, gợi ý món): `orders` của chính khách (lịch sử mua)
  và `orders` 30 ngày gần nhất (món bán chạy) — chỉ lấy trường `status` + `items`;
- CHỈ ĐỌC: `users/{uid}/addresses` của chính khách (hỏi phí giao về địa chỉ đã lưu) — chỉ nhãn, tọa độ, mặc định;
- ĐỌC/GHI/XÓA: `assistant_chats/{uid}` (và các subcollection bên dưới).
Mọi truy cập Firestore trong backend phải đi qua các hàm ở đây; không dùng `db()`
trực tiếp ở module khác và không nhận đường dẫn Firestore từ client hay model.
"""

from datetime import datetime

import firebase_admin
from firebase_admin import auth, credentials, firestore
from google.cloud.firestore import Client, CollectionReference, DocumentReference, Query
from google.cloud.firestore_v1.base_query import FieldFilter

from .config import Config

PRODUCTS = "products"
SETTINGS_SHOP = ("settings", "shop")
ASSISTANT_CHATS = "assistant_chats"
ORDERS = "orders"
ADDRESS_FIELDS = ["label", "location", "is_default"]  # không đọc tên, số điện thoại, số nhà, ghi chú
ORDER_FIELDS = ["status", "items"]  # không đọc tên, số điện thoại, địa chỉ của khách

_app: firebase_admin.App | None = None
_db: Client | None = None


def init(cfg: Config) -> None:
    """Khởi tạo một lần với khóa service account của meowcoffee-cb07b."""
    global _app, _db
    if _app is None:
        cred = credentials.Certificate(str(cfg.credentials_path))
        _app = firebase_admin.initialize_app(cred, {"projectId": cfg.project_id})
    if _db is None:
        _db = firestore.client(_app)


def _client() -> Client:
    if _db is None:
        raise RuntimeError("Chưa gọi firebase.init(cfg)")
    return _db


# ---- Chỉ đọc -------------------------------------------------------------

def products() -> CollectionReference:
    """`products` — CHỈ được đọc (get/stream), không ghi."""
    return _client().collection(PRODUCTS)


def shop_settings() -> DocumentReference:
    """`settings/shop` — CHỈ được đọc."""
    return _client().collection(SETTINGS_SHOP[0]).document(SETTINGS_SHOP[1])


def customer_orders(uid: str, limit: int) -> list[dict]:
    """Đơn ONLINE gần nhất của khách `uid` (uid lấy từ `verify_uid`). Dùng index có sẵn
    `channel + customer.id + created_at desc`. Đơn tại quầy chưa gắn khách nên không có ở đây."""
    if not uid or "/" in uid:
        raise ValueError("uid không hợp lệ")
    q = (_client().collection(ORDERS)
         .where(filter=FieldFilter("channel", "==", "online"))
         .where(filter=FieldFilter("customer.id", "==", uid))
         .order_by("created_at", direction=Query.DESCENDING)
         .limit(limit)
         .select(ORDER_FIELDS))
    return [d.to_dict() or {} for d in q.stream()]


def customer_addresses(uid: str) -> list[dict]:
    """Địa chỉ khách `uid` đã lưu trong app (tối đa 3). uid PHẢI lấy từ `verify_uid`."""
    if not uid or "/" in uid:
        raise ValueError("uid không hợp lệ")
    q = _client().collection("users").document(uid).collection("addresses").select(ADDRESS_FIELDS)
    return [d.to_dict() or {} for d in q.stream()]


def orders_since(start: datetime) -> list[dict]:
    """Mọi đơn (online + tại quầy) tạo từ `start` — giống màn Thống kê admin (index 1 trường tự có)."""
    q = (_client().collection(ORDERS)
         .where(filter=FieldFilter("created_at", ">=", start))
         .select(ORDER_FIELDS))
    return [d.to_dict() or {} for d in q.stream()]


# ---- Đọc/ghi lịch sử chat AI ----------------------------------------------

def assistant_chat(uid: str) -> DocumentReference:
    """`assistant_chats/{uid}` — uid PHẢI lấy từ `verify_uid`, không từ client."""
    if not uid or "/" in uid:
        raise ValueError("uid không hợp lệ")
    return _client().collection(ASSISTANT_CHATS).document(uid)


def transaction():
    return _client().transaction()


def batch():
    return _client().batch()


# ---- Xác thực -------------------------------------------------------------

def verify_uid(id_token: str) -> str:
    """Trả về uid giải mã từ Firebase ID token (kiểm tra chữ ký, hạn, project)."""
    return auth.verify_id_token(id_token, app=_app)["uid"]
