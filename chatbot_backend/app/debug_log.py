"""Nhật ký thử nghiệm: mỗi lượt chat một dòng JSON. Mặc định TẮT, bật bằng CHAT_DEBUG_LOG=1 trong .env.

Ghi vào chatbot_backend/logs/chat_debug.jsonl (thư mục đã .gitignore). Chỉ bật khi thử, xong thì tắt.

KHÔNG nhận uid, token, tọa độ, request_id: hàm gọi không truyền các giá trị đó vào đây. Câu khách là chữ tự do nên có
thể chứa thông tin cá nhân → mọi chuỗi đi qua redact() trước khi ghi (email, số điện thoại, tọa độ, chuỗi giống token,
tên sau "tên là…"). Tên người viết tự do ("giao cho chị Lan") thì KHÔNG nhận ra được.
"""

import json
import logging
import re
import threading
from datetime import datetime
from pathlib import Path

log = logging.getLogger("chatbot.debug_log")
DEFAULT_PATH = Path(__file__).resolve().parents[1] / "logs" / "chat_debug.jsonl"

_EMAIL = re.compile(r"[^\s@<>,;]+@[^\s@<>,;]+\.[^\s@<>,;]+")
_COORDS = re.compile(r"-?\d{1,3}\.\d{4,}\s*[,; ]\s*-?\d{1,3}\.\d{4,}")  # ≥ 4 số lẻ: không che "20.000, 30.000"
# Số điện thoại VN: +84 / 84 / 0 rồi 8–10 chữ số, cho phép cách, chấm, gạch. Không trùng giá ("30.000đ", "100k").
_PHONE = re.compile(r"(?<![\d.])(?:\+?84|0)(?:[\s.\-()]*\d){8,10}(?!\d)")
_TOKEN = re.compile(r"(?=[\w.\-]*\d)(?=[\w.\-]*[A-Za-z])[A-Za-z0-9_.\-]{24,}")
# "tên là…", "mình tên…", "tên em là…", "họ tên: …", gõ có dấu hay không dấu ("minh ten la Lan").
_ME = "mình|minh|mk|mik|tôi|toi|em|e|anh|chị|chi|tớ|cháu|chau"
_NAME = re.compile(rf"(?i)\b(t[êe]n(?:\s+(?:(?:của|cua)\s+)?(?:{_ME}))?(?:\s+l[àa]\b|\s*:)|(?:{_ME})\s+t[êe]n(?:\s+l[àa])?\b)"
                   r"\s+(?!(?:gì|gi|j|ji|sao)\b)[^\W\d_]+(?:\s+[^\W\d_]+){0,3}")
# Ngay trước đó đang nói về món / quán → "món đó tên là trà đào" không phải tên người.
_THING_BEFORE = re.compile(r"(?i)\b(?:món|mon|ly|nước|nuoc|quán|quan|loại|loai|bánh|banh|trà|tra)(?:\s+[^\W\d_]+)?\s*$")
# "cho mình tên món đó", "cho minh ten quan": đang hỏi tên, không phải xưng tên (chỉ khi không có "là").
_ASKING_BEFORE = re.compile(r"(?i)\b(?:giúp|giup|cho|xin|bảo|bao|nói|noi|nhắc|nhac)\s*$")


def _hide_name(m: re.Match) -> str:
    before = m.string[:m.start()]
    if _THING_BEFORE.search(before):
        return m.group(0)
    if _ASKING_BEFORE.search(before) and not re.search(r"(?i)(?:l[àa]|:)$", m.group(1)):
        return m.group(0)
    return m.group(1) + " [tên]"


def redact(value):
    """Che thông tin cá nhân trong chuỗi, kể cả chuỗi nằm trong dict / list."""
    if isinstance(value, str):
        value = _EMAIL.sub("[email]", value)
        value = _COORDS.sub("[tọa độ]", value)
        value = _PHONE.sub("[sđt]", value)
        value = _TOKEN.sub("[mã]", value)
        return _NAME.sub(_hide_name, value)
    if isinstance(value, dict):
        return {k: redact(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact(v) for v in value]
    return value


class DebugLog:
    def __init__(self, path: Path = DEFAULT_PATH):
        self.path = Path(path)
        self._lock = threading.Lock()  # FastAPI chạy nhiều lượt song song: mỗi lượt đúng một dòng

    def write(self, *, message: str, guard: str | None, picked: bool = False, recalled: bool = False, calls, result: str | None, text: str,
              by_model: bool, status: str, second_call: str, reused: bool, error: str | None,
              call1_s: float | None, call2_s: float | None, total_s: float) -> None:
        try:
            row = {
                "gio": datetime.now().astimezone().isoformat(timespec="seconds"),
                "cau_khach": message,
                "luoi_chan": guard,  # ly do lưới an toàn chặn; null = không chặn
                "chon_so": picked,  # câu chỉ chọn số thứ tự: code lấy món, không gọi model
                "cong_cu": [{"ten": c.name, "tham_so": c.args.model_dump(exclude_defaults=True)} for c in calls],
                "goi_lai": recalled,  # model gửi so_voi_truoc mà câu khách không so sánh → đã gọi lại không kèm lịch sử
                "ket_qua_cong_cu": result,
                "tra_loi": text,
                "nguon_cau": "model" if by_model else "mau",
                "trang_thai": status,
                "lan_goi_2": second_call,  # - | ok | rejected | error | skip
                "dung_lai_cong_cu": reused,  # gửi lại sau khi hỏi vị trí: không gọi model lần 1 nữa
                "loi": error,
                "giay_goi_1": None if call1_s is None else round(call1_s, 2),  # null = không gọi model
                "giay_goi_2": None if call2_s is None else round(call2_s, 2),
                "giay_tong": round(total_s, 2),
            }
            line = json.dumps(redact(row), ensure_ascii=False) + "\n"
            with self._lock:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with self.path.open("a", encoding="utf-8", newline="\n") as f:
                    f.write(line)
        except Exception as e:  # noqa: BLE001 — ghi nhật ký hỏng không được làm hỏng câu trả lời
            log.warning("không ghi được nhật ký thử nghiệm: %s", type(e).__name__)
