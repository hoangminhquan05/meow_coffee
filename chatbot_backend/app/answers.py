"""Câu trả lời dựng từ câu mẫu cố định + dữ liệu thật (model không tự viết giá)."""

from . import catalog, tastes
from .menu import Menu
from .schemas import Intent

SIZE_ORDER = ("S", "M", "L", "default")
MAX_LISTED = 6

HANDOFF = "Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm \"Chat với nhân viên\" nhé."
HEALTH_TOO = "Còn uống có hợp với sức khỏe không thì bạn bấm \"Chat với nhân viên\" để hỏi kỹ hơn nhé."  # nối sau phần đã tra được
CLARIFY = ("Dạ, bạn nói rõ giúp mình món nào và muốn hỏi gì (giá, size, thành phần, "
           "nóng/đá, còn bán không) nhé.")
GREET = ("Dạ, Meow Coffee rất vui được hỗ trợ bạn! Bạn cần hỏi giá, size, thành phần, "
         "nóng/đá của món hay địa chỉ, giờ nhận đơn của quán cứ nhắn mình nhé.")
AI_DOWN = ("Dạ, trợ lý AI đang tạm nghỉ. Bạn bấm \"Chat với nhân viên\" để được hỗ trợ "
           "ngay nhé.")


def gemini_health_handoff(reason: str, *, check_sugar: bool, taste: str | None, follow_up: bool) -> str:
    """Chỉ dùng lý do của lưới và các ô đã kiểm tra. Nhân viên xác minh công thức, không tư vấn y tế."""
    if reason == "di_ung":
        return ("Dạ, mình chưa thể xác nhận món nào an toàn với tình trạng dị ứng của bạn. "
                "Bạn nhờ nhân viên kiểm tra nguyên liệu và việc dùng chung dụng cụ pha chế nhé.")
    if reason == "caffeine":
        return ("Dạ, mình chưa có số liệu về lượng caffeine trong từng món. "
                "Bạn có thể nhờ nhân viên kiểm tra món nào dùng trà, cà phê hoặc nguyên liệu khác chứa caffeine nhé.")
    if check_sugar:
        if taste:
            return (f"Dạ, món {taste} vẫn có thể chứa đường từ siro hoặc nguyên liệu pha sẵn. "
                    "Bạn nhờ nhân viên kiểm tra thành phần và xem món nào có thể pha không thêm đường nhé.")
        if follow_up:
            return ("Dạ, ngay cả khi pha không thêm đường, nguyên liệu có thể đã có đường sẵn. "
                    "Bạn nhờ nhân viên kiểm tra cả phần nguyên liệu pha sẵn nhé.")
        return ("Dạ, mình hiểu bạn cần kiêng đường. Mình chưa có thông tin về lượng đường trong từng món. "
                "Bạn nhờ nhân viên kiểm tra xem nguyên liệu nào đã có đường sẵn nhé.")
    if taste:
        return (f"Dạ, mình hiểu bạn đang tìm món {taste}. Mình chưa thể xác nhận món nào phù hợp với sức khỏe của bạn. "
                "Bạn nhờ nhân viên kiểm tra thành phần nhé.")
    return ("Dạ, mình chưa thể xác nhận món nào phù hợp với sức khỏe của bạn. "
            "Bạn có thể nhờ nhân viên kiểm tra thành phần và cách pha nhé.")


def money(value: int) -> str:
    """45000 → '45.000đ'."""
    return f"{int(value):,}".replace(",", ".") + "đ"


def _sizes(price: dict) -> list[str]:
    return [s for s in SIZE_ORDER if s in price]


def _listed(price: dict) -> str:
    """"S 15.000đ, M 20.000đ" """
    return ", ".join(f"{s} {money(price[s])}" for s in _sizes(price) if s != "default")


def _names(products: list[dict]) -> str:
    names = [p.get("name", "") for p in products[:MAX_LISTED]]
    more = len(products) - MAX_LISTED
    return ", ".join(names) + (f" và {more} món khác" if more > 0 else "")


