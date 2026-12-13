"""Công cụ model được gọi (cách D, 11/12/2026).

Model KHÔNG biết giá / size / thành phần / món còn bán — nó chọn 1 trong 5 công cụ và điền tham số;
code chạy công cụ trên dữ liệu thật (menu Firestore, recommend.py) rồi trả lời.

    tra_mon            hỏi về 1 món                     → câu mẫu (answers.py)
    goi_y              xin gợi ý / món bán chạy         → recommend.py (chạy trong main.chat: cần thời tiết, đơn hàng)
    thong_tin_quan     địa chỉ / số điện thoại / giờ    → câu mẫu
    phi_giao_hang      phí ship, giao tới đâu          → delivery.py (chạy trong main.chat: cần địa chỉ đã lưu)
    chuyen_nhan_vien   dị ứng, caffeine, sức khỏe, …    → câu mẫu + nút "Chat với nhân viên"

Tham số model gửi được kiểm tra bằng Pydantic; sai khuôn → BadCall → hỏi lại khách (KHÔNG báo "AI tạm nghỉ").
"""

import json
import re
from dataclasses import dataclass
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from . import answers, delivery
from .catalog import normalize
from .menu import Menu
from .recommend import Ask
from .schemas import Intent


class BadCall(ValueError):
    """Model gọi công cụ không có / tham số sai khuôn."""


