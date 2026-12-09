"""Cấu hình backend chatbot — chạy với Firebase thật `meowcoffee-cb07b`.

Backend dùng khóa service account (Admin SDK bỏ qua firestore.rules), nên mọi
điều kiện an toàn được kiểm tra ở đây và thiếu điều kiện nào là dừng ngay:
- đúng project `meowcoffee-cb07b`;
- file khóa tồn tại, đúng project và nằm NGOÀI thư mục dự án (không lọt vào git);
- không có biến *_EMULATOR_HOST (tránh nửa thật nửa giả);
- file URL+token của model trên Kaggle (KAGGLE_LLM_FILE) cũng phải nằm ngoài repo.
Phạm vi đọc/ghi Firestore được giới hạn riêng trong `firebase.py`.
"""

import json
import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ID = "meowcoffee-cb07b"
REPO_ROOT = Path(__file__).resolve().parents[2]
EMULATOR_VARS = ("FIRESTORE_EMULATOR_HOST", "FIREBASE_AUTH_EMULATOR_HOST")


class ConfigError(RuntimeError):
    pass


DEFAULT_LLM_FILE = r"D:\mq\DACN2\secrets\kaggle_llm.json"


@dataclass(frozen=True)
class Config:
    project_id: str
    credentials_path: Path
    llm_file: Path  # JSON {url, token, model} chép từ notebook Kaggle (xem llm_endpoint.py)
    use_mock_llm: bool


def _require(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ConfigError(
            f"Thiếu biến môi trường {name}. Chạy: . chatbot_backend\\scripts\\env.ps1"
        )
    return value


def _credentials(project_id: str) -> Path:
    path = Path(_require("GOOGLE_APPLICATION_CREDENTIALS")).expanduser().resolve()
    if not path.is_file():
        raise ConfigError(f"Không thấy file khóa service account: {path}")
    if path.is_relative_to(REPO_ROOT):
        raise ConfigError(
            f"File khóa đang nằm trong thư mục dự án ({path}) — chuyển ra ngoài, "
            "ví dụ D:\\mq\\DACN2\\secrets\\, để không bị commit"
        )
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ConfigError(f"File khóa không đọc được dạng JSON: {e}") from e
    if data.get("type") != "service_account":
        raise ConfigError("File khóa không phải loại service_account")
    if data.get("project_id") != project_id:
        raise ConfigError(
            f"File khóa thuộc project {data.get('project_id')!r}, không phải {project_id!r}"
        )
    return path


def _llm_file() -> Path:
    """Chỉ kiểm tra vị trí; file có thể chưa có (Kaggle chưa bật / đang dùng mock)."""
    path = Path(os.environ.get("KAGGLE_LLM_FILE", DEFAULT_LLM_FILE)).expanduser().resolve()
    if path.is_relative_to(REPO_ROOT):
        raise ConfigError(
            f"File URL+token Kaggle đang nằm trong thư mục dự án ({path}) — chuyển ra ngoài"
        )
    return path


def load() -> Config:
    for name in EMULATOR_VARS:
        if os.environ.get(name):
            raise ConfigError(
                f"Đang có biến {name} (Emulator) — gỡ đi vì backend chạy với Firebase thật"
            )
    project_id = _require("FIREBASE_PROJECT_ID")
    if project_id != PROJECT_ID:
        raise ConfigError(f"FIREBASE_PROJECT_ID phải là {PROJECT_ID!r} (đang là {project_id!r})")
    return Config(
        project_id=project_id,
        credentials_path=_credentials(project_id),
        llm_file=_llm_file(),
        # Mặc định gọi model thật trên Kaggle; MockLLM chỉ khi ghi rõ USE_MOCK_LLM=1.
        use_mock_llm=os.environ.get("USE_MOCK_LLM", "0") == "1",
    )
