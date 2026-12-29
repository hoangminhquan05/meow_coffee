"""Gọi model (Ollama trên máy local hoặc Kaggle). Gọi qua API: api_llm.py.

- ToolLLM (cách D, đang dùng): câu hỏi + lịch sử → model chọn công cụ (app/tools.py) hoặc trả lời thẳng.
- OllamaLLM (cách A, giai đoạn 1–2): câu hỏi → Intent JSON. Chỉ còn để chấm so sánh (scripts/eval.py).
"""

import json
import re
from dataclasses import dataclass, field

import httpx

from . import tools, writer
from .llm_endpoint import EndpointFile, LocalEndpoint
from .schemas import Intent

# Chỉ còn dùng trong scripts/eval.py để so sánh. KHÔNG truyền schema này làm format= cho Ollama:
# Ollama sắp khoá theo thứ tự chữ cái (action, faq_topic, field, query, ...) nên model đã viết
# "query" thì không viết được "field" nữa → mọi câu hỏi món rơi về ask_clarify (đo 09/12/2026).
INTENT_SCHEMA = Intent.model_json_schema()

# Chốt cùng dataset (bước 7): train và chạy thật PHẢI dùng đúng prompt này + user_prompt().
# Đổi prompt → phải sinh lại dataset và train lại.
SYSTEM_PROMPT = (
    "Bạn phân tích tin nhắn khách gửi quán Meow Coffee, chỉ trả về JSON, bỏ trường null.\n"
    "- search_menu: hỏi về một món. query = tên món chép đúng như khách gõ; nếu khách nói "
    "\"món đó/nó\" thì lấy tên món trong lịch sử. field = price|sizes|availability|"
    "ingredients|temperature. size = S|M|L nếu khách nói (nhỏ=S, vừa=M, lớn=L). "
    "temp = hot|cold nếu khách nói nóng/đá khi hỏi giá, size, còn bán.\n"
    "- faq: faq_topic = address|phone|online_order_hours.\n"
    "- greet: chào, cảm ơn, tạm biệt.\n"
    "- ask_clarify: không rõ món nào hoặc không rõ hỏi gì.\n"
    "- recommend: xin gợi ý món, nên uống gì, món bán chạy. Chỉ thêm điều kiện khách nói: "
    "budget_text = số tiền chép đúng chữ khách (\"30k\", \"3 chục\"), budget_op = lte nếu "
    "\"tối đa/tầm/không quá/đổ lại\", còn lại lt; temp = cold nếu mát/đá, hot nếu nóng/ấm; "
    "no_coffee = true nếu không muốn cà phê; like = loại khách thích (\"trà\", \"cacao\"); "
    "cheaper = true nếu muốn rẻ hơn món vừa gợi ý; popular = true nếu hỏi món bán chạy. "
    "Câu nối tiếp lượt gợi ý thì giữ điều kiện khách đã nói trong lịch sử.\n"
    "- handoff: dị ứng/sức khỏe/caffeine/độ ngọt, đặt hàng, đơn hàng, thanh toán, khuyến mãi, "
    "khiếu nại, so sánh món, gặp nhân viên, ngoài phạm vi."
)


def user_prompt(history: list, message: str) -> str:
    """Nội dung tin 'user' gửi model — dùng chung cho chạy thật và dataset."""
    return (f"Lịch sử gần nhất: {json.dumps(history, ensure_ascii=False)}\n"
            f"Khách hỏi: {message}")


class OllamaLLM:
    """Gọi Ollama: trên Kaggle qua tunnel (URL + token đọc từ file) hoặc trên máy này (LLM_MODE=local)."""

    def __init__(self, endpoints: EndpointFile | LocalEndpoint, system_prompt: str = SYSTEM_PROMPT,
                 timeout: float = 5, client: httpx.Client | None = None):
        # Kaggle: p95 đo 09/12/2026 = 0,73 s, max 0,94 s (notes/latency_meow-intent.json); 5 s chừa chỗ
        # cho tunnel chập chờn. Đổi bằng LLM_TIMEOUT. Quá hạn → AI_DOWN + nút chat với nhân viên.
        self.endpoints, self.system, self.timeout = endpoints, system_prompt, timeout
        self.client = client or httpx.Client()

    def intent(self, history: list, message: str) -> Intent:
        ep = self.endpoints.get()  # đọc lại nếu file vừa được dán URL mới
        user = user_prompt(history, message)
        r = self.client.post(f"{ep.url}/api/chat", headers=ep.headers(), timeout=self.timeout,
                             json={
                                 "model": ep.model,
                                 "stream": False,
                                 "format": "json",  # chỉ ép JSON hợp lệ; khuôn Intent do Pydantic kiểm tra
                                 "options": {"temperature": 0},
                                 "keep_alive": -1,
                                 "messages": [{"role": "system", "content": self.system},
                                              {"role": "user", "content": user}],
                             })
        r.raise_for_status()
        return Intent.model_validate_json(r.json()["message"]["content"])


# ---- cách D: gọi công cụ -------------------------------------------------------------------