TEMP_WORD = {"hot": "nóng", "cold": "đá"}
TEMP_ONLY = {"hot": "chỉ có nóng", "cold": "chỉ có đá (lạnh)"}


def _price(p: dict, size: str | None, name: str) -> tuple[str, str]:
    price = p.get("price") or {}
    sizes = _sizes(price)
    if not sizes:
        return "handoff", f"Dạ, quán chưa cập nhật giá của {name}. {HANDOFF}"
    if sizes == ["default"]:
        return "reply", f"Dạ, {name} giá {money(price['default'])} ạ."
    if size and size != "default":
        if size in price:
            return "reply", f"Dạ, {name} size {size} giá {money(price[size])} ạ."
        return "reply", f"Dạ, {name} không có size {size}, quán có các size: {_listed(price)} ạ."
    return "reply", f"Dạ, {name} có giá: {_listed(price)} ạ."


def _product(p: dict, intent: Intent) -> tuple[str, str]:
    name, field = p["name"], intent.field
    if field == "ingredients":
        items = [str(i).strip() for i in p.get("ingredients") or [] if str(i).strip()]
        if not items:
            return "handoff", (f"Dạ, quán chưa cập nhật thành phần của {name}. "
                               "Bạn chat với nhân viên để được hỗ trợ nhé.")
        return "reply", f"Dạ, {name} gồm: {', '.join(items)} ạ."
    if field == "temperature":
        text = {"hot": "chỉ có nóng", "cold": "chỉ có đá (lạnh)",
                "both": "có cả nóng và đá"}.get(p.get("temperature"))
        if not text:
            return "handoff", (f"Dạ, quán chưa cập nhật {name} uống nóng hay đá. "
                               "Bạn chat với nhân viên để được hỗ trợ nhé.")
        return "reply", f"Dạ, {name} {text} ạ."

    # price / sizes / availability: món đang tắt bán thì báo tạm hết
    if p.get("is_available") is False:
        return "reply", f"Dạ, {name} hiện đang tạm hết ạ."

    temp, kind = intent.temp, p.get("temperature")
    if temp and kind in TEMP_ONLY and kind != temp:  # "trà mãng cầu nóng" mà món chỉ có đá
        _, rest = _basic(p, intent, name)
        return "reply", (f"Dạ, {name} {TEMP_ONLY[kind]}, không có {TEMP_WORD[temp]} ạ. "
                         + rest.removeprefix("Dạ, "))
    label = f"{name} ({TEMP_WORD[temp]})" if temp and kind in (temp, "both") else name
    status, text = _basic(p, intent, label)
    if temp and kind not in ("hot", "cold", "both"):
        text += (f" Quán chưa ghi rõ {name} có {TEMP_WORD[temp]} không, "
                 "bạn hỏi nhân viên giúp mình nhé.")
    return status, text


def _basic(p: dict, intent: Intent, name: str) -> tuple[str, str]:
    """Trả lời giá / size / còn bán; `name` có thể kèm "(nóng)" / "(đá)"."""
    if intent.field == "availability":
        return "reply", f"Dạ, {name} vẫn đang bán ạ."
    if intent.field == "sizes":
        listed = _listed(p.get("price") or {})
        return "reply", f"Dạ, {name} có các size: {listed} ạ." if listed else f"Dạ, {name} chỉ có một cỡ ạ."
    return _price(p, intent.size, name)


def _hours(opened: str, closed: str) -> str:
    """Giờ mở cửa = giờ nhận đơn online (người dùng chốt 13/12/2026). Bằng nhau = mở cả ngày, như app."""
    if opened == closed:
        return "cả ngày"
    return f"từ {opened} đến {closed}" + (" hôm sau" if closed < opened else "")


