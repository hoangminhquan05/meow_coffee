"""Kết nối Firebase thật bằng service account, kèm danh sách cho phép (allowlist).

Admin SDK bỏ qua firestore.rules nên backend tự giới hạn phạm vi:
- CHỈ ĐỌC: `products`, `settings/shop`;
- ĐỌC/GHI/XÓA: `assistant_chats/{uid}` (và các subcollection bên dưới).
Mọi truy cập Firestore trong backend phải đi qua các hàm ở đây; không dùng `db()`
trực tiếp ở module khác và không nhận đường dẫn Firestore từ client hay model.
"""

import firebase_admin
from firebase_admin import auth, credentials, firestore
from google.cloud.firestore import Client, CollectionReference, DocumentReference

from .config import Config

PRODUCTS = "products"
SETTINGS_SHOP = ("settings", "shop")
ASSISTANT_CHATS = "assistant_chats"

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
