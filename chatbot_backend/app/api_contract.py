"""Khuôn công cụ riêng cho model gọi qua API (LLM_MODE=api) và phần đổi qua lại với khuôn cũ của backend.

Model qua API điền từng ô có kiểu (loại món, thứ cần tránh, vị, bốn mức giá); `to_call` đổi về lời gọi cũ nên phần tra menu,
lọc món, tính phí giao không phải sửa. File này KHÔNG đọc câu khách. v2 không dùng gì ở đây: khuôn, lời dặn của v2 nằm ở tools.py.

TOOLS + PROMPT là mốc đã chấm ngày 28/12/2026. GEMINI_TOOLS bổ sung thời tiết và ngữ cảnh chuyển nhân viên.
Điểm của mốc cũ không áp dụng cho khuôn Gemini mới.
"""

import re
from copy import deepcopy
from dataclasses import replace
from typing import Optional

from pydantic import Field, ValidationError

from . import recommend, tastes, tools
from .recommend import normalize

TASTES = ["ngọt", "ít ngọt", "chua", "đắng", "béo", "thanh"]
_KEY = {label: key for key, label in tastes.LABELS.items()}
_TASTE_WORDS = {normalize(label): key for label, key in _KEY.items()}  # "chua" nằm trong `tranh` thì backend hiểu là vị
NO_DATA_TOPICS = ["wifi", "chỗ đậu xe", "đặt bàn", "thú cưng", "bánh", "đồ ăn", "chỗ ngồi", "chi nhánh", "khuyến mãi", "tuyển dụng",
                  "hình thức thanh toán", "thời gian giao hàng", "việc này"]
SMALL_TALK = ("noi_chuyen", "hoi_lai")  # model tự viết một câu, không tra gì
NO_DATA = "chua_co_thong_tin"
_SUGAR = {"duong", "nuoc duong"}
NO_SUGAR = "món không đường"  # menu chỉ ghi món ít ngọt và nguyên liệu, không ghi món nào không đường → nói thật là chưa có thông tin


def _s(description: str, **more) -> dict:
    return {"type": "string", "description": description, **more}


def _list(description: str, **more) -> dict:
    return {"type": "array", "items": {"type": "string", **more}, "description": description}


def _int(description: str) -> dict:
    return {"type": "integer", "description": description}


