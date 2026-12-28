"""Gợi ý món (giai đoạn 2). Bước 1: nhận biết 'có cà phê' theo thành phần, trên menu chụp thật."""

import copy
import json
from pathlib import Path

import pytest
from conftest import FRUIT_TEAS, load_products

from app import catalog, said
from app.llm import Decision
from app.menu import with_fruit_tea
from app.recommend import has_coffee
from app.tools import parse_call

SNAPSHOT = Path(__file__).resolve().parents[1] / "fixtures" / "menu_snapshot.json"


@pytest.fixture(scope="module")
def menu():
    """Menu chụp + 2 món giả thiếu dữ liệu (thêm ở đây, KHÔNG sửa fixture: fixture gắn với dataset đã train)."""
    products = load_products()
    fake = copy.deepcopy([p for p in products if p["name"] == "Trà Atiso"][0])
    no_temp = {**fake, "id": "fake-no-temp", "name": "Trà thử thiếu nóng đá"}
    no_temp.pop("temperature")
    blank = {**fake, "id": "fake-blank", "name": "Trà thử thành phần rỗng", "ingredients": ["", "  "]}
    return {p["name"]: p for p in products + [no_temp, blank]}


COFFEE = ["Bạc Xỉu", "Bạc xỉu kem muối", "Cappuccino", "Cà phê kem trứng", "Cà phê muối",
          "Cà phê sữa", "Cà phê đen"]


def test_coffee_by_ingredients_not_category(menu):
    assert [n for n, p in menu.items() if has_coffee(p)] == sorted(COFFEE, key=list(menu).index)
    # Nằm trong danh mục "Cà phê" nhưng không có cà phê
    assert has_coffee(menu["Cacao dầm flan"]) is False
    assert has_coffee(menu["Cacao kem sữa"]) is False
    # "1 ít cốt cà phê", "Cà phê Espresso", "Bột cà phê nguyên chất"
    assert has_coffee(menu["Bạc xỉu kem muối"]) and has_coffee(menu["Cappuccino"])
    assert has_coffee(menu["Cà phê đen"])


def test_missing_ingredients_is_unknown(menu):
    assert has_coffee(menu["Trà lựu đỏ"]) is None  # cố ý thiếu từ giai đoạn 1
    assert has_coffee(menu["Trà thử thành phần rỗng"]) is None
    assert "temperature" not in menu["Trà thử thiếu nóng đá"]


@pytest.mark.parametrize("ingredient, expected", [
    ("Cafe phin", True), ("COFFEE beans", True), ("espresso shot", True), ("Cold Brew", True),
    ("Cốt cà phê", True), ("ca phe", True),
    ("Bột cacao", False), ("Trà olong", False), ("cafeteria syrup", False),  # nguyên từ, không khớp nửa chừng
])
def test_keywords(ingredient, expected):
    assert has_coffee({"ingredients": [ingredient]}) is expected


# ---- Bước 2: hợp đồng Intent cho recommend ------------------------------------------------

from pydantic import ValidationError  # noqa: E402

from app.recommend import parse_budget  # noqa: E402
from app.schemas import Intent, checked  # noqa: E402


def _dump(**kw):
    return checked(Intent(**kw)).model_dump(exclude_none=True)


def test_recommend_basic_labels_round_trip():
    for label in ('{"action":"recommend","temp":"cold","budget_text":"30k","budget_op":"lt"}',
                  '{"action":"recommend","no_coffee":true,"like":"trà"}',
                  '{"action":"recommend","popular":true}', '{"action":"recommend"}'):
        intent = checked(Intent.model_validate_json(label))
        assert intent.model_dump_json(exclude_none=True) == label


def test_phase1_labels_print_exactly_as_before():
    """Trường mới thêm ở cuối → nhãn giai đoạn 1 (dataset đã train) in ra y hệt."""
    label = '{"action":"search_menu","query":"trà đào","size":"L","field":"price","temp":"cold"}'
    assert checked(Intent.model_validate_json(label)).model_dump_json(exclude_none=True) == label


def test_budget_op_defaults_to_lt_and_needs_budget():
    assert _dump(action="recommend", budget_text="30k")["budget_op"] == "lt"
    assert _dump(action="recommend", budget_text="30k", budget_op="lte")["budget_op"] == "lte"
    assert "budget_op" not in _dump(action="recommend", budget_op="lte")
    assert _dump(action="recommend", budget_text="   ", budget_op="lt") == {"action": "recommend"}


def test_recommend_drops_search_fields_and_false_flags():
    got = _dump(action="recommend", query="trà đào", field="price", faq_topic="phone",
                no_coffee=False, cheaper=False, popular=False, like=" ")
    assert got == {"action": "recommend"}
    assert _dump(action="recommend", temp="hot", size="L") == {"action": "recommend", "size": "L",
                                                               "temp": "hot"}


def test_recommend_fields_dropped_on_other_actions():
    assert _dump(action="handoff", budget_text="30k", no_coffee=True, popular=True) == {
        "action": "handoff"}
    got = _dump(action="search_menu", query="trà đào", field="price", like="trà", cheaper=True)
    assert got == {"action": "search_menu", "query": "trà đào", "field": "price"}


def test_recommend_rejects_wrong_types():
    with pytest.raises(ValidationError):
        Intent(action="recommend", budget_op="<")
    with pytest.raises(ValidationError):
        Intent(action="recommend", budget_text="x" * 41)


