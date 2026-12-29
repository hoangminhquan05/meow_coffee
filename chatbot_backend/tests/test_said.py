"""Bù điều kiện model bỏ sót + câu nói tiếp "món khác" / "bỏ điều kiện nóng" (app/said.py)."""
import pytest

from app import said
from app.llm import Decision
from app.recommend import Ask, Constraints, parse_price_range, price_text, recommend
from app.tools import parse_call

MENU = [
    {"id": n, "name": n, "category": c, "temperature": t, "price": {"S": p, "L": p + 10000}, "tastes": v, "ingredients": i, "is_available": True}
    for n, c, t, p, v, i in [
        ("Cà phê đen", "Cà phê", "both", 15000, ["less_sweet", "bitter"], ["Bột cà phê nguyên chất"]),
        ("Cà phê muối", "Cà phê", "both", 20000, ["sweet", "bitter", "creamy"], ["Cà phê nguyên chất", "Kem béo"]),
        ("Trà ổi hồng", "Trà", "cold", 20000, ["sour", "sweet", "light"], ["Lục trà", "Ổi tươi"]),
        ("Trà đào cam sả", "Trà", "both", 30000, ["sour", "sweet"], ["Hồng trà", "Đào ngâm", "Sả", "Cam"]),
        ("Trà gừng", "Trà", "hot", 15000, ["sweet"], ["Trà", "Gừng", "Mật ong"]),
        ("Trà sữa socola", "Trà sữa", "cold", 22000, ["sweet", "creamy"], ["Socola", "Trà", "Sữa đặc", "Trân châu"]),
        ("Matcha Latte", "Trà sữa", "cold", 25000, ["less_sweet", "creamy", "light"], ["Bột trà xanh", "Sữa tươi"]),
    ]]


def fixed(message, previous=None, **args):
    """Tham số goi_y sau khi bù (bỏ giá trị mặc định)."""
    decision = said.complete(Decision(calls=(parse_call("goi_y", args),)), message, previous, MENU)
    return decision.calls[0].args.model_dump(exclude_defaults=True)


def names(message, previous=None, **args):
    d = said.complete(Decision(calls=(parse_call("goi_y", args),)), message, previous, MENU).calls[0]
    ask = d.args.ask()
    r = recommend(MENU, Ask(**{**ask.__dict__, "skip": said.seen(message, d.args, previous)}), previous=previous)
    return [i["name"] for i in r.personal + r.popular], r


@pytest.mark.parametrize("message, args, want", [
    ("co ly mo vua chua vua ngot khong con", {"loai": "chua"}, {"loai": "ngọt và chua"}),
    ("trà sữa béo mà thanh thanh", {"loai": "trà sữa béo"}, {"loai": "trà sữa béo và thanh"}),
    ("có món nào béo béo mà không có cà phê không", {"loai": "béo"}, {"loai": "béo", "khong_ca_phe": True}),
    ("tui hong ghien ca phe, co ly nao thanh thanh hong z", {"loai": "thanh"}, {"loai": "thanh", "khong_ca_phe": True}),
    ("trà nóng, không có mật ong", {"nong_da": "nong", "loai": "trà"}, {"nong_da": "nong", "loai": "trà, không mật ong"}),
    ("k thich gung, tra nao duoi 25k", {"gia": "duoi 25k", "loai": "tra"}, {"gia": "duoi 25k", "loai": "trà, không gừng"}),
    ("khong tra khong ca phe khong sua thi uong gi", {"khong_ca_phe": True, "loai": "khong sua"}, {"khong_ca_phe": True, "loai": "không sữa, không trà"}),
    ("cà phê nào không đắng vậy", {"loai": "không đắng"}, {"loai": "cà phê, không đắng"}),
    ("trà sữa đừng có trân châu", {"loai": "trà sữa có trân châu"}, {"loai": "trà sữa, không trân châu"}),  # ngược hẳn ý khách → theo khách
    ("ca phe da ma dung qua 30 ngan nghe", {"gia": "qua 30 ngan", "nong_da": "da", "loai": "ca phe"}, {"gia": "không quá 30 ngan", "nong_da": "da", "loai": "ca phe"}),
    ("món nào mắc nhất quán", {"ban_chay": True}, {"gia": "đắt nhất"}),
    ("co ca phe nao vua dang vua beo ko", {"loai": "ca phe"}, {"loai": "cà phê đắng và béo"}),
    ("mon nao khong kem tran chau", {}, {"loai": "không trân châu"}),
    ("nay né cf nha, thèm đồ chuaaa", {"loai": "chua"}, {"loai": "chua", "khong_ca_phe": True}),
    ("mình không muốn đụng tới cà phê nữa, gợi ý món ngọt thanh đi", {"loai": "ngọt"}, {"loai": "ngọt và thanh", "khong_ca_phe": True}),
    ("món ngọt mà thanh mát, đừng có béo", {"loai": "ngọt"}, {"loai": "ngọt và thanh, không béo"}),
    ("trong mấy món trà thì món nào rẻ nhất", {"loai": "trà", "so_voi_truoc": "re_hon"}, {"gia": "rẻ nhất", "loai": "trà"}),
])
def test_adds_what_the_model_dropped(message, args, want):
    assert fixed(message, **args) == want