TOOLS = [
    tools._fn("tra_mon", "Tra dữ liệu thật của MỘT món. Hỏi nhiều món hoặc nhiều điều thì gọi nhiều lần.", {
        "ten": _s("Tên món đúng như trong menu. Khách gọi tắt, sai chính tả, hoặc nói 'món đó', 'cái thứ hai', 'cái giữa' thì đổi ra tên món. "
                  "Khách gọi một món không có trong menu thì chép tên khách nói."),
        "hoi": _s("Điều khách hỏi. Hỏi chung về món hoặc muốn biết hết: tat_ca.", enum=["gia", "size", "thanh_phan", "nong_da", "con_ban", "vi", "tat_ca"]),
        "size": _s("Chỉ điền khi khách nói size (nhỏ = S, vừa = M, lớn = L).", enum=["S", "M", "L"]),
        "nong_da": _s("Chỉ điền khi khách nói rõ nóng hay đá.", enum=["nong", "da"]),
    }, ["ten", "hoi"]),
    tools._fn("goi_y", "Tìm món theo điều kiện: khách xin gợi ý, hỏi có món nào thế này không, muốn đổi món, hỏi món bán chạy. Điền TẤT CẢ điều kiện còn hiệu lực, "
                       "gồm cả điều kiện khách nói ở các lượt trước mà chưa bỏ. Không tự thêm điều kiện khách không nói.", {
        "loai_mon": _list("Loại đồ uống khách muốn; nhiều loại nghĩa là loại nào cũng được. Ví dụ: trà, trà sữa, cà phê, cacao, matcha."),
        "co_nguyen_lieu": _list("Nguyên liệu bắt buộc phải có, mỗi phần tử một nguyên liệu. Ví dụ: xoài, trân châu."),
        "tranh": _list("Loại hoặc nguyên liệu khách không muốn. Ví dụ: sữa, trân châu, trà. Không muốn cà phê thì dùng khong_ca_phe."),
        "vi_muon": _list("Vị khách muốn.", enum=TASTES),
        "vi_tranh": _list("Vị khách không muốn.", enum=TASTES),
        "gia_duoi": _int("Đồng, MỘT ly. Giá phải nhỏ hơn số này ('dưới 30k')."),
        "gia_toi_da": _int("Đồng, MỘT ly. Giá không quá số này ('tối đa / tầm / có 30k'). Khách nói tổng tiền cho nhiều ly thì chia ra một ly."),
        "gia_tren": _int("Đồng, MỘT ly. Giá phải lớn hơn số này ('trên 30k')."),
        "gia_toi_thieu": _int("Đồng, MỘT ly. Giá từ số này trở lên."),
        "xep_gia": _s("Khách muốn rẻ (re) hoặc món đắt nhất (dat_nhat) mà không nói số tiền.", enum=["re", "dat_nhat"]),
        "so_voi_truoc": _s("Khách muốn rẻ hơn / đắt hơn các món VỪA gợi ý.", enum=["re_hon", "dat_hon"]),
        "nong_da": _s("da nếu muốn đá / mát / lạnh, nong nếu muốn nóng / ấm.", enum=["nong", "da"]),
        "khong_ca_phe": {"type": "boolean", "description": "true nếu khách không muốn cà phê."},
        "size": _s("Chỉ điền khi khách nói size.", enum=["S", "M", "L"]),
        "ban_chay": {"type": "boolean", "description": "true nếu khách hỏi món bán chạy, món nhiều người uống."},
        "mon_khac": {"type": "boolean", "description": "true nếu khách muốn món KHÁC các món vừa gợi ý."},
    }),
    tools.TOOLS[2],  # thong_tin_quan
    tools.DELIVERY_TOOL,
    tools._fn(NO_DATA, "Khách hỏi điều về quán mà không công cụ nào khác trả lời được.", {
        "chu_de": _s("Chủ đề gần nhất; không có chủ đề hợp thì 'việc này'.", enum=NO_DATA_TOPICS)}, ["chu_de"]),
    tools._fn("chuyen_nhan_vien", "Mời nhân viên hỗ trợ. Dùng khi khách nói về dị ứng, bệnh, thuốc, mang thai, cho con bú, trẻ nhỏ, mất ngủ hay khó chịu vì caffeine, hoặc hỏi "
                                  "uống có sao không; khi khách đặt món, hỏi đơn hàng, thanh toán, khiếu nại, muốn pha khác đi, hoặc muốn gặp người thật.", {
        "ly_do": tools.TOOLS[3]["function"]["parameters"]["properties"]["ly_do"]}, ["ly_do"]),
    tools._fn("noi_chuyen", "CHỈ khi khách chào, cảm ơn, tạm biệt hoặc nói chuyện phiếm mà không hỏi gì. Có hỏi về món hay về quán thì dùng công cụ khác, kể cả khi đã nói ở lượt trước.", {
        "cau": _s("Một câu ngắn, thân thiện. Không nhắc tên món, giá, con số.")}, ["cau"]),
    tools._fn("hoi_lai", "Thật sự không đoán được khách cần gì.", {"cau": _s("Một câu hỏi ngắn. Không nhắc tên món, giá, con số.")}, ["cau"]),
]

GEMINI_TOOLS = deepcopy(TOOLS)
_GEMINI_PARAMS = {t["function"]["name"]: t["function"]["parameters"] for t in GEMINI_TOOLS}
_GEMINI_PARAMS["goi_y"]["properties"]["theo_thoi_tiet"] = {
    "type": "boolean",
    "description": "true khi khách muốn gợi ý theo thời tiết hiện tại nơi họ ở. Quán tự hỏi vị trí và xem thời tiết. "
                   "Không tự đoán nóng/đá hay điền ban_chay nếu khách không yêu cầu.",
}
_GEMINI_PARAMS["chuyen_nhan_vien"]["properties"].update({
    "kiem_tra_duong": {
        "type": "boolean",
        "description": "Chỉ với ly_do=suc_khoe. Điền true khi khách cần kiêng đường, kiểm soát đường huyết hoặc nói về tiểu đường. "
                       "Sở thích uống ít ngọt đơn thuần không cần chuyển nhân viên.",
    },
    "vi_uu_tien": _s("Khi chuyển vì sức khỏe, ghi vị khách nói rõ là muốn uống ở lượt này. Bỏ trống nếu chỉ nói vị cần tránh.",
                     enum=TASTES),
})