@pytest.mark.parametrize("text, expected", [
    ("30k", 30000), ("30K", 30000), ("30 k", 30000), ("30 nghìn", 30000), ("30 ngàn", 30000),
    ("30 nghin", 30000), ("30 cành", 30000), ("30.000", 30000), ("30.000đ", 30000),
    ("30,000", 30000), ("30000 đồng", 30000), ("30.000 vnđ", 30000), ("30000", 30000),
    ("30", 30000), ("3 chục", 30000), ("3 chục nghìn", 30000), ("25k5", 25500),
    ("25.5k", 25500), ("1 trăm", 100000), ("dưới 30k", 30000),
])
def test_parse_budget(text, expected):
    assert parse_budget(text) == expected


@pytest.mark.parametrize("text", [None, "", "abc", "hai mươi nghìn", "0", "2 triệu", "30tr"])
def test_parse_budget_unreadable_is_none(text):
    assert parse_budget(text) is None


# ---- Bước 3: lọc ràng buộc cứng + xếp hạng 1 tab ------------------------------------------

from app.recommend import Ask, Thresholds, Weather, _likes, describe, recommend  # noqa: E402


@pytest.fixture(scope="module")
def products(menu):
    return list(menu.values())


@pytest.fixture(scope="module")
def ids(menu):
    return {name: p["id"] for name, p in menu.items()}


def ask_from(budget_text=None, budget_op=None, temp=None, no_coffee=False, like=None, size=None,
             cheaper=False, pricier=False, popular=False, gia=None) -> Ask:
    """Viết test theo tên trường cũ (giai đoạn 2) → Ask của công cụ goi_y (cách D).
    budget_text + budget_op → cụm giá như khách nói ("dưới 30k" / "tối đa 30k"); gia= truyền thẳng cụm giá."""
    if gia is None and budget_text is not None:
        gia = ("tối đa " if budget_op == "lte" else "dưới ") + budget_text
    return Ask(gia=gia, temp=temp, no_coffee=no_coffee, like=like, size=size, popular=popular,
               compare="cheaper" if cheaper else "pricier" if pricier else None)


def rec(products, **kw):
    """kw: điều kiện (xem ask_from); `counts` = số ly bán chạy (tham số `popular` của recommend())."""
    extra = {k: kw.pop(k) for k in ("weather", "purchases", "previous", "thresholds") if k in kw}
    if "counts" in kw:
        extra["popular"] = kw.pop("counts")
    return recommend(products, ask_from(**kw), **extra)


def names(items):
    return [i["name"] for i in items]


def all_items(r):
    return r.personal + r.popular


def test_budget_lt_excludes_equal_price_lte_keeps_it(products):
    # Cà phê đen S = 15.000đ là món rẻ nhất
    lt = rec(products, budget_text="15.5k")
    assert all(i["price"] < 15500 for i in all_items(lt))
    assert rec(products, budget_text="15k", budget_op="lt").status == "clarify"
    lte = rec(products, budget_text="15k", budget_op="lte")
    assert lte.status == "recommend" and all(i["price"] <= 15000 for i in all_items(lte))
    assert {"Cà phê đen", "Trà gừng mật ong"} == set(names(all_items(lte)))


def test_no_coffee_uses_ingredients(products, menu):
    r = rec(products, no_coffee=True, counts={})
    shown = names(all_items(r))
    assert not set(shown) & set(COFFEE)
    assert "Trà lựu đỏ" not in shown and "Trà thử thành phần rỗng" not in shown  # thiếu thành phần
    # Cacao nằm trong danh mục "Cà phê" nhưng không có cà phê → vẫn được gợi ý
    budget = rec(products, no_coffee=True, budget_text="23k", like="cacao")
    assert "Cacao kem sữa" in names(all_items(budget)) or "Cacao dầm flan" in names(all_items(budget))


def test_temp_filter_keeps_both_drops_missing(products, menu):
    cold = all_items(rec(products, temp="cold", budget_text="100k"))
    assert all(menu[n]["temperature"] in ("cold", "both") for n in names(cold))
    hot = all_items(rec(products, temp="hot", budget_text="100k"))
    assert all(menu[n]["temperature"] in ("hot", "both") for n in names(hot))
    assert "Trà thử thiếu nóng đá" not in names(cold) + names(hot)


def test_sold_out_never_shown(products, ids):
    # Trà vải đang tạm hết dù bán chạy nhất và khách hay mua
    r = rec(products, weather=Weather(34), purchases={ids["Trà vải"]: 9},
            counts={ids["Trà vải"]: 999})
    assert "Trà vải" not in names(all_items(r))


def test_size_constraint_and_cheapest_fitting_size(products):
    r = rec(products, size="L", budget_text="27k", budget_op="lte")
    assert all(i["size"] == "L" and i["price"] <= 27000 for i in all_items(r))
    r = rec(products, budget_text="100k")
    assert all(i["size"] == "S" or i["name"] == "Trà sữa olong kem nhãn" for i in all_items(r))


ANY = "100k"  # ngân sách bao hết menu: một điều kiện "không lọc gì" để ra tab Dành cho bạn