@pytest.mark.parametrize("message, args", [
    ("kiem giup minh mon chua toi 40k", {"gia": "chua toi 40k"}),  # "chưa tới"
    ("bên mình có gì đáng thử", {}),
    ("quan dang ban mon gi vay", {}),
    ("mình không thích chua", {"loai": "không chua"}),
    ("không cà phê thì thôi, cho trà đi", {"loai": "trà"}),
    ("không có trà sữa thì cho mình cà phê cũng được", {"loai": "cà phê"}),
    ("không phải mình không thích cà phê, mà nay muốn uống trà", {"loai": "trà"}),
    ("ngọt cũng được, không ngọt cũng được, miễn có trân châu", {"loai": "có trân châu"}),
    ("sữa đặc ngọt gắt quá, có món nào béo không", {"loai": "béo"}),
    ("trời nóng quá không cảm thấy khỏe", {"nong_da": "da"}),  # "cảm" không phải "cam"
    ("quán có nhận thanh toán thẻ không, gợi ý món nóng", {"nong_da": "nong"}),
    ("Trà gừng làm mình nhớ hồi nhỏ, còn món nóng nào không", {"nong_da": "nong"}),
    ("nghĩ lại có cà phê cũng không sao, béo là được", {"loai": "béo"}),
    ("trà sữa thì mình không chê, nhưng nay cho món béo", {"loai": "béo"}),
    ("nay nghỉ uống cà phê, cho món ngọt", {"loai": "ngọt"}),  # không đọc chắc được thì thôi, không được thêm "cà phê"
    ("bỏ qua mấy món béo đi", {}),
    ("20 k trà nào ngon", {"gia": "20 k", "loai": "trà"}),
])
def test_unsure_words_leave_the_model_alone(message, args):
    assert fixed(message, **args) == args


TEA = recommend(MENU, Ask(gia="dưới 35k", like="trà", temp="cold")).constraints


def test_more_keeps_conditions_and_never_repeats():
    first, r = names("cho mình xem trà đá", like=None, loai="trà", nong_da="da")
    assert set(first) == {"Trà ổi hồng", "Trà đào cam sả"}  # "trà" không tính trà sữa
    again, r2 = names("còn món nào khác không", {**r.constraints, "shown": ["Trà ổi hồng"]})
    assert set(again) == set(first) - {"Trà ổi hồng"} and r2.constraints["temp"] == "cold"
    none, r3 = names("còn nữa không shop", r2.constraints)  # hỏi lần nữa: món của CẢ hai lần trước đều không đưa lại
    assert none == [] and "đã gợi ý hết món trà đá" in r3.text and 'bỏ điều kiện "đá"' in r3.text
    assert names("còn món nào khác không", r3.constraints)[0] == []


