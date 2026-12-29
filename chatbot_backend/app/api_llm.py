"""Gọi model qua API chuẩn OpenAI (LLM_MODE=api). Cùng hàm `decide` với llm.ToolLLM nên main.py không cần biết đang dùng nơi nào.

Đổi model / nhà cung cấp: sửa API_LLM_URL, API_LLM_MODEL, API_LLM_KEY_FILE trong .env (nơi đó phải nhận `/chat/completions` có
`tools` và `tool_choice: required`). Đổi model là phải chấm lại: khuôn, lời dặn (api_contract.py) mới đo với gemini-3.5-flash-lite.

Lỗi: mỗi loại một lớp dưới ApiError. main.py ghi tên lớp vào log và nhật ký, khách thấy "AI tạm nghỉ" như khi Ollama tắt; không tự chuyển
sang model khác. LLM_TIMEOUT là hạn cho CẢ lượt: đọc hết trả lời, cả lần gọi lại; quá hạn là báo lỗi ngay dù máy chủ vẫn đang nhả dữ liệu.
Gọi được nhưng sai khuôn → tools.BadCall → hỏi lại khách. Riêng lời gọi chuyển nhân viên thì không bao giờ mất vì lời gọi khác bị sai.
Mỗi lần gọi (cả lần lỗi) ghi một dòng vào logs/api_usage.jsonl: giờ, model, kết quả (ok | loi_khuon | tên lớp lỗi), số giây, số token.
File đó không có câu khách. Khóa API chỉ nằm trong header, không vào log. Tổng chi phí: scripts/api_usage.py.
"""

import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Callable

import httpx

from . import api_contract, tools
from .llm import MAX_CALLS, Decision
from .safety import REASON

log = logging.getLogger("chatbot.api")
USAGE_PATH = Path(__file__).resolve().parents[1] / "logs" / "api_usage.jsonl"
RETRY_AFTER = 1.0  # giây chờ trước khi gọi lại MỘT lần khi máy chủ báo quá tải (5xx)
CARDS = "Thẻ món: "
_POOL = ThreadPoolExecutor(max_workers=40, thread_name_prefix="api")  # bằng số lượt chat FastAPI chạy cùng lúc


class ApiError(RuntimeError):
    """Lỗi khác: máy chủ báo lỗi, trả lời không đọc được."""


class ApiTimeout(ApiError):
    """Quá LLM_TIMEOUT."""


class ApiOffline(ApiError):
    """Mất mạng, không tới được máy chủ."""


class ApiQuota(ApiError):
    """Hết lượt / hết hạn mức (HTTP 429)."""


class ApiKeyRejected(ApiError):
    """Khóa sai, hết hạn hoặc không có quyền."""


def _error(status: int, raw: bytes) -> ApiError:
    if status == 429:
        return ApiQuota("HTTP 429")
    if status in (401, 403) or b"API key" in raw:  # Gemini báo khóa sai bằng HTTP 400
        return ApiKeyRejected(f"HTTP {status}")
    return ApiError(f"HTTP {status}")


def _numbered(result: str) -> str:
    """Đánh số thẻ món đúng thứ tự khách nhìn thấy, để model hiểu "ly thứ 3"."""
    head, sep, cards = result.partition(CARDS)
    return head + sep + "; ".join(f"[{i}] {c}" for i, c in enumerate(cards.split("; "), 1)) if sep else result