def test_one_tab_per_answer(products, ids):
    kw = dict(weather=Weather(26), purchases={ids["Trà mãng cầu"]: 3},
              counts={ids["Trà mãng cầu"]: 60, ids["Cà phê sữa"]: 120, ids["Bạc Xỉu"]: 50,
                      ids["Trà sữa hạt dẻ"]: 40})
    # hỏi chung chung, trời dễ chịu (26 °C) → chỉ tab Bán chạy, đúng thứ tự số ly; lịch sử mua không dùng
    general = rec(products, **kw)
    assert general.personal == [] and general.default_tab == "popular"
    assert names(general.popular)[:4] == ["Cà phê sữa", "Trà mãng cầu", "Bạc Xỉu", "Trà sữa hạt dẻ"]
    assert [i["reason"] for i in general.popular[:4]] == [f"bán {n} ly trong 30 ngày qua"
                                                      for n in (120, 60, 50, 40)]
    assert general.text == "Dạ, món bán chạy của quán:"
    # nói rõ điều kiện → chỉ tab Dành cho bạn
    personal = rec(products, budget_text=ANY, **kw)
    assert personal.popular == [] and personal.default_tab == "personal" and len(personal.personal) == 5
    assert personal.personal[0]["name"] == "Trà mãng cầu"
    assert personal.text == "Dạ, món dưới 100.000đ cho bạn:"
    assert general.constraints["tab"] == "popular" and personal.constraints["tab"] == "personal"


def test_general_question_follows_clear_weather(products, ids):
    """16/12/2026: hỏi chung chung mà trời rõ nóng / lạnh → tab Dành cho bạn xếp theo thời tiết."""
    counts = {ids["Cà phê sữa"]: 120, ids["Bạc Xỉu"]: 50}
    hot_day = rec(products, weather=Weather(33), purchases={ids["Trà mãng cầu"]: 3}, counts=counts)
    assert hot_day.default_tab == "personal" and hot_day.popular == [] and len(hot_day.personal) == 5
    assert hot_day.text == "Dạ, trời đang 33°C, mình gợi ý theo thời tiết chỗ bạn nhé:"
    assert hot_day.personal[0]["name"] == "Trà mãng cầu"  # món đá + khách hay mua
    assert hot_day.personal[0]["reason"].startswith("trời đang 33°C, món đá cho mát")
    assert "weather" in hot_day.based_on and hot_day.constraints["tab"] == "personal"
    assert "đá" not in hot_day.text and "nóng" not in hot_day.text  # model không chép thành điều kiện

    cold_day = rec(products, weather=Weather(18))
    assert cold_day.default_tab == "personal" and cold_day.personal[0]["name"] == "Trà gừng mật ong"
    assert cold_day.text == "Dạ, trời đang 18°C, mình gợi ý theo thời tiết chỗ bạn nhé:"
    rain = rec(products, weather=Weather(25, rainy=True))
    assert rain.default_tab == "personal" and rain.text == "Dạ, trời đang mưa, mình gợi ý theo thời tiết chỗ bạn nhé:"

    # trời dễ chịu / không đọc được thời tiết / hỏi đích danh món bán chạy → Bán chạy như cũ
    for r in (rec(products, weather=Weather(26), counts=counts), rec(products, counts=counts),
              rec(products, popular=True, weather=Weather(33), counts=counts)):
        assert r.default_tab == "popular" and r.personal == [] and r.text == "Dạ, món bán chạy của quán:"

    # "rẻ hơn" sau lượt theo thời tiết → giữ tab Dành cho bạn, vẫn xếp theo thời tiết
    cheaper = rec(products, cheaper=True, previous=hot_day.constraints, weather=Weather(33))
    assert cheaper.default_tab == "personal"
    assert all(i["price"] < hot_day.constraints["min_price"] for i in cheaper.personal)


def test_weather_may_apply():
    from app.recommend import Constraints, weather_may_apply
    none = Constraints()
    assert weather_may_apply(ask_from(), none)  # hỏi chung chung
    assert weather_may_apply(ask_from(budget_text="40k"), none)
    assert not weather_may_apply(ask_from(temp="cold"), Constraints(temp="cold"))  # khách đã nói đá
    assert not weather_may_apply(ask_from(popular=True), none)
    assert not weather_may_apply(ask_from(), Constraints(cheap=True))  # xếp theo giá
    assert not weather_may_apply(ask_from(), Constraints(priciest=True))
    assert not weather_may_apply(ask_from(cheaper=True), none, {"tab": "popular", "min_price": 30000})
    assert weather_may_apply(ask_from(cheaper=True), none, {"tab": "personal", "min_price": 30000})


def test_weather_first_then_purchases(products, ids):
    hot = rec(products, budget_text=ANY, weather=Weather(18), purchases={ids["Trà mãng cầu"]: 5})
    assert hot.personal[0]["name"] == "Trà gừng mật ong"  # chỉ nóng → lên đầu dù khách hay mua món đá
    assert "Trà mãng cầu" not in names(hot.personal)
    cold = rec(products, budget_text=ANY, weather=Weather(33), purchases={ids["Trà mãng cầu"]: 5})
    assert cold.personal[0]["name"] == "Trà mãng cầu"
    assert cold.personal[0]["reason"] == "trời đang 33°C, món đá cho mát, bạn hay gọi món này"
    rain = rec(products, budget_text=ANY, weather=Weather(25, rainy=True))
    assert rain.personal[0]["reason"] == "trời đang mưa, uống nóng cho ấm"


