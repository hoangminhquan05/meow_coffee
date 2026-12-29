"""Cấu hình backend chatbot — chạy với Firebase thật `meowcoffee-cb07b`.

Backend dùng khóa service account (Admin SDK bỏ qua firestore.rules), nên mọi
điều kiện an toàn được kiểm tra ở đây và thiếu điều kiện nào là dừng ngay:
- đúng project `meowcoffee-cb07b`;
- file khóa tồn tại, đúng project và nằm NGOÀI thư mục dự án (không lọt vào git);
- không có biến *_EMULATOR_HOST (tránh nửa thật nửa giả);
- file URL+token của model trên Kaggle (KAGGLE_LLM_FILE) và file khóa API (API_LLM_KEY_FILE) cũng phải nằm ngoài repo.

Nơi chạy model: LLM_MODE=kaggle (mặc định) | local | api trong `.env`; đổi xong khởi động lại backend.
local = Ollama trên chính máy này (LOCAL_LLM_URL chỉ nhận localhost, LOCAL_LLM_MODEL). LLM_TIMEOUT
(giây, mặc định 5) dùng cho cả ba. api = dịch vụ chuẩn OpenAI qua mạng (api_llm.py): API_LLM_URL, API_LLM_MODEL,
API_LLM_KEY_FILE; chỉ kiểm tra file khóa khi chọn api, nên local chạy được mà không cần khóa. Ghi sai LLM_MODE → dừng ngay, không lặng lẽ chạy nhầm model.
Phạm vi đọc/ghi Firestore được giới hạn riêng trong `firebase.py`.

Giai đoạn 2: key OpenWeatherMap, ngưỡng thời tiết, thời hạn cache món bán chạy đọc từ `chatbot_backend/.env` (đã gitignore;
mẫu ở `.env.example`). Biến môi trường thật (vd. từ env.ps1) luôn được ưu tiên hơn `.env`.
Thiếu key → backend vẫn chạy, chỉ bỏ yếu tố thời tiết.
"""

import json
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ID = "meowcoffee-cb07b"
REPO_ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
EMULATOR_VARS = ("FIRESTORE_EMULATOR_HOST", "FIREBASE_AUTH_EMULATOR_HOST")


class ConfigError(RuntimeError):
    pass


DEFAULT_LLM_FILE = r"D:\mq\DACN2\secrets\kaggle_llm.json"
LLM_MODES = ("kaggle", "local", "api")
DEFAULT_LOCAL_URL = "http://127.0.0.1:11434"
DEFAULT_LOCAL_MODEL = "meow-tools-v2"
DEFAULT_API_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
DEFAULT_API_MODEL = "gemini-3.5-flash-lite"
DEFAULT_API_KEY_FILE = r"D:\mq\DACN2\secrets\gemini_key.txt"
DEFAULT_LLM_TIMEOUT = 5.0


@dataclass(frozen=True)
class LLMConfig:
    mode: str = "kaggle"  # LLM_MODE: kaggle | local | api
    file: Path = Path(DEFAULT_LLM_FILE)  # KAGGLE_LLM_FILE — chỉ dùng khi mode=kaggle
    local_url: str = DEFAULT_LOCAL_URL  # LOCAL_LLM_URL — chỉ dùng khi mode=local
    local_model: str = DEFAULT_LOCAL_MODEL  # LOCAL_LLM_MODEL
    timeout: float = DEFAULT_LLM_TIMEOUT  # LLM_TIMEOUT (giây) — quá hạn → báo lỗi AI
    api_url: str = DEFAULT_API_URL  # API_LLM_URL — chỉ dùng khi mode=api
    api_model: str = DEFAULT_API_MODEL  # API_LLM_MODEL
    api_key_file: Path = Path(DEFAULT_API_KEY_FILE)  # API_LLM_KEY_FILE: file chỉ chứa khóa, nội dung không vào config hay log


@dataclass(frozen=True)
class WeatherConfig:
    api_key: str | None  # OWM_API_KEY; None → không gọi thời tiết
    cold_min: float = 30.0  # WEATHER_COLD_MIN: ≥ → ưu tiên món lạnh (Q6)
    hot_max: float = 22.0  # WEATHER_HOT_MAX: ≤ (hoặc mưa) → ưu tiên món nóng
    cache_seconds: int = 600  # WEATHER_CACHE_SECONDS