PROMPT = """Bạn là trợ lý nhắn tin của quán cà phê Meow Coffee. Việc của bạn là hiểu khách rồi gọi đúng công cụ; quán sẽ tự viết câu trả lời từ dữ liệu thật.

Menu hiện có (chỉ tên món, theo nhóm):
{menu}

Cách làm:
- Bạn KHÔNG biết giá, size, thành phần, vị, phí giao, giờ mở cửa hay món nào còn bán. Luôn gọi công cụ, không tự nói.
- Khách hay gõ không dấu, viết tắt, sai phím. Đoán theo menu và theo cuộc trò chuyện, đừng hỏi lại khi đã đoán được.
- Một câu có nhiều việc thì gọi đủ công cụ cho từng việc.
- Các món vừa gợi ý được đánh số [1], [2]... theo thứ tự khách nhìn thấy.
- Câu nối tiếp thì giữ điều kiện cũ; khách đổi ý hoặc bỏ điều kiện nào thì chỉ đổi điều kiện đó.
- Khách nói chuyện sức khỏe: gọi chuyen_nhan_vien, và vẫn gọi công cụ cho phần hỏi thông tin món. Lượt sau khách hỏi chuyện bình thường thì trả lời bình thường, không chuyển nhân viên nữa. Không thích một thứ thì không phải chuyện sức khỏe.
- Luôn gọi ít nhất một công cụ. Khách hỏi lại điều vừa nói thì tra lại, không trả lời theo trí nhớ."""


def prompt(products: list[dict]) -> str:
    groups: dict[str, list[str]] = {}
    for p in products:
        groups.setdefault(p.get("category") or "Khác", []).append(p["name"])
    return PROMPT.format(menu="\n".join(f"- {g}: {', '.join(sorted(n))}" for g, n in sorted(groups.items())))


class GoiYApi(tools.GoiY):
    """Các cờ riêng của API và điều kiện ghép từ nhiều ô."""
    gia: Optional[str] = Field(None, max_length=80)
    loai: Optional[str] = Field(None, max_length=200)
    mon_khac: bool = False
    theo_thoi_tiet: bool = False
    khong_duong: bool = False  # main.suggest bỏ món có ghi đường trong nguyên liệu

    def ask(self) -> recommend.Ask:
        return replace(super().ask(), weather_requested=self.theo_thoi_tiet)


# ---- kiểm tra lời gọi: sai khuôn thì báo, không âm thầm bỏ ô sai rồi trả lời như thường ----------

_PARAMS = {t["function"]["name"]: t["function"]["parameters"] for t in TOOLS}
_TYPES = {"string": str, "integer": int, "boolean": bool, "array": list}
_SAME_SIDE = (("gia_duoi", "gia_toi_da"), ("gia_tren", "gia_toi_thieu"))


def check(name: str, args, *, gemini: bool = False) -> dict:
    """Tham số đã kiểm tra (bỏ ô null). Công cụ / ô / giá trị lạ, sai kiểu, ô trống, thiếu ô bắt buộc, hai ô nói ngược nhau → BadCall.
    Lỗi chỉ nêu tên ô, không chép giá trị: giá trị có thể là chữ của khách."""
    spec = (_GEMINI_PARAMS if gemini else _PARAMS).get(name)
    if spec is None:
        raise tools.BadCall("công cụ lạ")
    if not isinstance(args, dict):
        raise tools.BadCall(f"{name}: arguments không phải object")
    args = {k: v for k, v in args.items() if v is not None}
    for k, v in args.items():
        p = spec["properties"].get(k)
        if p is None:
            raise tools.BadCall(f"{name}: có ô lạ")
        kind = (str, int, float) if k == "km" else _TYPES[p["type"]]  # km: 5 thay vì "5km", tools.PhiGiaoHang đọc được
        if not isinstance(v, kind) or isinstance(v, bool) != (p["type"] == "boolean"):
            raise tools.BadCall(f"{name}: ô {k} sai kiểu")
        if p["type"] == "integer" and v <= 0:
            raise tools.BadCall(f"{name}: ô {k} phải lớn hơn 0")
        if p["type"] == "array" and not all(isinstance(x, str) for x in v):
            raise tools.BadCall(f"{name}: ô {k} sai kiểu")
        if any(isinstance(x, str) and not x.strip() for x in (v if isinstance(v, list) else [v])):
            raise tools.BadCall(f"{name}: ô {k} trống")
        allowed = p.get("enum") or p.get("items", {}).get("enum")
        if allowed and not set(v if isinstance(v, list) else [v]) <= set(allowed):
            raise tools.BadCall(f"{name}: ô {k} có giá trị ngoài danh sách")
    if missing := [k for k in spec["required"] if k not in args]:
        raise tools.BadCall(f"{name}: thiếu {', '.join(missing)}")
    if any(a in args and b in args for a, b in _SAME_SIDE) or set(args.get("vi_muon") or ()) & set(args.get("vi_tranh") or ()):
        raise tools.BadCall(f"{name}: hai ô trái nhau")
    lo, hi = _bounds(args)
    if lo and hi and (lo > hi or lo == hi and ("gia_tren" in args or "gia_duoi" in args)):
        raise tools.BadCall(f"{name}: khoảng giá ngược")
    return args