def test_liked_kind_is_a_filter(products, menu, ids):
    # trời lạnh + khách hay mua Bạc Xỉu, nhưng hỏi "món trà" → món trà lên trước
    r = rec(products, like="trà", weather=Weather(18), purchases={ids["Bạc Xỉu"]: 5})
    assert names(r.personal)[:3] == ["Trà gừng mật ong", "Trà Atiso", "Trà Đào Cam Sả"] and len(r.personal) == 5
    assert all(_likes(menu[n], "trà") for n in names(r.personal))
    # chỉ có 1 món đúng loại → 1 thẻ, không chèn cà phê vào dưới tên "món trà"
    few = rec([menu["Trà Atiso"], menu["Bạc Xỉu"], menu["Cà phê sữa"]], like="trà",
              purchases={ids["Bạc Xỉu"]: 5})
    assert names(few.personal) == ["Trà Atiso"]


def test_popular_tab_keeps_only_the_liked_kind(products, menu, ids):
    r = rec(products, like="trà", popular=True, counts={ids["Cà phê sữa"]: 120, ids["Trà mãng cầu"]: 5})
    assert names(r.popular) == ["Trà mãng cầu"] + names(r.popular)[1:]
    assert all(_likes(menu[n], "trà") for n in names(r.popular))


@pytest.mark.parametrize("like", ["ngọt", "chua", "béo béo", "sinh tố"])
def test_unknown_kind_is_said_and_dropped(products, ids, like):
    """Máy thật 13/12/2026: "có món nào ngọt không" → "món ngọt thì…" mà có cả Cà phê đen."""
    sold = rec(products, like=like, counts={ids["Cà phê đen"]: 9})
    assert sold.text == "Dạ, mình chưa tìm được món đúng ý bạn. Bạn xem thử món bán chạy của quán nhé:"
    plain = rec(products, like=like)
    assert plain.text == "Dạ, mình chưa tìm được món đúng ý bạn. Bạn xem thử vài món khác của quán nhé:"
    ruled = rec(products, like=like, temp="cold", budget_text="30k")
    assert "Bạn xem thử món đá dưới 30.000đ của quán nhé:" in ruled.text
    for r in (sold, plain, ruled):
        assert r.status == "recommend" and all_items(r) and "like" not in r.constraints
        assert like not in r.text and all(like not in i["reason"] for i in all_items(r))


def test_kind_that_exists_but_not_at_that_price(products):
    """Có trà sữa nhưng không có trà sữa dưới 20k → nói rõ, không đưa Cà phê đen 15k dưới tên "món trà sữa"."""
    r = rec(products, like="trà sữa", budget_text="20k")
    assert r.status == "clarify" and not all_items(r)
    assert "không có món trà sữa dưới 20.000đ" in r.text and "Món trà sữa rẻ nhất là" in r.text


def test_cheaper_stays_in_the_liked_kind(products, menu):
    """"món trà" → "rẻ hơn" tới hết: mọi thẻ vẫn là trà, câu chốt nói "món trà rẻ nhất"."""
    r = rec(products, like="trà")
    for _ in range(10):
        r, before = rec(products, cheaper=True, previous=r.constraints), r
        if r.status != "recommend":
            break
        assert all(_likes(menu[n], "trà") for n in names(all_items(r)))
    low = min(v for p in products if _likes(p, "trà") and p.get("is_available") is not False
              for v in p["price"].values() if isinstance(v, int) and v > 0)
    assert before.constraints["min_price"] == low
    assert f"{money(low)} mình vừa gợi ý đã là món trà rẻ nhất" in r.text


def test_customer_temp_beats_weather(products):
    r = rec(products, temp="cold", weather=Weather(15), purchases={})
    assert r.default_tab == "personal" and len(r.personal) == 5  # nói "đá" là điều kiện → tab cá nhân
    assert all("ấm" not in i["reason"] for i in all_items(r))


def test_thresholds_configurable(products):
    r = rec(products, budget_text=ANY, weather=Weather(28), thresholds=Thresholds(cold_min=27, hot_max=20))
    assert "món đá cho mát" in r.personal[0]["reason"]
    neutral = rec(products, budget_text=ANY, weather=Weather(26))  # 26 °C trung lập
    assert neutral.personal and all("trời" not in i["reason"] for i in neutral.personal)


def test_no_hints_about_weather_or_first_order(products, ids):
    new = rec(products, counts={ids["Cà phê sữa"]: 3})
    assert new.personal == [] and new.default_tab == "popular" and len(new.popular) == 5
    with_rule = rec(products, budget_text=ANY)  # khách mới, không thời tiết → vẫn có tab cá nhân
    assert with_rule.default_tab == "personal" and len(with_rule.personal) == 5
    for r in (new, with_rule):
        assert "đặt thử đơn" not in r.text and "thời tiết" not in r.text


def test_popular_tab_without_sales_data_does_not_claim_best_seller(products):
    plain = rec(products, counts={})  # quán chưa có số ly / đọc lỗi → xếp theo tên
    assert plain.default_tab == "popular" and plain.text == "Dạ, mình gợi ý cho bạn nhé:"
    assert all(i["reason"] == "" for i in plain.popular)
    asked = rec(products, popular=True, temp="cold", counts={})
    assert asked.default_tab == "popular" and asked.text == "Dạ, món đá cho bạn:"
    assert not plain.sold and not asked.sold  # main.py dựa vào cờ này để không ghi "bán chạy"


def test_popular_flag_opens_popular_tab(products, ids):
    r = rec(products, popular=True, temp="cold", weather=Weather(33), purchases={ids["Trà ổi hồng"]: 1},
            counts={ids["Trà mãng cầu"]: 5})
    assert r.default_tab == "popular" and r.personal == [] and len(r.popular) == 1
    assert r.text == "Dạ, món đá bán chạy của quán:" and r.sold
    assert all("trời" not in i["reason"] and "bạn" not in i["reason"] for i in r.popular)


