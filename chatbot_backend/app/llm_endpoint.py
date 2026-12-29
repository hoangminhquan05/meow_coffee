"""Địa chỉ model (Ollama) — chọn bằng LLM_MODE trong chatbot_backend/.env (xem config.py).

- kaggle: URL + token + tên model đọc từ file JSON ngoài repo (mặc định
  D:\\mq\\DACN2\\secrets\\kaggle_llm.json). Notebook Kaggle in ra một dòng JSON mỗi lần chạy;
  file được đọc lại khi thay đổi, nên dán URL mới không cần khởi động lại FastAPI.
- local: Ollama trên chính máy chạy backend, CHỈ nhận localhost / 127.0.0.1 / ::1 (không token).
  Địa chỉ ra ngoài máy bắt buộc đi đường kaggle: https + token.
Không bao giờ in/log token.
"""

import json
import threading
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

MIN_TOKEN_LEN = 20
LOOPBACK = ("localhost", "127.0.0.1", "::1")


class EndpointError(RuntimeError):
    pass


@dataclass(frozen=True)
class Endpoint:
    url: str
    model: str
    token: str = field(repr=False)  # không lộ token khi in/log object

    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"} if self.token else {}


def parse(text: str) -> Endpoint:
    try:
        data = json.loads(text)
    except ValueError as e:
        raise EndpointError(f"File không phải JSON hợp lệ: {e}") from e
    if not isinstance(data, dict):
        raise EndpointError("File phải là một object JSON {url, token, model}")
    url = str(data.get("url", "")).strip().rstrip("/")
    token = str(data.get("token", "")).strip()
    model = str(data.get("model", "")).strip()
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise EndpointError(f"url phải là https://... (đang là {url!r})")
    if len(token) < MIN_TOKEN_LEN:
        raise EndpointError("token thiếu hoặc quá ngắn — chép lại nguyên dòng JSON từ notebook")
    if not model:
        raise EndpointError("Thiếu model")
    return Endpoint(url=url, model=model, token=token)


class EndpointFile:
    """Đọc file và cache theo thời điểm sửa (mtime); an toàn khi nhiều request song song."""

    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()
        self._stamp: tuple[int, int] | None = None
        self._endpoint: Endpoint | None = None

    def get(self) -> Endpoint:
        try:
            st = self.path.stat()
        except FileNotFoundError as e:
            raise EndpointError(
                f"Chưa có file {self.path} — chạy notebook Kaggle rồi chép dòng JSON vào đó"
            ) from e
        stamp = (st.st_mtime_ns, st.st_size)
        with self._lock:
            if self._endpoint is None or stamp != self._stamp:
                # utf-8-sig: Notepad có thể lưu kèm BOM.
                self._endpoint = parse(self.path.read_text(encoding="utf-8-sig"))
                self._stamp = stamp
            return self._endpoint


def local(url: str, model: str) -> Endpoint:
    """Ollama trên máy này: chỉ địa chỉ loopback, không token."""
    url = url.strip().rstrip("/")
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or parsed.hostname not in LOOPBACK:
        raise EndpointError(
            f"LOCAL_LLM_URL chỉ nhận localhost / 127.0.0.1 (đang là {url!r}) — "
            "model ở máy khác thì dùng LLM_MODE=kaggle (https + token)"
        )
    model = model.strip()
    if not model:
        raise EndpointError("Thiếu LOCAL_LLM_MODEL")
    return Endpoint(url=url, model=model, token="")


class LocalEndpoint:
    """Cùng giao diện .get() với EndpointFile; địa chỉ cố định từ .env."""

    def __init__(self, url: str, model: str):
        self._endpoint = local(url, model)

    def get(self) -> Endpoint:
        return self._endpoint


def source(llm) -> "EndpointFile | LocalEndpoint":
    """Nơi lấy địa chỉ Ollama theo config.LLMConfig."""
    if llm.mode == "api":  # script chấm model Ollama: báo rõ, không lặng lẽ sang Kaggle
        raise EndpointError("LLM_MODE=api không có địa chỉ Ollama — phần này chỉ chạy với LLM_MODE=local hoặc kaggle")
    if llm.mode == "local":
        return LocalEndpoint(llm.local_url, llm.local_model)
    return EndpointFile(llm.file)


def describe(llm) -> str:
    """Một dòng cho log khởi động (không có token)."""
    if llm.mode == "local":
        return f"LOCAL Ollama {llm.local_url} ({llm.local_model}), timeout {llm.timeout:g}s"
    if llm.mode == "api":
        return f"API {llm.api_url} ({llm.api_model}), timeout {llm.timeout:g}s"
    return f"KAGGLE (URL + token trong {llm.file}), timeout {llm.timeout:g}s"