def test_more_when_the_model_looks_up_the_dishes_just_shown():
    prev = {"like": "trà", "shown": ["Trà gừng"], "min_price": 15000, "max_price": 15000, "tab": "personal"}
    old = Decision(calls=(parse_call("tra_mon", {"ten": "Trà gừng", "hoi": "gia"}),))
    assert said.complete(old, "them 3 mon nua", prev, MENU).calls[0].args.loai == "trà"
    assert said.complete(old, "xem them tra gung", prev, MENU) == old  # khách gọi đúng tên món → tra món đó


@pytest.mark.parametrize("message,want", [
    ("cà phê cũng được mà trà cũng được, miễn không ngọt", "có cà phê hoặc trà, không ngọt"),
    ("có cà phê cũng được, miễn không ngọt", "không ngọt"), ("không trà cũng được, không cà phê cũng được, miễn không ngọt", "không ngọt")])
def test_either_kind_is_fine(message, want):
    d = said.complete(Decision(calls=(parse_call("goi_y", {"loai": "không ngọt"}),)), message, None, MENU)
    assert d.calls[0].args.loai == want


def test_browsing_a_category_shows_cards():
    def calls(**args):
        return said.complete(Decision(calls=(parse_call("tra_mon", args),)), "cho mình xem", None, MENU).calls[0]
    assert (calls(ten="trà sữa").name, calls(ten="trà sữa").args.loai) == ("goi_y", "trà sữa")
    assert calls(ten="trà sữa", hoi="gia").name == calls(ten="trà gừng").name == "tra_mon"


def test_yes_to_the_offer_drops_that_condition():
    prev = {"like": "trà", "temp": "cold", "budget": 20000, "budget_op": "lt", "seen": ["Trà ổi hồng"], "offer": "gia"}
    for yes in ("có", "ừ bỏ đi", "ok cho mình xem"):
        d = said.complete(Decision(calls=(parse_call("goi_y", {"gia": "dưới 20k", "loai": "trà"}),)), yes, prev, MENU)
        assert d.calls[0].args.model_dump(exclude_defaults=True) == {"nong_da": "da", "loai": "trà"}
        assert said.seen(yes, d.calls[0].args, prev) == ("Trà ổi hồng",)
    assert not said._agrees("cho mình trà sữa", prev) and not said._agrees("không", prev) and not said._agrees("có", {**prev, "offer": None})


def test_more_with_a_new_kind_adds_it():
    hot = {"temp": "hot", "shown": ["Cà phê đen"], "min_price": 15000, "max_price": 15000, "tab": "personal"}
    assert set(names("còn trà nào khác không", hot)[0]) == {"Trà đào cam sả", "Trà gừng"}


def test_more_after_seeing_coffee_when_the_customer_cannot_drink_it():
    coffee = {"like": "cà phê", "shown": ["Cà phê đen"], "min_price": 15000, "max_price": 15000, "tab": "personal"}
    got, _ = names("mình không uống được cà phê, có gì khác không", coffee, khong_ca_phe=True)
    assert got and not any(n.startswith("Cà phê") for n in got)


@pytest.mark.parametrize("message, args, gone", [
    ("bỏ điều kiện nóng đi", {}, "temp"), ("nóng hay đá đều được", {}, "temp"), ("size nào cũng được", {"size": "L"}, "size"),
    ("vị gì cũng được", {"loai": "trà chua"}, "like"), ("bao nhiêu tiền cũng được", {"gia": "dưới 35k"}, "budget"), ("không cần chua nữa", {"loai": "trà chua"}, "like"),
])
def test_dropping_one_condition_keeps_the_others(message, args, gone):
    before = {"like": "trà chua", "temp": "hot", "size": "L", "budget": 45000, "budget_op": "lt", "shown": [], "min_price": 1, "max_price": 1, "tab": "personal"}
    c = names(message, before, **args)[1].constraints
    assert c.get("like") == ("trà" if gone == "like" else "trà chua")
    assert {k for k in ("temp", "size", "budget") if k not in c} == {gone} - {"like"}


@pytest.mark.parametrize("message", ["bỏ đá ra giúp mình", "bỏ đường được không", "bỏ trân châu ra nha", "cho ít đá thôi", "không cần đá",
                                     "Thật ra cô đều uống được", "bỏ thêm sữa giúp mình"])