MAX_CALLS = 5  # "giá bạc xỉu với trà đào" → 2 lời gọi; "cả 5 món đó còn không" → 5 (bằng số thẻ gợi ý)
_TOOL_TAG = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.S)


@dataclass(frozen=True)
class Decision:
    """Kết quả lần gọi 1: các lời gọi công cụ (đã kiểm tra), hoặc câu model tự trả lời (chào hỏi, hỏi lại)."""
    calls: tuple = ()
    reply: str | None = None
    # Các ô dưới chỉ api_llm.py điền; model chạy Ollama luôn để trống.
    health: str | None = None  # model tự nhận ra chuyện sức khỏe → ly_do, xử lý như khi trúng lưới an toàn
    no_data: tuple = ()  # chủ đề khách hỏi mà quán chưa có dữ liệu
    api: dict | None = field(default=None, compare=False)  # số đo + lời gọi gốc, chỉ để ghi nhật ký
    check_sugar: bool = False
    preferred_taste: str | None = None


def decision_from(message: dict) -> Decision:
    """`message` trong trả lời /api/chat của Ollama → Decision. Gọi công cụ sai khuôn → tools.BadCall."""
    raw = list(message.get("tool_calls") or [])
    content = (message.get("content") or "").strip()
    if not raw and "<tool_call>" in content:  # khuôn chưa tách thẻ → tự đọc
        try:
            raw = [{"function": json.loads(m)} for m in _TOOL_TAG.findall(content)]
        except ValueError as e:
            raise tools.BadCall("thẻ <tool_call> không phải JSON") from e
        if not raw:
            raise tools.BadCall("thẻ <tool_call> hỏng")
    calls = []
    for item in raw[:MAX_CALLS]:
        fn = item.get("function") if isinstance(item, dict) else None
        if not isinstance(fn, dict):
            raise tools.BadCall("tool_call không có function")
        calls.append(tools.parse_call(str(fn.get("name", "")), fn.get("arguments", {})))
    return Decision(calls=tuple(calls), reply=None if calls else content)


class ToolLLM:
    """Lần gọi 1 của cách D: model + danh sách công cụ + lịch sử (6 cặp, dạng hội thoại thật)."""

    def __init__(self, endpoints: EndpointFile | LocalEndpoint, timeout: float = 5,
                 client: httpx.Client | None = None, system_prompt: str | None = None,
                 model: str | None = None):
        self.endpoints, self.timeout = endpoints, timeout
        self.system = system_prompt  # None = theo model và câu hỏi (tools.toolset)
        self.model = model  # None = model của endpoint (LOCAL_LLM_MODEL / file Kaggle)
        self.client = client or httpx.Client()

    def messages(self, history: list, message: str, model: str | None = None) -> list[dict]:
        """Lượt cũ có gọi công cụ → assistant(tool_calls) → tool(kết quả) → assistant(câu trả lời),
        đúng dạng hội thoại công cụ của Qwen3 (và của dataset v5)."""
        out = [{"role": "system", "content": self.system or tools.toolset(message, history, model or self.model)[1]}]
        for turn in history:  # cũ → mới
            out.append({"role": "user", "content": turn["user"]})
            if turn.get("tools"):
                out += [{"role": "assistant", "content": "",
                         "tool_calls": [{"function": {"name": t["name"], "arguments": t.get("args") or {}}}
                                        for t in turn["tools"]]},
                        {"role": "tool", "content": turn.get("tool_result") or ""}]
            out.append({"role": "assistant", "content": turn["assistant"]})
        return out + [{"role": "user", "content": message}]

    def decide(self, history: list, message: str) -> Decision:
        ep = self.endpoints.get()
        model = self.model or ep.model
        r = self.client.post(f"{ep.url}/api/chat", headers=ep.headers(), timeout=self.timeout, json={
            "model": model,
            "stream": False,
            "tools": tools.toolset(message, history, model)[0],
            "options": {"temperature": 0, "num_predict": 300},
            "keep_alive": -1,
            "messages": self.messages(history, message, model),
        })
        r.raise_for_status()
        return decision_from(r.json()["message"])

    def write(self, message: str, facts: dict) -> str:
        """Lần gọi 2: viết câu trả lời từ dữ kiện công cụ (không có công cụ, không lịch sử → prompt ngắn)."""
        ep = self.endpoints.get()
        r = self.client.post(f"{ep.url}/api/chat", headers=ep.headers(), timeout=self.timeout, json={
            "model": self.model or ep.model,
            "stream": False,
            "options": {"temperature": 0, "num_predict": writer.NUM_PREDICT},
            "keep_alive": -1,
            "messages": [{"role": "system", "content": writer.WRITE_PROMPT},
                         {"role": "user", "content": writer.user_message(message, facts)}],
        })
        r.raise_for_status()
        data = r.json()
        if data.get("done_reason") == "length":
            return ""  # bị cắt giữa câu → bộ kiểm tra loại → câu mẫu
        return (data["message"].get("content") or "").strip()
