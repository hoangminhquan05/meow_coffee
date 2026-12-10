"""Gợi ý món (giai đoạn 2). Bước 1: nhận biết 'có cà phê' theo thành phần, trên menu chụp thật."""

import copy
import json
from pathlib import Path

import pytest

from app.recommend import has_coffee

SNAPSHOT = Path(__file__).resolve().parents[1] / "fixtures" / "menu_snapshot.json"


@pytest.fixture(scope="module")
def menu():
    """Menu chụp + 2 món giả thiếu dữ liệu (thêm ở đây, KHÔNG sửa fixture: fixture gắn với dataset đã train)."""
    products = json.loads(SNAPSHOT.read_text(encoding="utf-8"))["products"]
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

from app.llm import MockLLM  # noqa: E402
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


@pytest.mark.parametrize("message, expected", [
    ("gợi ý mình món gì mát mát dưới 30k",
     {"action": "recommend", "temp": "cold", "budget_text": "30k", "budget_op": "lt"}),
    ("hôm nay nên uống gì", {"action": "recommend"}),
    ("món nào không có cà phê", {"action": "recommend", "no_coffee": True}),
    ("món nào bán chạy nhất", {"action": "recommend", "popular": True}),
    ("tối đa 35 nghìn món nóng",
     {"action": "recommend", "temp": "hot", "budget_text": "35 nghin", "budget_op": "lte"}),
    ("rẻ hơn chút", {"action": "recommend", "cheaper": True}),
    ("có món trà nào dưới 25k không",
     {"action": "recommend", "budget_text": "25k", "budget_op": "lt", "like": "tra"}),
    # caffeine luôn chuyển nhân viên, kể cả khi trông giống xin gợi ý
    ("món nào không có caffeine", {"action": "handoff"}),
    ("gợi ý món decaf", {"action": "handoff"}),
])
def test_mock_llm_recommend(message, expected):
    assert checked(MockLLM().intent([], message)).model_dump(exclude_none=True) == expected


@pytest.mark.parametrize("message", ["trà đào size L bao nhiêu", "bạc xỉu còn không",
                                     "trà đào có nóng không", "quán mở cửa mấy giờ", "xin chào"])
def test_mock_llm_phase1_not_recommend(message):
    assert MockLLM().intent([], message).action != "recommend"


# ---- Bước 3: lọc ràng buộc cứng + xếp hạng 2 tab ------------------------------------------

from app.recommend import HINT_NO_DATA, Thresholds, Weather, describe, recommend  # noqa: E402


@pytest.fixture(scope="module")
def products(menu):
    return list(menu.values())


@pytest.fixture(scope="module")
def ids(menu):
    return {name: p["id"] for name, p in menu.items()}


def rec(products, **kw):
    """kw: trường của Intent; `counts` = số ly bán chạy (tham số `popular` của recommend())."""
    extra = {k: kw.pop(k) for k in ("weather", "purchases", "previous", "thresholds") if k in kw}
    if "counts" in kw:
        extra["popular"] = kw.pop("counts")
    return recommend(products, checked(Intent(action="recommend", **kw)), **extra)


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


def test_two_tabs_three_each_no_overlap(products, ids):
    r = rec(products, weather=Weather(33), purchases={ids["Trà mãng cầu"]: 3},
            counts={ids["Trà mãng cầu"]: 60, ids["Cà phê sữa"]: 120, ids["Bạc Xỉu"]: 50,
                     ids["Trà sữa hạt dẻ"]: 40})
    assert len(r.personal) == 3 and len(r.popular) == 3
    assert not set(names(r.personal)) & set(names(r.popular))
    assert "Trà mãng cầu" in names(r.personal) and "Trà mãng cầu" not in names(r.popular)
    # tab Bán chạy: đúng thứ tự số ly sau khi bỏ món đã ở tab kia
    counts = [120, 50, 40]
    assert names(r.popular) == ["Cà phê sữa", "Bạc Xỉu", "Trà sữa hạt dẻ"]
    assert [i["reason"].split(" ly")[0] for i in r.popular] == [f"bán {n}" for n in counts]
    assert r.default_tab == "personal"


def test_weather_first_then_purchases(products, ids):
    hot = rec(products, weather=Weather(18), purchases={ids["Trà mãng cầu"]: 5})
    assert hot.personal[0]["name"] == "Trà gừng mật ong"  # chỉ nóng → lên đầu dù khách hay mua món đá
    assert "Trà mãng cầu" not in names(hot.personal)
    cold = rec(products, weather=Weather(33), purchases={ids["Trà mãng cầu"]: 5})
    assert cold.personal[0]["name"] == "Trà mãng cầu"
    assert cold.personal[0]["reason"] == "trời đang 33°C, món đá cho mát, bạn hay gọi món này"
    rain = rec(products, weather=Weather(25, rainy=True))
    assert rain.personal[0]["reason"] == "trời đang mưa, uống nóng cho ấm"