def test_text_states_constraints_for_followups(products):
    r = rec(products, temp="cold", no_coffee=True, budget_text="30k")
    assert r.text.startswith("Dạ, món đá không cà phê dưới 30.000đ cho bạn:")
    assert r.constraints["budget"] == 30000 and r.constraints["temp"] == "cold"
    assert r.constraints["min_price"] == min(i["price"] for i in all_items(r))
    assert r.constraints["tab"] == "personal"


def test_cheaper_uses_previous_and_excludes_shown(products, ids):
    first = rec(products, no_coffee=True, weather=Weather(33), purchases={ids["Trà mãng cầu"]: 2})
    again = rec(products, cheaper=True, previous=first.constraints)
    assert again.status == "recommend"
    assert all(i["price"] < first.constraints["min_price"] for i in all_items(again))
    assert not set(names(all_items(again))) & set(names(all_items(first)))
    assert all(n not in COFFEE for n in names(all_items(again)))  # giữ "không cà phê"
    assert again.default_tab == "personal" and again.popular == []  # giữ tab lượt trước
    assert rec(products, cheaper=True).status == "clarify"  # không có lượt gợi ý trước


def test_cheaper_keeps_popular_tab_of_previous_turn(products, ids):
    counts = {ids["Cà phê sữa"]: 120, ids["Bạc Xỉu"]: 50, ids["Trà sữa hạt dẻ"]: 40,
              ids["Trà mãng cầu"]: 30, ids["Trà Atiso"]: 20, ids["Cà phê đen"]: 10}
    first = rec(products, counts=counts)  # hỏi chung chung → Bán chạy
    again = rec(products, cheaper=True, previous=first.constraints, counts=counts,
                weather=Weather(33), purchases={ids["Trà ổi hồng"]: 4})
    assert again.default_tab == "popular" and again.personal == []
    # dưới 17.000đ (món rẻ nhất vừa gợi ý = Cà phê sữa S) chỉ còn 2 món; xếp theo số ly, không theo thời tiết
    assert names(again.popular) == ["Cà phê đen", "Trà gừng mật ong"]
    assert all(i["price"] < first.constraints["min_price"] for i in again.popular)
    assert again.text == "Dạ, món dưới 17.000đ bán chạy của quán:"
    assert again.constraints["tab"] == "popular"


def test_cheaper_with_old_history_without_tab(products):
    old_rule = {"no_coffee": True, "shown": [], "min_price": 30000}  # lưu trước khi có "tab"
    assert rec(products, cheaper=True, previous=old_rule).default_tab == "personal"
    old_plain = {"shown": [], "min_price": 30000}
    assert rec(products, cheaper=True, previous=old_plain).default_tab == "popular"


def test_no_candidates_relaxes_one_constraint(products):
    budget = rec(products, temp="cold", budget_text="15k")
    assert budget.status == "clarify" and budget.personal == budget.popular == []
    assert "Cà phê đen size S 15.000đ" in budget.text  # rẻ nhất có thật, không nới tùy ý
    cold_only = [p for p in products if p.get("temperature") == "cold"]
    temp = rec(cold_only, temp="hot")
    assert temp.status == "clarify"
    assert temp.text.endswith(f'Nếu bỏ điều kiện "nóng" thì có {len([p for p in cold_only if p.get("is_available") is not False])} món. Bạn muốn xem không?')
    no_coffee = rec([p for p in products if has_coffee(p)], no_coffee=True)
    assert no_coffee.text.endswith("Bạn thử đổi điều kiện giúp mình nhé.")  # khách muốn tránh cà phê → không rủ bỏ (27/12/2026)
    sold_out = [{**p, "is_available": False} for p in products]
    nothing = rec(sold_out, temp="hot")
    assert nothing.status == "clarify" and nothing.text.endswith("Bạn thử đổi điều kiện giúp mình nhé.")


def test_unreadable_budget_asks_again(products):
    r = rec(products, budget_text="vài chục")
    assert r.status == "clarify" and "bao nhiêu tiền" in r.text


def test_describe():
    from app.recommend import Constraints
    assert describe(Constraints()) == "món"
    assert describe(Constraints(temp="cold", like="trà", budget=30000, budget_op="lt")) == \
        "món trà đá dưới 30.000đ"
    assert describe(Constraints(temp="hot", like="có trân châu", size="L", no_coffee=True,
                                budget=35000, budget_op="lte")) == \
        "món nóng có trân châu size L không cà phê tối đa 35.000đ"


def test_stable(products, ids):
    kw = dict(weather=Weather(31), purchases={ids["Trà ổi hồng"]: 1}, counts={ids["Bạc Xỉu"]: 4})
    assert rec(products, **kw) == rec(products, **kw)


def test_popular_question_shows_real_best_sellers_only(products, ids):
    # khách hay mua đúng món bán chạy nhất, trời lạnh: hỏi "bán chạy" vẫn chỉ xếp theo số ly
    kw = dict(weather=Weather(19), purchases={ids["Bạc Xỉu"]: 3, ids["Trà Đào Cam Sả"]: 2},
              counts={ids["Bạc Xỉu"]: 7, ids["Trà Đào Cam Sả"]: 6, ids["Cà phê sữa"]: 2})
    best = rec(products, popular=True, **kw)
    assert names(best.popular) == ["Bạc Xỉu", "Trà Đào Cam Sả", "Cà phê sữa"]
    assert best.popular[0]["reason"] == "bán 7 ly trong 30 ngày qua"
    assert best.personal == [] and best.default_tab == "popular"


