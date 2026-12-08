"""Đọc địa chỉ model trên Kaggle (URL + token + tên model) từ file JSON ngoài repo.

Notebook Kaggle in ra một dòng JSON mỗi lần chạy; người dùng chép vào file
(mặc định D:\\mq\\DACN2\\secrets\\kaggle_llm.json). File được đọc lại khi thay đổi,
nên dán URL mới không cần khởi động lại FastAPI. Không bao giờ in/log token.
"""

import json
import threading
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

MIN_TOKEN_LEN = 20


class EndpointError(RuntimeError):
    pass


@dataclass(frozen=True)
class Endpoint:
    url: str
    model: str
    token: str = field(repr=False)  # không lộ token khi in/log object

    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}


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
