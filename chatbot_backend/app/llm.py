"""Lần gọi A: câu hỏi của khách → Intent (JSON). Mock để dựng pipeline; Ollama trên Kaggle để chạy thật."""

import json
import re

import httpx

from .catalog import normalize
from .llm_endpoint import EndpointFile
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


class MockLLM:
    """Luật đơn giản để test pipeline không cần Kaggle: dùng trong pytest, hoặc chạy tay khi
    đặt USE_MOCK_LLM=1 (mặc định backend gọi model thật).

    Không có trí nhớ hội thoại — câu hỏi nối tiếp ("size nhỏ nhất thì sao") cần model thật.
    """

    STOP = set(
        "gia bao nhieu bn tien co khong ko k da nong lanh uong duoc dc gom nhung gi "
        "thanh phan con het ban mon ly cho minh hoi a vay the nao hay size nhe oi shop "
        "quan loai nay la may ko vui long xin trong chao hi hello alo".split()
    )

    def intent(self, history: list, message: str) -> Intent:
        m = re.sub(r"[^\w\s]", " ", normalize(message))  # bỏ dấu câu: "khong?" → "khong"
        has = lambda *keys: any(re.search(rf"\b{k}\b", m) for k in keys)  # noqa: E731
        if has("di ung", "nhan vien", "khieu nai", r"caf+ei?ne?", r"cafein", "decaf"):
            return Intent(action="handoff")
        greeting = ("xin chao", "chao", "hi", "hello", "alo", "cam on", "thanks", "tam biet",
                    "bye")
        rest = re.sub(r"\b(" + "|".join(greeting) + r"|shop|ban|quan|ad|nha|nhe|nhieu|a)\b",
                      " ", m)
        if has(*greeting) and not rest.strip():
            return Intent(action="greet")
        if has("dia chi", "o dau"):
            return Intent(action="faq", faq_topic="address")
        if has("sdt", "so dien thoai", "hotline"):
            return Intent(action="faq", faq_topic="phone")
        if has("may gio", "gio mo cua", "mo cua", "dong cua"):
            return Intent(action="faq", faq_topic="online_order_hours")
        if (rec := self._recommend(m, has)) is not None:
            return rec

        size = None
        if found := re.search(r"\bsize\s*([sml])\b", m):
            size = found.group(1).upper()
            m = m[: found.start()] + " " + m[found.end():]
        if has("thanh phan", "gom", "co gi"):
            field = "ingredients"
        elif has("size gi", "nhung size", "may size", "co size nao"):
            field = "sizes"
        elif has("nong", "da", "lanh"):
            field = "temperature"
        elif has("con", "het", "con ban"):
            field = "availability"
        else:
            field = "price"
        query = " ".join(w for w in m.split() if w not in self.STOP)
        if not query:
            return Intent(action="ask_clarify")
        return Intent(action="search_menu", query=query, field=field, size=size)

    # Giai đoạn 2 — chỉ để chạy thử API trước khi có model v3. Luật caffeine ở trên đứng TRƯỚC.
    _BUDGET = re.compile(r"\b(duoi|it hon|re hon|toi da|khong qua|do lai|trong khoang)\s+"
                         r"(\d[\d.,]*\s*(?:k|nghin|ngan|chuc|d|dong)?)")
    _LTE = ("toi da", "khong qua", "do lai", "trong khoang")
    _NO_COFFEE = re.compile(r"\b(khong (co )?|khoi |ko |k )(ca phe|cafe|cf|coffee)\b")
    _LIKE = re.compile(r"\b(?:mon|loai|thich|uong) (tra sua|tra|cacao|matcha|tran chau)\b")

    def _recommend(self, m: str, has) -> Intent | None:
        budget = self._BUDGET.search(m)
        no_coffee = bool(self._NO_COFFEE.search(m))
        popular = has("ban chay", "best seller", "bestseller")
        cheaper = has("re hon") and not budget
        asks = has("goi y", "nen uong", "uong gi", "mon nao", "co mon", "tu van")
        if not (asks or budget or popular or cheaper):
            return None
        fields = {}
        if budget:
            fields["budget_text"] = budget.group(2).strip()
            fields["budget_op"] = "lte" if budget.group(1) in self._LTE else "lt"
        # bỏ cụm ngân sách trước: "tối đa" bỏ dấu thành "toi da" → chữ "da" không phải "đá"
        rest = re.sub(r"\btoi da\b", " ", self._BUDGET.sub(" ", m))
        word = lambda *keys: any(re.search(rf"\b{k}\b", rest) for k in keys)  # noqa: E731
        if word("mat", "da", "lanh", "giai nhiet"):
            fields["temp"] = "cold"
        elif word("nong", "am", "am bung"):
            fields["temp"] = "hot"
        if no_coffee:
            fields["no_coffee"] = True
        elif like := self._LIKE.search(m):
            fields["like"] = like.group(1)
        if popular:
            fields["popular"] = True
        if cheaper:
            fields["cheaper"] = True
        return Intent(action="recommend", **fields)


class OllamaLLM:
    """Gọi Ollama trên Kaggle qua tunnel; URL + token + model đọc từ file (llm_endpoint.py)."""

    def __init__(self, endpoints: EndpointFile, system_prompt: str = SYSTEM_PROMPT,
                 timeout: float = 5, client: httpx.Client | None = None):
        # p95 đo 09/12/2026 = 0,73 s, max 0,94 s (notes/latency_meow-intent.json); 5 s chừa chỗ cho
        # tunnel chập chờn. Quá hạn → AI_DOWN + nút chat với nhân viên.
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