# ---- Cách D (11/12/2026): khoảng giá, "trên 30k", "đắt hơn" ------------------------------

from app.recommend import Constraints, PriceRange, parse_price_range  # noqa: E402
from app.answers import money  # noqa: E402


@pytest.mark.parametrize("text, expected", [
    ("dưới 30k", PriceRange(hi=30000, hi_op="lt")),
    ("rẻ hơn 30k", PriceRange(hi=30000, hi_op="lt")),
    ("ít hơn 3 chục", PriceRange(hi=30000, hi_op="lt")),
    ("tối đa 30 nghìn", PriceRange(hi=30000, hi_op="lte")),
    ("không quá 30.000đ", PriceRange(hi=30000, hi_op="lte")),
    ("30k đổ lại", PriceRange(hi=30000, hi_op="lte")),
    ("tầm 30k", PriceRange(hi=30000, hi_op="lte")),
    ("trên 30k", PriceRange(lo=30000, lo_op="gt")),
    ("hơn 30 cành", PriceRange(lo=30000, lo_op="gt")),
    ("tren 30k", PriceRange(lo=30000, lo_op="gt")),
    ("từ 30k", PriceRange(lo=30000, lo_op="gte")),
    ("30k trở lên", PriceRange(lo=30000, lo_op="gte")),
    ("ít nhất 25k", PriceRange(lo=25000, lo_op="gte")),
    ("từ 20 đến 30k", PriceRange(lo=20000, lo_op="gte", hi=30000, hi_op="lte")),
    ("20k-30k", PriceRange(lo=20000, lo_op="gte", hi=30000, hi_op="lte")),
    ("30k tới 20k", PriceRange(lo=20000, lo_op="gte", hi=30000, hi_op="lte")),
    ("30k", PriceRange(hi=30000, hi_op="lt")),  # chỉ có số → chặt hơn (Q3)
    ("hai chục", PriceRange(hi=20000, hi_op="lt")),
    ("đúng mười lăm ngàn lẻ", PriceRange(hi=15000, hi_op="lte")),
    ("chừng ba chục đổ xuống", PriceRange(hi=30000, hi_op="lte")),
    ("bốn chục trở lại", PriceRange(hi=40000, hi_op="lte")),
    ("tầm mười lăm nghìn", PriceRange(hi=15000, hi_op="lte")),
    ("dưới hai mươi lăm ngàn", PriceRange(hi=25000, hi_op="lt")),
    ("dưới ba lăm k", PriceRange(hi=35000, hi_op="lt")),
    ("từ hai chục tới ba chục", PriceRange(lo=20000, lo_op="gte", hi=30000, hi_op="lte")),
    ("tầm 20 mấy ngàn", PriceRange(lo=20000, lo_op="gte", hi=30000, hi_op="lt")),
    ("hai mươi mấy nghìn", PriceRange(lo=20000, lo_op="gte", hi=30000, hi_op="lt")),
])
def test_parse_price_range(text, expected):
    assert parse_price_range(text) == expected


@pytest.mark.parametrize("text", [None, "", "  ", "rẻ rẻ", "vài chục", "trên 2 triệu"])
def test_parse_price_range_unreadable(text):
    assert parse_price_range(text) is None


def test_above_budget(products, menu):
    r = rec(products, gia="trên 25k")
    assert r.status == "recommend" and all(i["price"] > 25000 for i in all_items(r))
    assert r.text == "Dạ, món trên 25.000đ cho bạn:" and r.default_tab == "personal"
    assert r.constraints["min_budget"] == 25000 and r.constraints["min_op"] == "gt"
    gte = rec(products, gia="từ 30k trở lên")
    assert all(i["price"] >= 30000 for i in all_items(gte))
    assert len(all_items(gte)) == 5
    assert gte.text == "Dạ, món từ 30.000đ trở lên cho bạn:"


def test_price_range_both_sides(products):
    r = rec(products, gia="từ 20 đến 22k", temp="cold")
    assert r.status == "recommend"
    assert all(20000 <= i["price"] <= 22000 for i in all_items(r))
    assert r.text == "Dạ, món đá từ 20.000đ đến 22.000đ cho bạn:"


def test_above_budget_shows_cheapest_size_above_it(products, menu):
    # Trà sữa olong kem nhãn: size rẻ nhất 30.000đ; "trên 30k" → size kế tiếp, không phải size 30k
    r = rec(products, gia="trên 30k")
    for i in all_items(r):
        sizes = menu[i["name"]]["price"]
        assert i["price"] == min(v for v in sizes.values() if v > 30000)


def test_pricier_follows_most_expensive_shown(products, ids):
    first = rec(products, temp="cold", budget_text="22k", budget_op="lte")
    top = first.constraints["max_price"]
    assert top == max(i["price"] for i in all_items(first))
    again = rec(products, pricier=True, previous=first.constraints)
    assert again.status == "recommend" and all(i["price"] > top for i in all_items(again))
    assert not set(names(all_items(again))) & set(names(all_items(first)))  # không lặp món cũ
    assert all(i["price"] for i in all_items(again))
    assert again.constraints["temp"] == "cold"  # giữ "đá"
    assert "budget" not in again.constraints  # bỏ cận trên cũ ("tối đa 22k")
    assert again.default_tab == first.default_tab
    assert again.text == f"Dạ, món đá trên {money(top)} cho bạn:"