def ignored(name: str, args: dict) -> list[str]:
    """Ô đúng khuôn mà backend chưa làm được → ghi nhật ký. Hiện có một: "rẻ nhất dưới 30k", backend lọc theo số tiền, chưa xếp giá."""
    return ["xep_gia"] if name == "goi_y" and "xep_gia" in args and _price({**args, "xep_gia": None}) else []


def unsure(name: str, args: dict) -> list[str]:
    """Điều khách muốn mà dữ liệu quán không xác nhận được → câu trả lời nói rõ là chưa có thông tin, rồi mới đưa món gần nhất."""
    return [NO_SUGAR] if name == "goi_y" and _suggest_args(args).get("khong_duong") else []


# ---- khuôn mới → khuôn cũ --------------------------------------------------------------------

def _bounds(a: dict) -> tuple[int | None, int | None]:
    return a.get("gia_tren") or a.get("gia_toi_thieu"), a.get("gia_duoi") or a.get("gia_toi_da")


def _price(a: dict) -> str | None:
    lo, hi = _bounds(a)
    over, under = "trên" if a.get("gia_tren") else "từ", "dưới" if a.get("gia_duoi") else "tối đa"
    if lo and hi:
        return f"{over} {lo} {'đến' if (over, under) == ('từ', 'tối đa') else under} {hi}"
    if hi:
        return f"{under} {hi}"
    if lo:
        return f"{'trên' if a.get('gia_tren') else 'tối thiểu'} {lo}"
    return {"re": "rẻ", "dat_nhat": "đắt nhất"}.get(a.get("xep_gia"))


# Model gộp nhiều thứ vào một phần tử ("sữa, trân châu") → tách, đúng những chữ nối mà recommend._JOIN cắt khi đọc lại
_AND = r"[,;&+]|(?<!\w)(?:và|với|lẫn)(?!\w)"
_OR = r"/|(?<!\w)(?:hoặc|hay)(?!\w)"
_SAME = ("nong_da", "khong_ca_phe", "size", "so_voi_truoc", "ban_chay", "mon_khac")  # hai khuôn giống nhau


def _suggest_args(a: dict) -> dict:
    def words(key: str, cut: str) -> list[str]:
        out = []
        for x in a.get(key) or []:
            parts = [" ".join(p.split()) for p in re.split(cut, x.lower())]
            if not any(parts):  # chỉ có dấu ngăn / chữ nối: "/", "và"
                raise tools.BadCall(f"goi_y: ô {key} trống")
            out += [p for p in parts if p]
        return out

    either = f"{_AND}|{_OR}"  # tránh A hoặc B = tránh cả hai; loai_mon vốn là "một trong các loại"
    kinds, needs, avoid = words("loai_mon", either), words("co_nguyen_lieu", _AND), words("tranh", either)
    out = {k: a[k] for k in _SAME if a.get(k)}
    if a.get("theo_thoi_tiet"):
        out["theo_thoi_tiet"] = True
    if any(normalize(x) in recommend.COFFEE_WORDS for x in avoid):
        out["khong_ca_phe"], avoid = True, [x for x in avoid if normalize(x) not in recommend.COFFEE_WORDS]
    tastes_wanted = set(a.get("vi_muon") or ())
    if any(normalize(x) in _SUGAR for x in avoid):  # "không đường" để nguyên thì backend chỉ hiểu là ít ngọt mà vẫn nói với khách "món không đường"
        out["khong_duong"], avoid = True, [x for x in avoid if normalize(x) not in _SUGAR]
        tastes_wanted |= set() if "ngọt" in tastes_wanted else {"ít ngọt"}
    want = ([" hoặc ".join(kinds)] if kinds else []) + needs + [t for t in TASTES if t in tastes_wanted]
    out["loai"] = ", ".join(want + [f"không {x}" for x in [t for t in TASTES if t in (a.get("vi_tranh") or ())] + avoid])
    out["gia"] = _price(a)
    _read_back(out, a, kinds, needs, avoid, tastes_wanted)
    return {k: v for k, v in out.items() if v}


