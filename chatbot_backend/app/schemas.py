"""Hợp đồng dữ liệu: JSON ý định (Lần gọi A) và body/response của API chat."""

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

Size = Literal["S", "M", "L", "default"]
FieldName = Literal["price", "availability", "sizes", "ingredients", "temperature"]
FaqTopic = Literal["address", "phone", "online_order_hours"]


class Intent(BaseModel):
    """Model CHỈ trả ý định; giá/thành phần luôn lấy từ Firestore, không từ model."""

    model_config = ConfigDict(extra="forbid")
    action: Literal["search_menu", "faq", "greet", "ask_clarify", "handoff"]
    query: Optional[str] = None
    size: Optional[Size] = None
    field: Optional[FieldName] = None
    # Khách nói rõ nóng/đá khi hỏi giá, size, còn bán ("atiso nóng giá sao") → backend báo
    # nếu món không có kiểu đó. Không dùng khi field=temperature (câu đó đã hỏi nóng/đá).
    temp: Optional[Literal["hot", "cold"]] = None
    faq_topic: Optional[FaqTopic] = None


CLARIFY = Intent(action="ask_clarify")


def checked(intent: Intent) -> Intent:
    """Kiểm tra chéo: thiếu trường bắt buộc thì coi như cần hỏi lại, không đoán."""
    if intent.action == "search_menu" and not ((intent.query or "").strip() and intent.field):
        return CLARIFY
    if intent.action == "faq" and not intent.faq_topic:
        return CLARIFY
    if intent.temp and (intent.action != "search_menu" or intent.field == "temperature"):
        return intent.model_copy(update={"temp": None})  # thừa → bỏ, không làm hỏng câu
    return intent


class ChatRequest(BaseModel):
    # extra="forbid": client không được gửi uid / history — uid lấy từ token
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    message: str = Field(min_length=1, max_length=300)
    request_id: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")


class Turn(BaseModel):
    status: Literal["reply", "clarify", "handoff"]
    text: str
    created_at: str
    id: Optional[str] = None  # id cặp trong lịch sử; None nếu không lưu (AI lỗi / vừa xóa lịch sử)


class HistoryItem(BaseModel):
    id: str
    user: str
    assistant: str
    status: Literal["reply", "clarify", "handoff"]
    created_at: str


class HistoryPage(BaseModel):
    items: list[HistoryItem]  # mới → cũ
    next_cursor: Optional[str] = None
