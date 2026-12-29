"""Phí giao hàng (app/delivery.py + công cụ phi_giao_hang). Địa chỉ và tọa độ ở đây là giả."""

import logging

import httpx
import pytest

from app import answers, delivery, tools
from app.delivery import RoadDistance, by_km, by_saved, general, is_distance, parse_km, rates
from app.tools import BadCall, PhiGiaoHang, parse_call, safe_reply
from tests.test_main_tools import call, make, send  # noqa: F401 — `make` là fixture

FEE = {"enabled": True, "base_km": 3, "base_fee": 15000, "per_km": 5000}
SHOP = {"shipping_fee": FEE, "max_delivery_km": 7.0, "min_order_value": 20000, "location": {"lat": 10.0, "lng": 106.0}}
HOME = {"label": "home", "location": {"lat": 10.01, "lng": 106.0}, "is_default": True}
WORK = {"label": "work", "location": {"lat": 10.05, "lng": 106.0}, "is_default": False}


def road(km, real=True):
    return lambda start, end: (km, real)


@pytest.mark.parametrize("text, km", [
    ("5km", 5), ("5 km", 5), ("5", 5), ("tầm 5 cây", 5), ("5 cây số", 5), ("5 ki lô mét", 5), ("2,5km", 2.5), ("2.5 km", 2.5),
    ("3 cây rưỡi", 3.5), ("3km rưỡi", 3.5), ("ba cây rưỡi", 3.5), ("năm cây", 5), ("nửa cây", 0.5), ("1km2", 1.2),
    ("1km500", 1.5), ("800m", 0.8), ("500 mét", 0.5), ("1.500m", 1.5), ("5-6km", 6), ("5 đến 6 km", 6), ("5km tới 6km", 6),
])
def test_parse_km(text, km):
    assert parse_km(text) == pytest.approx(km) and is_distance(text)


@pytest.mark.parametrize("text", [None, "", "gần đây", "0km"])
def test_parse_km_nothing(text):
    assert parse_km(text) is None


@pytest.mark.parametrize("text", ["quận 7", "12 Lê Lợi", "Hải Châu", "số 5 Mỹ Đình", "phường 3"])
def test_place_names_are_not_distances(text):
    assert not is_distance(text)
    assert parse_call("phi_giao_hang", {"km": text}).args == PhiGiaoHang(noi=text)


def test_call_arguments():
    assert parse_call("phi_giao_hang", {"km": 5}).args.km == "5km"
    assert parse_call("phi_giao_hang", {"km": "", "dia_chi": "NHA"}).args == PhiGiaoHang(dia_chi="nha")
    assert parse_call("phi_giao_hang", {}).args == PhiGiaoHang()
    with pytest.raises(BadCall):
        parse_call("phi_giao_hang", {"dia_chi": "truong"})


@pytest.mark.parametrize("km, fee", [(0.5, 15000), (3, 15000), (3.04, 20000), (4, 20000), (4.2, 25000), (5, 25000), (7, 35000)])
def test_fee_same_as_checkout(km, fee):
    """Cùng số với worker/src/orders/rules.ts shippingFee và ShippingFeeConfig.feeFor."""
    assert rates(SHOP).fee(km) == fee
    assert answers.money(fee) in by_km(km, SHOP)[1]


def test_defaults_when_settings_missing():
    """Thiếu trường → cùng mặc định với app và worker: phí tắt, 7 km, đơn từ 50.000đ."""
    r = rates({})
    assert (r.enabled, r.base_km, r.base_fee, r.per_km, r.max_km, r.min_order) == (False, 3, 15000, 5000, 7, 50000)
    assert rates({"shipping_fee": {"enabled": "true", "base_km": "x"}, "max_delivery_km": None}) == r


def test_answers_by_km():
    assert by_km(5, SHOP) == ("reply", f"Dạ, cách quán 5 km thì phí giao hàng là 25.000đ ạ. Đơn giao cần từ 20.000đ tiền món. {delivery.RECHECK}")
    assert "tiền món" not in by_km(5, {**SHOP, "min_order_value": 0})[1] and "tiền món" not in by_km(10, SHOP)[1]
    assert by_km(10, SHOP)[1] == "Dạ, quán chỉ giao trong 7 km nên chưa giao tới chỗ cách quán 10 km được ạ."
    assert "7,1 km" in by_km(7.04, SHOP)[1]  # không ghi "chỉ giao trong 7 km nên không tới chỗ cách 7 km"
    free = {**SHOP, "shipping_fee": {**FEE, "enabled": False}}
    assert "miễn phí giao hàng" in by_km(5, free)[1] and "15.000đ" not in general(free)[1]
    assert "tạm ngưng" in by_km(5, {**SHOP, "online_paused": True})[1]