class _Args(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    @model_validator(mode="before")
    @classmethod
    def _tidy(cls, data):
        """Model nhỏ hay gửi "" / "null" / "S" viết thường / true dạng chuỗi → dọn trước khi kiểm tra."""
        if not isinstance(data, dict):
            return data
        out = {}
        for k, v in data.items():
            if isinstance(v, str):
                v = v.strip()
                if v.lower() in ("", "null", "none"):
                    continue
                if k == "size":
                    v = v.upper()
                elif v.lower() in ("true", "false"):
                    v = v.lower() == "true"
                elif k in ("hoi", "nong_da", "so_voi_truoc", "chu_de", "dia_chi", "ly_do"):
                    v = v.lower()
            if v is None:
                continue
            out[k] = v
        return out


class TraMon(_Args):
    ten: str = Field(min_length=1, max_length=60)

    @model_validator(mode="after")
    def _spaces(self):
        # model hay bắt chước kiểu tên công cụ: "ca_phe_den" → "ca phe den" (đo 11/12/2026)
        self.ten = " ".join(self.ten.replace("_", " ").split())
        return self
    hoi: Literal["gia", "size", "thanh_phan", "nong_da", "con_ban", "vi", "tat_ca"] = "tat_ca"
    size: Optional[Literal["S", "M", "L"]] = None
    nong_da: Optional[Literal["nong", "da"]] = None


class GoiY(_Args):
    gia: Optional[str] = Field(None, max_length=40)
    nong_da: Optional[Literal["nong", "da"]] = None
    khong_ca_phe: bool = False
    loai: Optional[str] = Field(None, max_length=40)
    size: Optional[Literal["S", "M", "L"]] = None
    so_voi_truoc: Optional[Literal["re_hon", "dat_hon"]] = None
    ban_chay: bool = False

    @model_validator(mode="before")
    @classmethod
    def _compare_in_gia(cls, data):
        # model gốc có lúc để "dat_hon" vào gia thay vì so_voi_truoc (đo 11/12/2026) → chuyển đúng chỗ
        if isinstance(data, dict) and isinstance(data.get("gia"), str):
            key = normalize(data["gia"]).replace(" ", "_")
            if key in ("re_hon", "dat_hon"):
                data = {**data, "so_voi_truoc": data.get("so_voi_truoc") or key}
                data.pop("gia")
        return data

    def ask(self) -> Ask:
        return Ask(gia=self.gia, temp=_TEMP.get(self.nong_da), no_coffee=self.khong_ca_phe,
                   like=self.loai, size=self.size, popular=self.ban_chay,
                   compare={"re_hon": "cheaper", "dat_hon": "pricier"}.get(self.so_voi_truoc or ""))


class ThongTinQuan(_Args):
    chu_de: Literal["dia_chi", "so_dien_thoai", "gio_mo_cua"]


class PhiGiaoHang(_Args):
    km: Optional[str] = Field(None, max_length=40)
    dia_chi: Optional[Literal["nha", "cong_ty", "da_luu"]] = None
    noi: Optional[str] = Field(None, max_length=80)

    @model_validator(mode="before")
    @classmethod
    def _place_in_km(cls, data):
        # model có lúc để "quận 7" vào km (đo 13/12/2026); số trần 5 thay vì "5km" cũng nhận
        if isinstance(data, dict) and isinstance(data.get("km"), (int, float)) and not isinstance(data["km"], bool):
            data = {**data, "km": f"{data['km']}km"}
        if isinstance(data, dict) and isinstance(data.get("km"), str) and data["km"].strip() and not delivery.is_distance(data["km"]):
            data = {**data, "noi": data.get("noi") or data["km"]}
            data.pop("km")
        return data


class ChuyenNhanVien(_Args):
    ly_do: Literal["di_ung", "caffeine", "suc_khoe", "don_hang", "khieu_nai",
                   "ngoai_pham_vi"] = "ngoai_pham_vi"


ARGS: dict[str, type[_Args]] = {"tra_mon": TraMon, "goi_y": GoiY, "thong_tin_quan": ThongTinQuan,
                                "phi_giao_hang": PhiGiaoHang,
                                "chuyen_nhan_vien": ChuyenNhanVien}
_TEMP = {"nong": "hot", "da": "cold"}
_FIELD = {"gia": "price", "size": "sizes", "thanh_phan": "ingredients", "nong_da": "temperature",
          "con_ban": "availability"}
_FAQ = {"dia_chi": "address", "so_dien_thoai": "phone", "gio_mo_cua": "online_order_hours"}


@dataclass(frozen=True)
class Call:
    name: str
    args: _Args


def parse_call(name: str, arguments) -> Call:
    """Một lời gọi công cụ của model → Call đã kiểm tra; sai → BadCall."""
    model = ARGS.get(name)
    if model is None:
        raise BadCall(f"không có công cụ {name!r}")
    if isinstance(arguments, str):  # vài bản Ollama/model trả arguments dạng chuỗi JSON
        try:
            arguments = json.loads(arguments or "{}")
        except ValueError as e:
            raise BadCall("arguments không phải JSON") from e
    if not isinstance(arguments, dict):
        raise BadCall("arguments không phải object")
    try:
        return Call(name, model.model_validate(arguments))
    except ValidationError as e:
        raise BadCall(f"{name}: {e.errors()[0]['loc']} {e.errors()[0]['type']}") from e


# ---- công cụ trả lời bằng câu mẫu ---------------------------------------------------------

def run_simple(call: Call, menu: Menu) -> tuple[str, str]:
    """tra_mon / thong_tin_quan / chuyen_nhan_vien → (status, text). goi_y, phi_giao_hang chạy ở main.chat."""
    a = call.args
    if isinstance(a, ChuyenNhanVien):
        return "handoff", answers.HANDOFF
    if isinstance(a, ThongTinQuan):
        return answers.answer(Intent(action="faq", faq_topic=_FAQ[a.chu_de]), menu)
    if isinstance(a, TraMon):
        return _tra_mon(a, menu)
    raise BadCall(f"{call.name} không trả lời bằng câu mẫu")


def _tra_mon(a: TraMon, menu: Menu) -> tuple[str, str]:
    temp = _TEMP.get(a.nong_da)
    if a.hoi == "vi":
        return answers.taste(a.ten, menu)
    if a.hoi != "tat_ca":
        field = _FIELD[a.hoi]
        return answers.answer(Intent(action="search_menu", query=a.ten, field=field, size=a.size,
                                     temp=temp if field != "temperature" else None), menu)
    # "tat_ca": giá + nóng/đá + thành phần (tuần 2: model tự viết câu này từ dữ liệu)
    parts, status = [], "reply"
    for field in ("price", "temperature", "ingredients"):
        st, text = answers.answer(Intent(action="search_menu", query=a.ten, field=field, size=a.size,
                                         temp=temp if field == "price" else None), menu)
        if st == "clarify" or (field == "price" and "không có món" in text):
            return st, text  # không thấy món / nhiều món trùng tên → hỏi lại 1 lần, không lặp 3 câu
        status = "handoff" if st == "handoff" else status
        parts.append(text)
    return status, join(parts)


def join(texts: list[str]) -> str:
    """Nối nhiều câu trả lời mẫu: chỉ câu đầu giữ "Dạ, "."""
    out = []
    for i, t in enumerate(texts):
        t = t.strip()
        if i and t.startswith("Dạ, "):
            t = t[4:5].upper() + t[5:]
        out.append(t)
    return " ".join(out)


# ---- model trả lời thẳng (không gọi công cụ): chào hỏi, hỏi lại -----------------------------

MAX_REPLY = 200
# Câu model tự viết KHÔNG được nhắc món / loại đồ uống / giá / size / giờ: model gốc bịa "trà ô long nóng",
# "quán mở 7h00" khi không gọi công cụ (đo 11/12/2026). So sau khi bỏ dấu, theo nguyên từ.
_MENU_WORDS = re.compile(r"(?<!\w)(tra|ca phe|cafe|coffee|cf|sua|cacao|matcha|bac xiu|latte|cappuccino|"
                         r"espresso|flan|tran chau|dong|nghin|ngan|k|mo cua|dong cua|"
                         r"caffeine|cafein|nhan vien|ship|giao hang|phi giao)(?!\w)")  # "chuyển nhân viên" mà không gọi công cụ = nói dối
BAD_CALL = ("Dạ, mình chưa hiểu ý bạn. Bạn nói rõ giúp mình nhé, ví dụ: \"bạc xỉu giá bao nhiêu\", "
            "\"gợi ý món đá dưới 30k\".")
_DIGIT = re.compile(r"\d")


def safe_reply(text: str | None) -> tuple[str, str]:
    """Câu model tự viết khi KHÔNG gọi công cụ → (status, text). Có số, nhắc món / giá / giờ, quá dài,
    còn thẻ công cụ → không dùng (model không được tự nêu khi chưa tra) → hỏi lại bằng câu mẫu."""
    t = (text or "").strip()
    if (not t or len(t) > MAX_REPLY or _DIGIT.search(t) or "<" in t or "{" in t
            or _MENU_WORDS.search(normalize(t).replace("meow coffee", " "))):  # tên quán không tính
        return "clarify", answers.CLARIFY
    return "reply", t


# ---- định nghĩa công cụ gửi cho Ollama (/api/chat "tools") -----------------------------------

def _fn(name: str, description: str, properties: dict, required: list[str] | None = None) -> dict:
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": properties, "required": required or []}}}


TOOLS = [
    _fn("tra_mon", "Tra thông tin MỘT món trong menu quán (giá, size, thành phần, nóng/đá, còn bán không).", {
        "ten": {"type": "string", "description": "Tên món chép đúng như khách gõ. Khách nói 'món đó/nó' "
                                                  "thì lấy tên món trong hội thoại trước."},
        "hoi": {"type": "string", "enum": ["gia", "size", "thanh_phan", "nong_da", "con_ban", "tat_ca"],
                "description": "Khách hỏi gì: giá, các size, thành phần, có nóng/đá không, còn bán không; "
                               "hỏi chung về món hoặc nhiều thứ một lúc thì tat_ca."},
        "size": {"type": "string", "enum": ["S", "M", "L"],
                 "description": "Chỉ khi khách nói size (nhỏ=S, vừa=M, lớn=L)."},
        "nong_da": {"type": "string", "enum": ["nong", "da"],
                    "description": "Chỉ khi khách nói rõ uống nóng hay đá."},
    }, ["ten", "hoi"]),
    _fn("goi_y", "Gợi ý món: khách hỏi nên uống gì, xin gợi ý theo điều kiện, hoặc hỏi món bán chạy. "
                 "Chỉ điền điều kiện khách nói (kể cả điều kiện đã nói ở lượt gợi ý trước).", {
        "gia": {"type": "string", "description": "Cụm giá chép đúng chữ khách, giữ chữ dưới/trên/tối đa/từ/"
                                                 "khoảng: 'dưới 30k', 'trên 30 nghìn', 'từ 20 tới 30k'."},
        "nong_da": {"type": "string", "enum": ["nong", "da"],
                    "description": "da nếu khách muốn mát/đá/lạnh, nong nếu muốn nóng/ấm."},
        "khong_ca_phe": {"type": "boolean", "description": "true nếu khách không muốn cà phê."},
        "loai": {"type": "string", "description": "Loại khách thích, ngắn gọn: 'trà', 'trà sữa', 'cacao', "
                                                  "'có trân châu'."},
        "size": {"type": "string", "enum": ["S", "M", "L"]},
        "so_voi_truoc": {"type": "string", "enum": ["re_hon", "dat_hon"],
                         "description": "Câu nối tiếp lượt gợi ý: muốn rẻ hơn hoặc đắt hơn các món vừa gợi ý."},
        "ban_chay": {"type": "boolean", "description": "true nếu khách hỏi món bán chạy / best seller."},
    }),
    _fn("thong_tin_quan", "Địa chỉ, số điện thoại, giờ mở cửa / giờ nhận đơn của quán.", {
        "chu_de": {"type": "string", "enum": ["dia_chi", "so_dien_thoai", "gio_mo_cua"]},
    }, ["chu_de"]),
    _fn("chuyen_nhan_vien", "Chuyển cho nhân viên: dị ứng, caffeine, sức khỏe, độ ngọt, đặt hàng / đơn hàng / "
                            "thanh toán, khuyến mãi, khiếu nại, so sánh món, khách muốn gặp nhân viên, "
                            "hoặc câu ngoài phạm vi quán.", {
        "ly_do": {"type": "string",
                  "enum": ["di_ung", "caffeine", "suc_khoe", "don_hang", "khieu_nai", "ngoai_pham_vi"]},
    }, ["ly_do"]),
]

SYSTEM_PROMPT = (
    "Bạn là trợ lý của quán cà phê Meow Coffee, trả lời bằng tiếng Việt.\n"
    "Bạn KHÔNG biết giá, size, thành phần hay món nào còn bán: luôn gọi công cụ để lấy, không tự đoán.\n"
    "- Hỏi về một món → tra_mon.\n"
    "- Xin gợi ý, nên uống gì, món bán chạy → goi_y. Câu nối tiếp lượt gợi ý (\"có món nóng không\", "
    "\"rẻ hơn chút\", \"đắt hơn xíu\") thì giữ các điều kiện khách đã nói trước đó.\n"
    "- Địa chỉ, số điện thoại, giờ mở cửa → thong_tin_quan.\n"
    "- Dị ứng, caffeine, sức khỏe, độ ngọt, đơn hàng, thanh toán, khuyến mãi, khiếu nại, so sánh món, "
    "gặp nhân viên, ngoài phạm vi → chuyen_nhan_vien.\n"
    "- Chào hỏi, cảm ơn, tạm biệt → trả lời một câu ngắn, không gọi công cụ.\n"
    "- Không rõ khách hỏi món nào hay hỏi gì → hỏi lại một câu ngắn, không gọi công cụ.\n"
    "Không bao giờ tự nêu giá hay tên món khi chưa gọi công cụ."
)

# ---- công cụ phí giao: chỉ gửi khi cần --------------------------------------------------------
# meow-tools v1 được train với đúng 4 công cụ ở trên. Gửi thêm công cụ thứ 5 cho MỌI câu làm 4/254 câu val kém đi và không câu
# nào tốt lên (đo 13/12/2026), chủ yếu câu nối tiếp "giá mềm hơn". Vì vậy chỉ gửi khi đang nói chuyện giao
# hàng; câu khác gửi y hệt lúc train. Model vòng 2 dùng TOOLS_V2 bên dưới, luôn gửi đủ.

DELIVERY_TOOL = _fn("phi_giao_hang", "Phí giao hàng / phí ship, quán có giao hàng không, có giao tới chỗ khách không. "
                     "Khách hỏi chung (chưa nói ở đâu) thì gọi không cần tham số. "
                     "KHÔNG dùng khi khách đặt món ('giao 2 ly trà đào'): đó là chuyen_nhan_vien.", {
    "km": {"type": "string", "description": "Số km chép đúng chữ khách: '5km', '3 cây rưỡi', '800m'."},
    "dia_chi": {"type": "string", "enum": ["nha", "cong_ty", "da_luu"],
                "description": "Giao về nhà, công ty, hoặc địa chỉ khách đã lưu trong app."},
    "noi": {"type": "string", "description": "Tên nơi khách nói: 'quận 7', 'Hải Châu'."},
})

DELIVERY_TOOLS = [*TOOLS[:-1], DELIVERY_TOOL, TOOLS[-1]]
DELIVERY_PROMPT = SYSTEM_PROMPT.replace(
    "- Dị ứng, caffeine,", "- Phí giao hàng, phí ship, có giao tới không → phi_giao_hang.\n- Dị ứng, caffeine,")
_DELIVERY_WORDS = re.compile(r"\b(?:ships?|shipping|freeship|giao|van chuyen|(?:mang|dem|cho) (?:toi|den|ve|qua)|tan (?:noi|nha)|"
                             r"cach (?:quan|shop|day|do|cho)|may (?:km|cay)|\d+ ?(?:km|cay|ki)|\d{3,4} ?m)\b")


def about_delivery(message: str, history: list = ()) -> bool:
    """Câu này, hoặc lượt ngay trước, có nói chuyện giao hàng không ("vậy 8km thì sao", "còn về nhà mình")."""
    last = history[-1] if history else {}
    return (_DELIVERY_WORDS.search(normalize(message)) is not None
            or any(t.get("name") == "phi_giao_hang" for t in last.get("tools") or []))


# ---- bộ công cụ vòng 2 (dataset v6, meow-tools-v2) ----------------------------------------------
# Khác bộ trên: luôn gửi đủ 5 công cụ; tra_mon hỏi được VỊ của món; goi_y nhận vị muốn / vị tránh và "giá rẻ" không kèm số.
# Đổi chữ nào ở đây cũng phải sinh lại dataset v6 và train lại. KHÔNG sửa TOOLS / SYSTEM_PROMPT: v1 được train với đúng chữ đó.

TOOLS_V2 = [
    _fn("tra_mon", "Tra thông tin MỘT món trong menu quán (giá, size, thành phần, vị, nóng/đá, còn bán không).", {
        "ten": TOOLS[0]["function"]["parameters"]["properties"]["ten"],
        "hoi": {"type": "string", "enum": ["gia", "size", "thanh_phan", "nong_da", "con_ban", "vi", "tat_ca"],
                "description": "Khách hỏi gì: giá, các size, thành phần, có nóng/đá không, còn bán không, vị "
                               "(có ngọt / chua / đắng / béo không); hỏi chung về món thì tat_ca."},
        "size": TOOLS[0]["function"]["parameters"]["properties"]["size"],
        "nong_da": TOOLS[0]["function"]["parameters"]["properties"]["nong_da"],
    }, ["ten", "hoi"]),
    _fn("goi_y", TOOLS[1]["function"]["description"], {
        **TOOLS[1]["function"]["parameters"]["properties"],
        "gia": {"type": "string", "description": "Cụm giá chép đúng chữ khách, giữ chữ dưới/trên/tối đa/từ/khoảng: "
                                                 "'dưới 30k', 'từ 20 tới 30k'. Khách muốn giá rẻ mà không nói số: 'rẻ'."},
        "loai": {"type": "string", "description": "Loại hoặc vị khách thích, ngắn gọn: 'trà', 'trà sữa', 'có trân châu', 'ngọt', "
                                                  "'ít ngọt', 'trà chua'. Vị khách không thích: 'không đắng'."},
    }),
    TOOLS[2],
    DELIVERY_TOOL,
    _fn("chuyen_nhan_vien", "Chuyển cho nhân viên: dị ứng, caffeine, sức khỏe, đặt hàng / đơn hàng / thanh toán, "
                            "pha ngọt hơn hay bớt ngọt, khuyến mãi, khiếu nại, hỏi món nào ngon hơn, khách muốn gặp nhân viên, "
                            "hoặc câu ngoài phạm vi quán.", {
        "ly_do": TOOLS[3]["function"]["parameters"]["properties"]["ly_do"],
    }, ["ly_do"]),
]

SYSTEM_PROMPT_V2 = (
    "Bạn là trợ lý của quán cà phê Meow Coffee, trả lời bằng tiếng Việt.\n"
    "Bạn KHÔNG biết giá, size, thành phần, vị, phí giao hay món nào còn bán: luôn gọi công cụ để lấy, không tự đoán.\n"
    "- Hỏi về một món, kể cả vị của món → tra_mon. Hai món hoặc hai điều thì gọi hai lần.\n"
    "- Xin gợi ý, nên uống gì, thích hay tránh một vị, món bán chạy → goi_y. Câu nối tiếp lượt gợi ý (\"có món nóng không\", "
    "\"rẻ hơn chút\", \"đắt hơn xíu\") thì giữ các điều kiện khách đã nói trước đó.\n"
    "- Địa chỉ, số điện thoại, giờ mở cửa → thong_tin_quan.\n"
    "- Phí giao hàng, phí ship, có giao tới không → phi_giao_hang.\n"
    "- Dị ứng, caffeine, sức khỏe, đặt hàng, đơn hàng, thanh toán, khuyến mãi, khiếu nại, món nào ngon hơn, "
    "gặp nhân viên, ngoài phạm vi → chuyen_nhan_vien.\n"
    "- Chào hỏi, cảm ơn, tạm biệt → trả lời một câu ngắn, không gọi công cụ.\n"
    "- Không rõ khách hỏi món nào hay hỏi gì → hỏi lại một câu ngắn, không gọi công cụ.\n"
    "Không bao giờ tự nêu giá hay tên món khi chưa gọi công cụ."
)
V2_MODEL = "meow-tools-v2"


def toolset(message: str, history: list = (), model: str | None = None) -> tuple[list[dict], str]:
    """(danh sách công cụ, lời nhắc) gửi model cho câu này: đúng bộ mà model đó được train."""
    if (model or "").startswith(V2_MODEL):
        return TOOLS_V2, SYSTEM_PROMPT_V2
    return (DELIVERY_TOOLS, DELIVERY_PROMPT) if about_delivery(message, history) else (TOOLS, SYSTEM_PROMPT)
