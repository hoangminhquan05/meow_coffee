"""Hợp đồng dữ liệu: JSON ý định (Lần gọi A) và body/response của API chat."""

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

Size = Literal["S", "M", "L", "default"]
FieldName = Literal["price", "availability", "sizes", "ingredients", "temperature"]
FaqTopic = Literal["address", "phone", "online_order_hours"]


class Intent(BaseModel):
    """Model CHỈ trả ý định; giá/thành phần luôn lấy từ Firestore, không từ model.

    Thứ tự trường = thứ tự khi in JSON (nhãn dataset). Trường mới luôn thêm ở CUỐI để nhãn cũ
    (giai đoạn 1) in ra y hệt.
    """

    model_config = ConfigDict(extra="forbid")
    action: Literal["search_menu", "faq", "greet", "ask_clarify", "handoff", "recommend"]
    query: Optional[str] = None
    size: Optional[Size] = None
    field: Optional[FieldName] = None
    # search_menu: khách nói rõ nóng/đá khi hỏi giá, size, còn bán ("atiso nóng giá sao") → backend
    # báo nếu món không có kiểu đó. Không dùng khi field=temperature (câu đó đã hỏi nóng/đá).
    # recommend: khách muốn món nóng/lạnh ("món gì mát mát") → lọc cứng.
    temp: Optional[Literal["hot", "cold"]] = None
    faq_topic: Optional[FaqTopic] = None
    # ---- recommend (giai đoạn 2) ----
    # Chép ĐÚNG chữ khách gõ ("30k", "35 nghìn", "3 chục"); backend đổi ra số (recommend.parse_budget).
    budget_text: Optional[str] = Field(None, max_length=40)
    budget_op: Optional[Literal["lt", "lte"]] = None  # "dưới" → lt, "tối đa" → lte; thiếu → lt
    no_coffee: Optional[bool] = None  # "không cà phê" (thành phần). KHÔNG dùng cho caffeine → handoff
    like: Optional[str] = Field(None, max_length=40)  # "món trà", "có trân châu": ưu tiên, không lọc cứng
    cheaper: Optional[bool] = None  # câu nối tiếp "rẻ hơn chút"
    popular: Optional[bool] = None  # "món nào bán chạy nhất" → mở sẵn tab Bán chạy


CLARIFY = Intent(action="ask_clarify")
RECOMMEND_ONLY = ("budget_text", "budget_op", "no_coffee", "like", "cheaper", "popular")


def checked(intent: Intent) -> Intent:
    """Kiểm tra chéo: thiếu trường bắt buộc thì coi như cần hỏi lại, không đoán.
    Trường thừa thì bỏ (không làm hỏng câu); cờ False / chuỗi rỗng → bỏ cho nhãn gọn một dạng."""
    if intent.action == "search_menu" and not ((intent.query or "").strip() and intent.field):
        return CLARIFY
    if intent.action == "faq" and not intent.faq_topic:
        return CLARIFY

    drop = {}
    if intent.action == "recommend":
        drop.update(query=None, field=None, faq_topic=None)
        for name in ("budget_text", "like"):
            value = getattr(intent, name)
            if value is not None and not value.strip():
                drop[name] = None
        for name in ("no_coffee", "cheaper", "popular"):
            if getattr(intent, name) is False:
                drop[name] = None
        if drop.get("budget_text", intent.budget_text) is None:
            drop["budget_op"] = None  # có toán tử mà không có ngân sách → bỏ
        elif intent.budget_op is None:
            drop["budget_op"] = "lt"  # không rõ "dưới" hay "tối đa" → chặt hơn (Q3)
    else:
        drop.update({name: None for name in RECOMMEND_ONLY})
        if intent.action != "search_menu" or intent.field == "temperature":
            drop["temp"] = None
    changes = {k: v for k, v in drop.items() if getattr(intent, k) != v}
    return intent.model_copy(update=changes) if changes else intent


PENDING_ID = r"^[A-Za-z0-9_-]{16,64}$"
Status = Literal["reply", "clarify", "handoff", "recommend"]


class Location(BaseModel):
    """Vị trí khách (giai đoạn 2) — chỉ dùng để xem thời tiết, không lưu, không log."""
    model_config = ConfigDict(extra="forbid")
    lat: float = Field(ge=-90, le=90, allow_inf_nan=False)
    lng: float = Field(ge=-180, le=180, allow_inf_nan=False)


class ChatRequest(BaseModel):
    # extra="forbid": client không được gửi uid / history — uid lấy từ token
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    message: str = Field(min_length=1, max_length=300)
    request_id: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    # ---- gợi ý món (giai đoạn 2) ----
    location: Optional[Location] = None
    location_skipped: Optional[bool] = None
    pending_id: Optional[str] = Field(None, pattern=PENDING_ID)  # từ câu trả lời ask_location


class Item(BaseModel):
    """Một thẻ món trong câu gợi ý; giá = size rẻ nhất thỏa điều kiện."""
    product_id: str
    name: str
    size: str
    price: int
    image_url: str = ""
    reason: str = ""


class Tabs(BaseModel):
    personal: list[Item] = []  # "Dành cho bạn" — rỗng = app ẩn tab
    popular: list[Item] = []  # "Bán chạy"


class Turn(BaseModel):
    status: Literal["reply", "clarify", "handoff", "recommend", "ask_location"]
    text: str
    created_at: str
    id: Optional[str] = None  # id cặp trong lịch sử; None nếu không lưu (AI lỗi / vừa xóa / ask_location)
    # chỉ khi status = recommend
    default_tab: Optional[Literal["personal", "popular"]] = None
    tabs: Optional[Tabs] = None
    # yếu tố THẬT SỰ có trong các thẻ "Dành cho bạn" → app viết dòng "Gợi ý dựa trên…"; [] = không viết
    based_on: Optional[list[Literal["weather", "purchases"]]] = None
    # chỉ khi status = ask_location: gửi lại câu hỏi kèm pending_id + location/location_skipped
    pending_id: Optional[str] = None


class WeatherNow(BaseModel):
    """POST /assistant/weather: thời tiết chỗ khách đang chọn, cho thanh vị trí của màn trợ lý."""
    temp_c: float
    rainy: bool
    description: Optional[str] = None  # "mưa nhẹ" (OpenWeatherMap lang=vi)


class HistoryItem(BaseModel):
    id: str
    user: str
    assistant: str
    status: Status
    created_at: str
    default_tab: Optional[Literal["personal", "popular"]] = None
    tabs: Optional[Tabs] = None
    based_on: Optional[list[Literal["weather", "purchases"]]] = None  # lượt lưu trước 12/12/2026 không có


class HistoryPage(BaseModel):
    items: list[HistoryItem]  # mới → cũ
    next_cursor: Optional[str] = None