def test_general_rates_follow_settings():
    text = general(SHOP)[1]
    assert all(x in text for x in ("Dạ, quán có giao hàng trong 7 km", "15.000đ cho 3 km đầu", "mỗi km thêm 5.000đ", "từ 20.000đ", "mấy km"))
    changed = general({**SHOP, "shipping_fee": {**FEE, "base_fee": 18000}, "min_order_value": 0})[1]
    assert "18.000đ" in changed and "nhận đơn từ" not in changed
    assert "mỗi km thêm" not in general({**SHOP, "max_delivery_km": 3})[1]


def test_saved_address():
    assert by_saved("nha", SHOP, [WORK, HOME], road(4.2))[1] == \
        "Dạ, địa chỉ Nhà bạn đã lưu (mặc định) cách quán 4,2 km, phí giao hàng là 25.000đ ạ. Đơn giao cần từ 20.000đ tiền món."
    assert "địa chỉ Công ty" in by_saved("cong_ty", SHOP, [WORK, HOME], road(1))[1]
    assert "địa chỉ Nhà" in by_saved("da_luu", SHOP, [WORK, HOME], road(1))[1]  # mặc định
    assert "khoảng 1 km" in by_saved("nha", SHOP, [HOME], road(1, False))[1]
    assert "chưa giao tới được" in by_saved("nha", SHOP, [HOME], road(9))[1]


def test_saved_address_missing():
    text = by_saved("cong_ty", SHOP, [HOME], road(1))[1]  # không lặng lẽ tính cho địa chỉ khác
    assert text.startswith("Dạ, bạn chưa lưu địa chỉ Công ty. Địa chỉ Nhà bạn đã lưu")
    assert "chưa lưu địa chỉ nào" in by_saved("nha", SHOP, [], road(1))[1]
    assert "chưa lưu địa chỉ nào" in by_saved("nha", SHOP, [{"label": "home", "location": None}], road(1))[1]
    for text in (by_saved("nha", SHOP, None, road(1))[1], by_saved("nha", {**SHOP, "location": None}, [HOME], road(1))[1]):
        assert "chưa xem được" in text and "mấy km" in text


def test_road_distance_and_fallback(caplog):
    seen = []

    def ok(request):
        seen.append(str(request.url))
        return httpx.Response(200, json={"code": "Ok", "routes": [{"distance": 4200}]})

    caplog.set_level(logging.INFO)
    assert RoadDistance(httpx.Client(transport=httpx.MockTransport(ok)))((10.0, 106.0), (10.01, 106.02)) == (4.2, True)
    assert "106.0,10.0;106.02,10.01" in seen[0]  # OSRM nhận lng,lat
    for bad in (httpx.Response(503), httpx.Response(200, json={"code": "NoRoute"}), httpx.Response(200, text="x")):
        km, real = RoadDistance(httpx.Client(transport=httpx.MockTransport(lambda _r, b=bad: b)))((10.0, 106.0), (10.1, 106.0))
        assert not real and km == pytest.approx(11.12 * 1.3, rel=0.01)
    assert "106.0" not in caplog.text and "10.01" not in caplog.text  # tọa độ khách không vào log


def test_hours_open_and_close(menu):
    def hours(opened, closed):
        menu.set_shop({"open_time": opened, "close_time": closed})
        from app.schemas import Intent
        return answers.answer(Intent(action="faq", faq_topic="online_order_hours"), menu)[1]
    assert hours("07:00", "22:00") == "Dạ, quán mở cửa và nhận đơn online từ 07:00 đến 22:00 ạ."
    assert "đến 02:00 hôm sau" in hours("17:00", "02:00")
    assert "cả ngày" in hours("00:00", "00:00")


def test_model_may_not_talk_about_delivery_without_tool():
    assert safe_reply("Dạ, quán có giao hàng tận nơi ạ!")[0] == "clarify"


@pytest.mark.parametrize("message", [
    "cách quán 5km ship bao nhiêu", "phí ship sao", "quán có giao hàng không", "giao toi quan 7 k", "vậy 8km thì sao",
    "quan co mang toi cho minh khong", "nhà mình cách đó 4 cây", "shop có giao tận nơi ko", "freeship k"])
def test_delivery_tool_is_offered(message):
    assert tools.toolset(message) == (tools.DELIVERY_TOOLS, tools.DELIVERY_PROMPT)


@pytest.mark.parametrize("message", ["giá mềm hơn chút được không", "món sang hơn", "bạc xỉu giá sao", "chỗ mình 30 độ uống gì",
                                     "gợi ý món dưới 30k", "quán đóng cửa mấy giờ", "shop ơi có món nào mát"])
def test_other_questions_are_sent_as_trained(message):
    """Câu không nói giao hàng: đúng 4 công cụ + lời nhắc lúc train → điểm không đổi."""
    assert tools.toolset(message) == (tools.TOOLS, tools.SYSTEM_PROMPT)