def test_customer_temp_beats_weather(products):
    r = rec(products, temp="cold", weather=Weather(15), purchases={})
    assert r.personal == []  # thời tiết không đổi ý khách; chưa có đơn → không có tab cá nhân
    assert all("ấm" not in i["reason"] for i in all_items(r))


def test_thresholds_configurable(products):
    r = rec(products, weather=Weather(28), thresholds=Thresholds(cold_min=27, hot_max=20))
    assert "món đá cho mát" in r.personal[0]["reason"]
    assert rec(products, weather=Weather(26)).personal == []  # 26 °C trung lập, chưa có đơn


def test_no_personal_data_hides_tab_and_hints(products, ids):
    r = rec(products, counts={ids["Cà phê sữa"]: 3})
    assert r.personal == [] and r.default_tab == "popular" and len(r.popular) == 3
    assert r.text.endswith(HINT_NO_DATA)
    with_orders = rec(products, purchases={ids["Cà phê sữa"]: 2}, temp="hot", budget_text="16k")
    assert "đặt thử đơn" not in with_orders.text and "thời tiết" not in with_orders.text


def test_popular_flag_opens_popular_tab(products, ids):
    r = rec(products, popular=True, temp="cold", weather=Weather(33), purchases={ids["Trà ổi hồng"]: 1})
    assert r.default_tab == "popular" and r.personal
    assert r.text == "Dạ, món đá bán chạy của quán:"


def test_text_states_constraints_for_followups(products):
    r = rec(products, temp="cold", no_coffee=True, budget_text="30k")
    assert r.text.startswith("Dạ, món đá không cà phê dưới 30.000đ cho bạn:")
    assert r.constraints["budget"] == 30000 and r.constraints["temp"] == "cold"
    assert r.constraints["min_price"] == min(i["price"] for i in all_items(r))


def test_cheaper_uses_previous_and_excludes_shown(products, ids):
    first = rec(products, no_coffee=True, weather=Weather(33), purchases={ids["Trà mãng cầu"]: 2})
    again = rec(products, cheaper=True, previous=first.constraints)
    assert again.status == "recommend"
    assert all(i["price"] < first.constraints["min_price"] for i in all_items(again))
    assert not set(names(all_items(again))) & set(names(all_items(first)))
    assert all(n not in COFFEE for n in names(all_items(again)))  # giữ "không cà phê"
    assert rec(products, cheaper=True).status == "clarify"  # không có lượt gợi ý trước


def test_no_candidates_relaxes_one_constraint(products):
    budget = rec(products, temp="cold", budget_text="15k")
    assert budget.status == "clarify" and budget.personal == budget.popular == []
    assert "Cà phê đen size S 15.000đ" in budget.text  # rẻ nhất có thật, không nới tùy ý
    cold_only = [p for p in products if p.get("temperature") == "cold"]
    temp = rec(cold_only, temp="hot")
    assert temp.status == "clarify"
    assert temp.text.endswith(f'Nếu bỏ điều kiện "nóng" thì có {len([p for p in cold_only if p.get("is_available") is not False])} món. Bạn muốn xem không?')
    no_coffee = rec([p for p in products if has_coffee(p)], no_coffee=True)
    assert no_coffee.text.endswith('Nếu bỏ điều kiện "không cà phê" thì có 7 món. Bạn muốn xem không?')
    sold_out = [{**p, "is_available": False} for p in products]
    nothing = rec(sold_out, temp="hot")
    assert nothing.status == "clarify" and nothing.text.endswith("Bạn thử đổi điều kiện giúp mình nhé.")


def test_unreadable_budget_asks_again(products):
    r = rec(products, budget_text="hai chục")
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


def test_popular_question_keeps_real_best_sellers_in_popular_tab(products, ids):
    # khách hay mua đúng món bán chạy nhất: câu thường → món đó ở tab cá nhân; hỏi "bán chạy" → ở tab Bán chạy
    kw = dict(weather=Weather(19), purchases={ids["Bạc Xỉu"]: 3, ids["Trà Đào Cam Sả"]: 2},
              counts={ids["Bạc Xỉu"]: 7, ids["Trà Đào Cam Sả"]: 6, ids["Cà phê sữa"]: 2})
    usual = rec(products, **kw)
    assert "Bạc Xỉu" in names(usual.personal) and "Bạc Xỉu" not in names(usual.popular)
    best = rec(products, popular=True, **kw)
    assert names(best.popular) == ["Bạc Xỉu", "Trà Đào Cam Sả", "Cà phê sữa"]
    assert best.popular[0]["reason"] == "bán 7 ly trong 30 ngày qua"
    assert best.personal and not set(names(best.personal)) & set(names(best.popular))
    assert best.default_tab == "popular"