def _faq(topic: str, shop: dict) -> tuple[str, str]:
    if topic == "address" and shop.get("address"):
        return "reply", f"Dạ, quán ở {shop['address']} ạ."
    if topic == "phone" and shop.get("phone"):
        return "reply", f"Dạ, số điện thoại của quán là {shop['phone']} ạ."
    if topic == "online_order_hours" and shop.get("open_time") and shop.get("close_time"):
        text = f"Dạ, quán mở cửa và nhận đơn online {_hours(shop['open_time'], shop['close_time'])} ạ."
        if shop.get("online_paused"):
            text += " Hiện quán đang tạm ngưng nhận đơn online."
        return "reply", text
    return "handoff", f"Dạ, quán chưa cập nhật thông tin này. {HANDOFF}"


def missing(name: str, products: list[dict]) -> str:
    """Không có món khách gọi: nói rõ, rồi giới thiệu món có tên gần nhất kèm giá thật."""
    near = catalog.nearest(name, products)
    if not near:
        return f"Dạ, quán không có món \"{name}\". Bạn xem lại tên món giúp mình nhé."

    def priced(p: dict) -> str:
        price = p.get("price") or {}
        sizes = _sizes(price)
        if not sizes:
            return p["name"]
        if len(near) > 1 or sizes == ["default"]:
            return f"{p['name']} ({'từ ' if len(sizes) > 1 else ''}{money(min(price[s] for s in sizes))})"
        return f"{p['name']} ({', '.join(f'{s} {money(price[s])}' for s in sizes)})"
    return f"Dạ, quán không có đúng món \"{name}\". Gần nhất trong menu có {', '.join(map(priced, near))}, bạn xem thử nhé."


def _find(name: str, menu: Menu) -> tuple[dict | None, tuple[str, str] | None]:
    """(món, None) khi chắc chắn một món; (None, câu trả lời) khi không thấy / mơ hồ."""
    found = catalog.match(name, menu.products())
    if not found:
        return None, ("reply", missing(name, menu.products()))
    if len(found) > 1:
        return None, ("clarify", f"Bạn muốn hỏi món nào: {_names(found)}?")
    return found[0], None


def taste(name: str, menu: Menu) -> tuple[str, str]:
    """Vị admin chọn cho món. Chưa chọn → chuyển nhân viên, không đoán từ thành phần."""
    p, other = _find(name, menu)
    if p is None:
        return other
    words = tastes.labels(p)
    if not words:
        return "handoff", (f"Dạ, quán chưa cập nhật vị của {p['name']}. "
                           "Bạn chat với nhân viên để được hỗ trợ nhé.")
    return "reply", f"Dạ, {p['name']} có vị {', '.join(words)} ạ."


def sour_and_stock(name: str, menu: Menu) -> tuple[str, str]:
    """"tra dao co chua": có vị chua không, và còn bán không."""
    p, other = _find(name, menu)
    if p is None:
        return other
    words = tastes.labels(p)
    stock = "Món hiện đang tạm hết ạ." if p.get("is_available") is False else "Món vẫn đang bán ạ."
    if not words:
        return "handoff", f"Dạ, quán chưa cập nhật vị của {p['name']}. {stock} Bạn chat với nhân viên để được hỗ trợ nhé."
    sour = "có vị chua ạ." if "chua" in words else f"không có vị chua, món có vị {', '.join(words)} ạ."
    return "reply", f"Dạ, {p['name']} {sour} {stock}"


def answer(intent: Intent, menu: Menu) -> tuple[str, str]:
    """Trả về (status, text) với status ∈ reply | clarify | handoff."""
    if intent.action == "handoff":
        return "handoff", HANDOFF
    if intent.action == "greet":
        return "reply", GREET
    if intent.action == "faq":
        return _faq(intent.faq_topic, menu.shop())
    if intent.action != "search_menu":
        return "clarify", CLARIFY

    p, other = _find(intent.query or "", menu)
    return other if p is None else _product(p, intent)