def test_pricier_needs_previous(products):
    assert rec(products, pricier=True).status == "clarify"
    no_max = {"shown": [], "min_price": 20000}  # lịch sử cũ chưa lưu max_price → hỏi lại
    r = rec(products, pricier=True, previous=no_max)
    assert r.status == "clarify" and "trên 30k" in r.text


def test_cheaper_drops_old_lower_bound(products):
    first = rec(products, gia="trên 25k")
    again = rec(products, cheaper=True, previous=first.constraints)
    assert all(i["price"] < first.constraints["min_price"] for i in all_items(again))
    assert "min_budget" not in again.constraints


def test_no_candidates_above_budget_offers_most_expensive(products):
    r = rec(products, gia="trên 100k")
    assert r.status == "clarify"
    assert "đắt nhất là" in r.text and "trở xuống" in r.text


def test_describe_price_ranges():
    assert describe(Constraints(min_budget=30000, min_op="gt")) == "món trên 30.000đ"
    assert describe(Constraints(min_budget=30000, min_op="gte")) == "món từ 30.000đ trở lên"
    assert describe(Constraints(min_budget=20000, min_op="gte", budget=30000, budget_op="lte")) == \
        "món từ 20.000đ đến 30.000đ"


# ---- "rẻ hơn" / "đắt hơn" khi món vừa gợi ý đã là rẻ nhất / đắt nhất (app thật 12/12/2026) ----

def test_cheaper_when_shown_is_already_the_cheapest(products):
    first = rec(products, temp="cold", budget_text="30k")  # thẻ có Cà phê đen S 15.000đ, món đá rẻ nhất quán
    assert "Cà phê đen" in names(all_items(first)) and first.constraints["min_price"] == 15000
    r = rec(products, cheaper=True, previous=first.constraints)
    assert r.status == "clarify" and r.personal == r.popular == []
    assert r.text == "Dạ, Cà phê đen size S 15.000đ mình vừa gợi ý đã là món đá rẻ nhất của quán rồi ạ."


def _price_of(menu, name, size):
    return menu[name]["price"][size]


def test_pricier_when_shown_is_already_the_most_expensive(products, menu):
    top = max((v, s, n) for n, p in menu.items() if p.get("is_available") is not False
              for s, v in p["price"].items() if isinstance(v, int) and v > 0)
    price, size, _name = top
    tops = [(p["id"], n) for n, p in menu.items() if p.get("is_available") is not False
            and price in p["price"].values()]
    prev = {"shown": [i for i, _n in tops], "min_price": price, "max_price": price, "tab": "popular"}
    r = rec(products, pricier=True, previous=prev)
    assert r.status == "clarify" and "không?" not in r.text
    assert r.text.endswith(f"{money(price)} mình vừa gợi ý đã là món đắt nhất của quán rồi ạ.")
    assert any(n in r.text for _i, n in tops)


def test_other_size_of_shown_dish_is_really_cheaper_or_pricier():
    dish = {"id": "a", "name": "Trà A", "temperature": "cold", "price": {"S": 20000, "M": 25000, "L": 30000}}
    prev = {"shown": ["a"], "min_price": 25000, "max_price": 25000, "tab": "personal"}
    assert rec([dish], cheaper=True, previous=prev).text == \
        "Dạ, rẻ hơn thì còn Trà A size S 20.000đ, là món rẻ nhất của quán ạ."
    assert rec([dish], pricier=True, previous=prev).text == \
        "Dạ, đắt hơn thì còn Trà A size L 30.000đ, là món đắt nhất của quán ạ."


def test_cheaper_after_shown_dish_sold_out_falls_back(products):
    first = rec(products, temp="cold", budget_text="30k")
    gone = [{**p, "is_available": False} if p["id"] in first.constraints["shown"] else p for p in products]
    r = rec(gone, cheaper=True, previous=first.constraints)
    assert "vừa gợi ý" not in r.text and "Món đá rẻ nhất là Cà phê sữa size S 17.000đ" in r.text


def test_every_cheapest_claim_is_true(products, menu):
    """Nói "rẻ nhất" / "đắt nhất" thì phải đúng trên cả menu (cùng nóng/đá, không cà phê)."""
    for temp, word in ((None, "món"), ("cold", "món đá"), ("hot", "món nóng")):
        ok = [p for p in menu.values() if p.get("is_available") is not False
              and (temp is None or p.get("temperature") in (temp, "both"))]
        prices = [v for p in ok for v in p["price"].values() if isinstance(v, int) and v > 0]
        for kw, edge in (({"cheaper": True}, min(prices)), ({"pricier": True}, max(prices))):
            shown = [p["id"] for p in ok if edge in p["price"].values()]
            prev = {"shown": shown, "min_price": edge, "max_price": edge, "tab": "personal",
                    **({"temp": temp} if temp else {})}
            text = rec(products, previous=prev, **kw).text
            assert f"{money(edge)} mình vừa gợi ý đã là {word} " in text, text


def test_cheapest_of_a_liked_kind_stays_in_that_kind(products):
    r = rec(products, like="trà sữa", gia="dưới 10k")
    cheapest = min(v for p in products if "trà sữa" in (p["name"] + p.get("category", "")).lower()
                   and p.get("is_available") is not False for v in p["price"].values())
    assert f"Món trà sữa rẻ nhất là" in r.text and money(cheapest) in r.text and "Cà phê đen" not in r.text