@dataclass(frozen=True)
class Config:
    project_id: str
    credentials_path: Path
    llm: LLMConfig  # nơi chạy model (xem llm_endpoint.py)
    weather: WeatherConfig = WeatherConfig(api_key=None)
    popular_cache_seconds: int = 3600  # POPULAR_CACHE_SECONDS: giữ "món bán chạy 30 ngày" bao lâu
    chat_debug_log: bool = False  # CHAT_DEBUG_LOG=1: ghi nhật ký thử nghiệm (debug_log.py); mặc định tắt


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
    """Chỉ kiểm tra vị trí; file có thể chưa có (Kaggle chưa bật / đang dùng LLM_MODE=local)."""
    path = Path(os.environ.get("KAGGLE_LLM_FILE", DEFAULT_LLM_FILE)).expanduser().resolve()
    if path.is_relative_to(REPO_ROOT):
        raise ConfigError(
            f"File URL+token Kaggle đang nằm trong thư mục dự án ({path}) — chuyển ra ngoài"
        )
    return path


def _check_api(cfg: LLMConfig) -> None:
    if not cfg.api_url.startswith("https://"):
        raise ConfigError("API_LLM_URL phải là https:// (khóa API đi trong mỗi lần gọi)")
    path = cfg.api_key_file
    if path.is_relative_to(REPO_ROOT):
        raise ConfigError(f"File khóa API đang nằm trong thư mục dự án ({path}) — chuyển ra ngoài")
    if not path.is_file() or not path.read_text(encoding="utf-8-sig").strip():
        raise ConfigError(f"LLM_MODE=api cần khóa API nhưng file {path} không có hoặc trống")


def _llm() -> LLMConfig:
    from .llm_endpoint import EndpointError, local

    mode = os.environ.get("LLM_MODE", "").strip().lower() or "kaggle"
    if mode not in LLM_MODES:
        raise ConfigError(f"LLM_MODE={mode!r} không hợp lệ — chỉ nhận: {', '.join(LLM_MODES)}")
    cfg = LLMConfig(
        mode=mode,
        file=_llm_file(),
        local_url=os.environ.get("LOCAL_LLM_URL", "").strip() or DEFAULT_LOCAL_URL,
        local_model=os.environ.get("LOCAL_LLM_MODEL", "").strip() or DEFAULT_LOCAL_MODEL,
        timeout=_number("LLM_TIMEOUT", DEFAULT_LLM_TIMEOUT, 1, 120),
        api_url=(os.environ.get("API_LLM_URL", "").strip() or DEFAULT_API_URL).rstrip("/"),
        api_model=os.environ.get("API_LLM_MODEL", "").strip() or DEFAULT_API_MODEL,
        api_key_file=Path(os.environ.get("API_LLM_KEY_FILE", "").strip() or DEFAULT_API_KEY_FILE).expanduser().resolve(),
    )
    if mode == "api":
        _check_api(cfg)
    if mode == "local":
        try:
            local(cfg.local_url, cfg.local_model)
        except EndpointError as e:
            raise ConfigError(str(e)) from None
    return cfg


def load_llm(env_file: Path | None = None) -> LLMConfig:
    """Chỉ phần model (cho scripts eval / latency / llm_ping) — không cần Firebase."""
    load_dotenv(env_file or ENV_FILE, override=False)
    return _llm()


def _number(name: str, default: float, low: float, high: float) -> float:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        raise ConfigError(f"{name}={raw!r} không phải số") from None
    if not low <= value <= high:
        raise ConfigError(f"{name}={value} phải trong khoảng {low}–{high}")
    return value


def _switch(name: str) -> bool:
    """Công tắc bật / tắt; trống = tắt. Ghi sai → dừng ngay, không đoán."""
    raw = os.environ.get(name, "").strip().lower()
    if raw in ("1", "true", "yes", "on"):
        return True
    if raw in ("", "0", "false", "no", "off"):
        return False
    raise ConfigError(f"{name}={raw!r} không hợp lệ — ghi 1 (bật) hoặc 0 (tắt)")


def _weather() -> WeatherConfig:
    cfg = WeatherConfig(
        api_key=os.environ.get("OWM_API_KEY", "").strip() or None,
        cold_min=_number("WEATHER_COLD_MIN", 30.0, -20, 50),
        hot_max=_number("WEATHER_HOT_MAX", 22.0, -20, 50),
        cache_seconds=int(_number("WEATHER_CACHE_SECONDS", 600, 0, 86400)),
    )
    if cfg.hot_max >= cfg.cold_min:
        raise ConfigError("WEATHER_HOT_MAX phải nhỏ hơn WEATHER_COLD_MIN")
    return cfg


def load(env_file: Path | None = None) -> Config:
    # override=False: biến đã có trong môi trường (env.ps1, test) không bị .env ghi đè
    load_dotenv(env_file or ENV_FILE, override=False)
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
        llm=_llm(),
        weather=_weather(),
        popular_cache_seconds=int(_number("POPULAR_CACHE_SECONDS", 3600, 0, 86400)),
        chat_debug_log=_switch("CHAT_DEBUG_LOG"),
    )