class ApiLLM:
    def __init__(self, url: str, model: str, key_file: Path, products: Callable[[], list[dict]], timeout: float = 15,
                 client: httpx.Client | None = None, usage_path: Path | None = USAGE_PATH):
        self.url, self.model, self.products, self.timeout, self.usage_path = f"{url}/chat/completions", model, products, timeout, usage_path
        self.gemini = model.rsplit("/", 1)[-1].lower().startswith("gemini-")
        self._headers = {"Authorization": f"Bearer {Path(key_file).read_text(encoding='utf-8-sig').strip()}"}
        self.client = client or httpx.Client()
        self._lock = threading.Lock()  # nhiều lượt chat song song: mỗi lần gọi đúng một dòng

    def messages(self, history: list, message: str) -> list[dict]:
        products = self.products()
        out = [{"role": "system", "content": api_contract.prompt(products)}]
        for n, turn in enumerate(history):  # cũ → mới
            out.append({"role": "user", "content": turn["user"]})
            if calls := turn.get("tools"):
                out.append({"role": "assistant", "content": None, "tool_calls": [
                    {"id": f"c{n}_{i}", "type": "function", "function": {
                        "name": c["name"], "arguments": json.dumps(api_contract.from_history(
                            c["name"], c.get("args") or {}, products, gemini=self.gemini), ensure_ascii=False)}}
                    for i, c in enumerate(calls)]})
                result = _numbered(turn.get("tool_result") or "")
                out += [{"role": "tool", "tool_call_id": f"c{n}_{i}", "content": "(như trên)" if i else result} for i in range(len(calls))]
            out.append({"role": "assistant", "content": turn["assistant"]})
        return out + [{"role": "user", "content": message}]

    def decide(self, history: list, message: str) -> Decision:
        schema = api_contract.GEMINI_TOOLS if self.gemini else api_contract.TOOLS
        answer, stats = self._post({"model": self.model, "messages": self.messages(history, message), "tools": schema,
                                    "tool_choice": "required", "temperature": 0, "max_tokens": 3000})
        try:
            decision = self._read(answer, stats)
        except tools.BadCall as e:
            self._count("loi_khuon", stats, str(e))
            raise
        broken = decision.api.get("loi_khuon")
        self._count("loi_khuon" if broken else "ok", stats, "; ".join(broken) if broken else None)
        return decision

    def _read(self, answer: dict, stats: dict) -> Decision:
        typed, calls, no_data, skipped, broken, reply, health = [], [], [], [], [], None, None
        check_sugar, preferred_taste = False, None
        for c in answer.get("tool_calls") or []:
            name = None
            try:
                name = c["function"]["name"]
                args = json.loads(c["function"]["arguments"] or "{}")
                typed.append({"ten": name, "tham_so": args})
                args = api_contract.check(name, args, gemini=self.gemini)
                skipped += api_contract.ignored(name, args)
                if name in api_contract.SMALL_TALK:
                    reply = reply or args["cau"]
                elif name == api_contract.NO_DATA:
                    no_data.append(args["chu_de"])
                else:
                    calls.append(api_contract.to_call(name, args))
                    no_data += api_contract.unsure(name, args)
                    if name == "chuyen_nhan_vien" and args["ly_do"] in REASON.values():
                        health = health or args["ly_do"]
                        if self.gemini and args["ly_do"] == "suc_khoe":
                            check_sugar |= args.get("kiem_tra_duong", False)
                            preferred_taste = preferred_taste or args.get("vi_uu_tien")
            except (KeyError, TypeError, ValueError) as e:  # BadCall là một loại ValueError
                broken.append(str(e) if isinstance(e, tools.BadCall) else "lời gọi công cụ không đọc được")
                if name == "chuyen_nhan_vien":  # đã muốn mời nhân viên mà lý do hỏng → coi như sức khỏe, an toàn hơn hỏi lại
                    health = health or "suc_khoe"
        if stats.get("ket_thuc") == "length":  # hết max_tokens giữa chừng: có thể thiếu lời gọi cuối
            broken.append("trả lời bị cắt giữa chừng")
        if not typed and not broken:
            broken.append("không gọi công cụ nào")
        if broken and not health and not any(c.name == "chuyen_nhan_vien" for c in calls):
            raise tools.BadCall("; ".join(broken))
        if len(calls) > MAX_CALLS:
            skipped.append(f"{len(calls) - MAX_CALLS} lời gọi")
            staff = [c for c in calls if c.name == "chuyen_nhan_vien"][:1]  # cắt bớt phần tra cứu, không cắt lời mời nhân viên
            calls = [c for c in calls if c.name != "chuyen_nhan_vien"][:MAX_CALLS - len(staff)] + staff
        if skipped:
            log.warning("API: chưa làm được %s", ", ".join(skipped))
        return Decision(calls=tuple(calls), reply=None if calls else reply, health=health, no_data=tuple(dict.fromkeys(no_data)),
                        check_sugar=check_sugar, preferred_taste=preferred_taste,
                        api=stats | {"goi_goc": typed} | ({"bo_qua": skipped} if skipped else {}) | ({"loi_khuon": broken} if broken else {}))

    def _send(self, body: dict, deadline: float) -> tuple[int, bytes]:
        """Chạy ở luồng riêng. Tự dừng khi quá hạn, để luồng không treo theo máy chủ nhả dữ liệu từng chút."""
        chunks: list[bytes] = []
        left = deadline - time.perf_counter()
        if left <= 0:
            raise httpx.PoolTimeout("quá hạn trước khi gọi")
        with self.client.stream("POST", self.url, json=body, headers=self._headers, timeout=left) as r:
            for chunk in r.iter_bytes():
                if time.perf_counter() > deadline:
                    raise httpx.ReadTimeout("quá hạn khi đang đọc")
                chunks.append(chunk)
        return r.status_code, b"".join(chunks)

    def _post(self, body: dict) -> tuple[dict, dict]:
        """(tin nhắn model trả, số đo). Chỉ gọi lại một lần khi máy chủ quá tải. Lần gọi được thì `decide` ghi số đo, sau khi đọc khuôn."""
        started = time.perf_counter()
        deadline = started + self.timeout
        for attempt in (1, 2):
            called = time.perf_counter()
            try:
                # timeout của httpx tính cho từng lần đọc, không phải cả lượt → chờ ở đây mới đúng hạn
                status, raw = _POOL.submit(self._send, body, deadline).result(timeout=max(0, deadline - called))
                if status != 200:
                    raise _error(status, raw)
                data = json.loads(raw)
                choice, usage = data["choices"][0], data.get("usage") or {}
                answer = choice["message"]
                tokens_in = usage.get("prompt_tokens") or 0
            except (TimeoutError, httpx.TimeoutException):
                error, retry = ApiTimeout(f"quá {self.timeout:g}s"), False
            except httpx.TransportError as e:
                error, retry = ApiOffline(type(e).__name__), False
            except ApiError as e:
                error, retry = e, status >= 500
            except (httpx.DecodingError, ValueError, KeyError, IndexError, TypeError, AttributeError):
                error, retry = ApiError("trả lời không đọc được"), False
            else:
                now = time.perf_counter()
                # phần "suy nghĩ" của model tính tiền như chữ trả ra nhưng có nơi chỉ cộng vào total_tokens
                return answer, {"giay": round(now - called, 2), "giay_tong": round(now - started, 2), "lan_goi": attempt, "token_vao": tokens_in,
                                "token_ra": max(usage.get("completion_tokens") or 0, (usage.get("total_tokens") or 0) - tokens_in), "ket_thuc": choice.get("finish_reason")}
            now = time.perf_counter()
            self._count(type(error).__name__, {"giay": round(now - called, 2), "giay_tong": round(now - started, 2), "lan_goi": attempt}, str(error))
            if not retry or attempt == 2 or now + RETRY_AFTER >= deadline:
                raise error from None
            time.sleep(RETRY_AFTER)

    def _count(self, result: str, stats: dict, detail: str | None = None) -> None:
        log.log(logging.INFO if result == "ok" else logging.WARNING, "API %s %s %s", self.model, detail or result, stats)
        if self.usage_path is None:
            return
        row = {"gio": datetime.now().astimezone().isoformat(timespec="seconds"), "model": self.model, "ket_qua": result,
               **({"chi_tiet": detail} if detail else {}), **stats}
        try:
            with self._lock:
                self.usage_path.parent.mkdir(parents=True, exist_ok=True)
                with self.usage_path.open("a", encoding="utf-8", newline="\n") as f:
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
        except OSError as e:  # ghi số đo hỏng không được làm hỏng câu trả lời
            log.warning("không ghi được số lần gọi API: %s", type(e).__name__)