def test_unaccented_kind_is_shown_with_marks(menu):
    """13–14/12/2026: khách gõ "tra nong" thì bot trả lời "món tra nóng"."""
    from app.recommend import with_marks
    products = list(menu.values())
    for typed, shown in [("tra", "trà"), ("TRA", "trà"), ("ca phe", "cà phê"), ("tra sua", "trà sữa"), ("tra chua", "trà chua"),
                         ("khong chua", "không chua"), ("it ngot", "ít ngọt"), ("co sua", "có sữa"), ("thanh", "thanh"),
                         ("matcha", "matcha"), ("Trà sữa", "Trà sữa"), ("chua chua thanh", "chua chua thanh"), ("xyz", "xyz")]:
        assert with_marks(typed, products) == shown
    r = recommend(products, Ask(like="tra", temp="hot"))
    assert "món trà nóng" in r.text and r.constraints["like"] == "trà"
    assert [i["name"] for i in r.personal + r.popular] == [i["name"] for i in (lambda x: x.personal + x.popular)(recommend(products, Ask(like="trà", temp="hot")))]


BLACK_TEAS = {"Trà Atiso", "Trà gừng mật ong"}


@pytest.fixture(params=["trước khi tách danh mục", "sau khi tách danh mục"])
def tea_menu(request):
    """Menu khi admin chưa tách / đã tách danh mục "Trà trái cây". Bot phải trả lời như nhau."""
    products = load_products() if request.param.startswith("sau") else json.loads(SNAPSHOT.read_text(encoding="utf-8"))["products"]
    next(p for p in products if p["name"] == "Trà lựu đỏ")["ingredients"] = ["Hồng trà", "Siro lựu", "Lựu tươi"]  # như menu thật 27/12/2026
    return with_fruit_tea(products)


def liked(products, like):
    return {p["name"] for p in products if _likes(p, like)}


@pytest.mark.parametrize("like", ["trà trái cây", "tra trai cay", "trà hoa quả", "trái cây", "món trà trái cây", "trà có trái cây"])
def test_fruit_tea_is_the_category(tea_menu, like):
    assert liked(tea_menu, like) == FRUIT_TEAS


@pytest.mark.parametrize("like", ["trà", "tra", "món trà"])
def test_tea_is_both_tea_categories_without_milk_tea(tea_menu, like):
    assert liked(tea_menu, like) == FRUIT_TEAS | BLACK_TEAS


def test_tea_words_next_to_other_conditions(tea_menu):
    assert liked(tea_menu, "trà trái cây nhiệt đới") == {"Trà trái cây nhiệt đới"}
    assert liked(tea_menu, "trà trái cây, không cam") == FRUIT_TEAS - {"Trà Đào Cam Sả", "Trà trái cây nhiệt đới"}
    assert liked(tea_menu, "trà sữa") == {p["name"] for p in tea_menu if p["category"] == "Trà sữa"}
    assert not liked(tea_menu, "không trà") & {p["name"] for p in tea_menu if p["category"].startswith("Trà")}  # tránh trà thì tránh cả trà sữa


@pytest.mark.parametrize("name,want", [
    ("trà trái cây", FRUIT_TEAS), ("tra hoa qua", FRUIT_TEAS), ("trà", FRUIT_TEAS | BLACK_TEAS),
    ("trà trái cây nhiệt đới", {"Trà trái cây nhiệt đới"}), ("tra trai cay nhiet doi", {"Trà trái cây nhiệt đới"})])
def test_dish_lookup_follows_the_same_rule(tea_menu, name, want):
    """"trà trái cây bao nhiêu" → hỏi món nào trong danh mục; gọi đủ tên thì đúng món đó."""
    assert {p["name"] for p in catalog.match(name, tea_menu)} == want


def test_new_dish_in_the_category_needs_no_code_change(products):
    """Tên và thành phần không có trong code: chỉ danh mục quyết định."""
    products.append({**products[0], "id": "moi", "name": "Hồng trà cherry", "category": "Trà trái cây", "ingredients": ["Hồng trà", "Cherry"], "is_available": True})
    products = with_fruit_tea(products)
    for words in ("trà trái cây", "trà"):
        assert "Hồng trà cherry" in liked(products, words) and "Hồng trà cherry" in {p["name"] for p in catalog.match(words, products)}
    products.append({**products[0], "id": "moi2", "name": "Trà cam quế", "category": "Trà", "ingredients": ["Trà", "Cam"], "is_available": True})
    assert "Trà cam quế" not in liked(with_fruit_tea(products), "trà trái cây")  # admin để ở "Trà" thì theo admin


@pytest.mark.parametrize("message,kind", [("có trà trái cây nào ngon không", "trà trái cây"), ("trà trái cây nhiệt đới ngon ghê, còn gì nữa không", None), ("có trà nào không", "trà")])
def test_category_named_in_the_message(products, message, kind):
    d = said.complete(Decision(calls=(parse_call("goi_y", {}),)), message, None, products)
    assert d.calls[0].args.loai == kind


def test_whole_category_lookup_shows_cards(products):
    d = said.complete(Decision(calls=(parse_call("tra_mon", {"ten": "trà trái cây", "hoi": "tat_ca"}),)), "cho xem trà trái cây", None, products)
    assert (d.calls[0].name, d.calls[0].args.loai) == ("goi_y", "trà trái cây")