def test_delivery_follow_up_keeps_the_tool():
    before = [{"user": "ship nhiêu", "assistant": "…", "tools": [{"name": "phi_giao_hang", "args": {}}]}]
    assert tools.about_delivery("còn về nhà mình", before)
    assert not tools.about_delivery("gợi ý món trà", before + [{"user": "x", "assistant": "y"}])
    assert "phi_giao_hang" in tools.DELIVERY_PROMPT and "phi_giao_hang" not in tools.SYSTEM_PROMPT


# ---- qua API -----------------------------------------------------------------------------------

def test_chat_by_km_and_combined(make, menu):
    menu.set_shop({**menu.shop(), **SHOP})
    client, _ = make(call("phi_giao_hang", km="5km"), call("phi_giao_hang", noi="quận 7"), call("phi_giao_hang"))
    with client:
        r = send(client, "cách quán 5km ship bao nhiêu")
        assert r["status"] == "reply" and "25.000đ" in r["text"] and r["id"]
        assert "tên nơi" in send(client, "ship tới quận 7")["text"]
        assert "mỗi km thêm" in send(client, "phí ship sao")["text"]


def test_chat_saved_address_reads_only_own_uid(make, menu):
    menu.set_shop({**menu.shop(), **SHOP})
    asked = []
    client, _ = make(call("phi_giao_hang", dia_chi="nha"),
                     addresses=lambda uid: asked.append(uid) or [HOME], distance=road(2))
    with client:
        r = send(client, "ship về nhà mình bao nhiêu")
        assert asked == ["uid-A"] and "15.000đ" in r["text"]
        assert "10.01" not in str(client.get("/assistant/history", headers={"Authorization": "Bearer token-A"}).json())


def test_chat_place_is_not_answered_with_saved_home(make, menu):
    menu.set_shop({**menu.shop(), **SHOP})
    step = call("phi_giao_hang", dia_chi="nha", noi="quận 7")
    client, _ = make(step, step, step, addresses=lambda _uid: [HOME], distance=road(2))
    with client:
        for q in ("ở quận 7 có ship k", "ship quận 7 nha"):
            assert "tên nơi" in send(client, q)["text"]
        assert "địa chỉ Nhà" in send(client, "nhà mình ở quận 7 có giao không")["text"]


@pytest.mark.parametrize("message, kind", [
    ("giao hàng mất bao lâu", "only"), ("giao mat may phut", "only"), ("ship có lâu không", "only"),
    ("khi nào giao tới", "only"), ("ship 5km bao nhiêu phút", "only"), ("5km ship nhiêu tiền, bao lâu tới", "also"),
    ("phí ship bao nhiêu, giao nhanh không", "also"),
    ("ship 3 cây rưỡi mất bao lâu, nhiu tiềng", "also"), ("giao 3km nhiu, bao lâu tới", "also"), ("giao bao lâu, 1 tiếng không", "only"), ("cách quán 5km ship bao nhiêu", None),
    ("quán có giao hàng không", None), ("ship về nhà mình thì nhiêu", None), ("giao tối đa mấy km", None),
])
def test_time_question(message, kind):
    assert delivery.time_question(message) == kind


def test_chat_delivery_time_is_not_answered_with_fee(make, menu):
    menu.set_shop({**menu.shop(), **SHOP})
    client, _ = make(call("phi_giao_hang"), call("phi_giao_hang", km="5km"))
    with client:
        assert send(client, "giao hàng mất bao lâu")["text"] == \
            "Dạ, mình chỉ hỗ trợ tính phí giao hàng, không báo được thời gian giao ạ."
        both = send(client, "5km ship nhiêu tiền, bao lâu tới")["text"]
        assert "25.000đ" in both and "không báo được thời gian" in both


def test_chat_copied_km_is_dropped(make, menu):
    """Model chép "5km" của lượt trước vào câu "ship về nhà mình" (thấy với model thật 13/12/2026)."""
    menu.set_shop({**menu.shop(), **SHOP})
    client, _ = make(call("phi_giao_hang", km="5km", dia_chi="nha"), call("phi_giao_hang", km="5km", dia_chi="nha"),
                     addresses=lambda _uid: [HOME], distance=road(2))
    with client:
        assert "15.000đ" in send(client, "ship về nhà mình thì nhiêu")["text"]
        assert "25.000đ" in send(client, "nhà mình cách 5km ship nhiêu")["text"]


def test_chat_saved_address_read_error(make, menu):
    menu.set_shop({**menu.shop(), **SHOP})

    def broken(_uid):
        raise RuntimeError("Firestore")
    client, _ = make(call("phi_giao_hang", dia_chi="nha"), addresses=broken, distance=road(2))
    with client:
        r = send(client, "ship về nhà mình bao nhiêu")
        assert r["status"] == "reply" and "chưa xem được" in r["text"]