def test_preparation_requests_are_not_dropped_conditions(message):
    assert said.dropped(message) == set()


@pytest.mark.parametrize("message", ["bạc xỉu khác cà phê sữa chỗ nào", "hai món này khác nhau sao", "thèm món ngọt", "co tra chi chua chua khong con", "món khác rẻ hơn đi"])
def test_not_asking_for_more(message):
    prev = {"like": "trà", "shown": ["x"], "min_price": 1, "max_price": 1}
    args = parse_call("goi_y", {"so_voi_truoc": "re_hon"} if "rẻ" in message else {}).args
    assert said.seen(message, args, prev) == ()


def test_price_text_reads_back_the_same():
    for c in (Constraints(budget=25000, budget_op="lt"), Constraints(budget=30000, budget_op="lte"), Constraints(min_budget=30000, min_op="gt"),
              Constraints(min_budget=30000, min_op="gte"), Constraints(min_budget=20000, min_op="gte", budget=25000, budget_op="lte"),
              Constraints(min_budget=20000, min_op="gt", budget=25000, budget_op="lt")):
        r = parse_price_range(price_text(c))
        assert (r.lo, r.lo_op, r.hi, r.hi_op) == (c.min_budget, c.min_op, c.budget, c.budget_op), price_text(c)


def test_no_match_offers_to_loosen_a_wish_but_never_an_avoidance():
    r = recommend(MENU, Ask(like="trà đắng, không sữa", no_coffee=True))
    assert r.status == "clarify" and 'Nếu bỏ điều kiện "vị đắng" thì có 3 món' in r.text
    r = recommend(MENU, Ask(like="không trà", no_coffee=True))
    assert r.text.endswith("Bạn thử đổi điều kiện giúp mình nhé.")


@pytest.mark.parametrize("message,previous,kept", [
    ("trời này uống gì hợp", None, False), ("uống gì bây giờ ta", {"shown": ["a"], "temp": "hot"}, False), ("đói xỉu rồi, có gì uống no không", None, False),
    ("món đá", None, True), ("mon da", None, True), ("có gì mát mát không", None, True), ("nong qua troi, uong gi day", None, True), ("món giải nhiệt", None, True), ("trời hầm quá, chọn giúp mình một món", None, True),
    ("hôm nay 38 độ, uống gì đây", None, True), ("còn món trà nào không", {"shown": ["a"], "temp": "cold"}, True)])
def test_cold_added_by_the_model_is_dropped(products, message, previous, kept):
    d = said.complete(Decision(calls=(parse_call("goi_y", {"nong_da": "da"}),)), message, previous, products)
    assert (d.calls[0].args.nong_da == "da") is kept


def test_nha_is_not_aloe(products):
    assert said.avoided("có chi uống không nha", products) == [] == said.avoided("co mon da nao khong nha shop", products)
    assert said.avoided("trà xoài không nha đam", products) == ["nha đam"]


@pytest.mark.parametrize("message,like,want", [
    ("có loại cà phê nào không bị đắng không, mình uống đắng không được", "cà phê", "cà phê, không đắng"),
    ("em uống béo không nổi, tư vấn trà giúp em", "trà", "trà, không béo"),
    ("trà nào không có vị chua vậy shop, chua là mình chịu", "trà", "trà, không chua"),
    ("uống chua được không hay phải kiêng", "trà", None)])
def test_negated_taste_is_never_a_wish(message, like, want):
    got = said.complete(Decision(calls=(parse_call("goi_y", {"loai": like}),)), message, None, MENU).calls[0].args.loai
    assert "chua, không chua" not in got and "đắng, không đắng" not in got
    assert want is None or got == want


def test_not_too_sweet_is_less_sweet():
    d = said.complete(Decision(calls=(parse_call("goi_y", {"loai": "cà phê"}),)), "cà phê nào không ngọt quá vậy shop", None, MENU)
    assert d.calls[0].args.loai == "cà phê ít ngọt"