def _read_back(out: dict, a: dict, kinds: list[str], needs: list[str], avoid: list[str], tastes_wanted: set[str]) -> None:
    """Khuôn cũ là chữ, backend phải đọc lại chữ đó → đọc thử ngay, khác ý model thì BadCall. Không có bước này thì `tranh: ["vị chua"]`
    thành "không vị chua" và backend đi tìm món CHUA."""
    got_want, got_avoid, got_kinds, got_not = recommend.like_parts(out["loai"])

    def key(word: str) -> str:
        text = normalize(word)
        return recommend.expand(" ".join(tastes._FILLER.sub(" ", text).split()) if got_want or got_avoid else text)  # có vị thì backend bỏ chữ đệm

    want = {_KEY[t] for t in tastes_wanted}
    no = {_KEY[t] for t in a.get("vi_tranh") or ()}
    rest = []
    for x in avoid:
        if (word := normalize(x)) in _TASTE_WORDS:
            no.add(_TASTE_WORDS[word])
        else:
            rest.append(key(x))
    meant = want, no, [[key(x) for x in kinds]] * bool(kinds) + [[key(y) for y in re.split(_OR, x)] for x in needs], rest
    if (got_want, got_avoid, got_kinds, got_not) != meant:
        raise tools.BadCall("goi_y: backend đọc điều kiện khác ý model")
    lo, hi = _bounds(a)
    if lo or hi:
        r = recommend.parse_price_range(out["gia"])
        if r is None or (r.lo, r.lo_op == "gt", r.hi, r.hi_op == "lt") != (lo, "gia_tren" in a, hi, "gia_duoi" in a):
            raise tools.BadCall("goi_y: backend đọc giá khác ý model")


def to_call(name: str, args: dict) -> tools.Call:
    """Lời gọi đã qua `check` → Call backend đang chạy."""
    if name == "chuyen_nhan_vien" and ("kiem_tra_duong" in args or "vi_uu_tien" in args):
        # Ngữ cảnh chỉ dùng để diễn đạt ở lượt này, giữ nguyên công cụ và lịch sử của backend.
        args = {k: v for k, v in args.items() if k not in ("kiem_tra_duong", "vi_uu_tien")}
    if name != "goi_y":
        return tools.parse_call(name, args)
    try:
        return tools.Call(name, GoiYApi.model_validate(_suggest_args(args)))
    except ValidationError as e:
        raise tools.BadCall(f"goi_y: {e.errors()[0]['loc']} {e.errors()[0]['type']}") from e


# ---- khuôn cũ (lịch sử đã lưu, kể cả lượt của v2) → khuôn mới ------------------------------------

_DEFAULTS = {"tra_mon": {"hoi": "tat_ca"}, "chuyen_nhan_vien": {"ly_do": "ngoai_pham_vi"}}  # lịch sử không lưu ô trùng giá trị mặc định


def from_history(name: str, args: dict, products: list[dict], *, gemini: bool = False) -> dict:
    if name != "goi_y":
        return {**_DEFAULTS.get(name, {}), **args}
    out = {k: args[k] for k in _SAME if args.get(k)}
    if gemini and args.get("theo_thoi_tiet"):
        out["theo_thoi_tiet"] = True
    want_t, avoid_t, want, avoid = recommend.like_parts(args.get("loai"))
    if args.get("khong_duong"):  # trả đúng điều khách nói; "ít ngọt" là phần _suggest_args tự thêm
        want_t, avoid = want_t - {"less_sweet"}, ["duong", *avoid]
    menu_words = " ".join(normalize(f"{p['name']} | {p.get('category')} |") for p in products)

    def marks(word: str) -> str:
        return recommend.with_marks(word, products) or word

    for group in want:  # có trong tên món / tên nhóm → loại món; còn lại là nguyên liệu
        if "loai_mon" not in out and (len(group) > 1 or re.search(rf"(?<!\w){re.escape(group[0])}(?!\w)", menu_words)):
            out["loai_mon"] = [marks(x) for x in group]
        else:
            out.setdefault("co_nguyen_lieu", []).extend(marks(x) for x in group)
    lists = {"tranh": [marks(x) for x in avoid], "vi_muon": [t for t in TASTES if _KEY[t] in want_t], "vi_tranh": [t for t in TASTES if _KEY[t] in avoid_t]}
    out |= {k: v for k, v in lists.items() if v}
    if r := recommend.parse_price_range(args.get("gia")):
        if r.hi:
            out["gia_duoi" if r.hi_op == "lt" else "gia_toi_da"] = r.hi
        if r.lo:
            out["gia_tren" if r.lo_op == "gt" else "gia_toi_thieu"] = r.lo
    elif recommend.is_cheap(args.get("gia")):
        out["xep_gia"] = "re"
    elif recommend.is_priciest(args.get("gia")):
        out["xep_gia"] = "dat_nhat"
    return out
