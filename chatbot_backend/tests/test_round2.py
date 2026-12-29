"""Vòng 2: hỏi vị món, tránh vị, "giá rẻ" không kèm số, "cái giữa", và model nào dùng bộ công cụ nấy."""

import pytest

from app import answers, ordinals, tastes, tools
from app.llm import Decision, ToolLLM
from app.menu import Menu
from app.recommend import Ask, is_cheap, recommend
from app.tools import parse_call

P = [{"id": "a", "name": "Trà vải", "category": "Trà", "price": {"S": 30000}, "temperature": "cold", "tastes": ["sweet", "light"]},
     {"id": "b", "name": "Cà phê đen", "category": "Cà phê", "price": {"S": 15000}, "temperature": "both",
      "tastes": ["less_sweet", "bitter"]},
     {"id": "c", "name": "Cacao kem sữa", "category": "Cà phê", "price": {"S": 22000}, "temperature": "cold"}]
SHOWN = [{"status": "recommend", "constraints": {"shown": ["a", "b", "c"]},
          "tabs": {"personal": [{"product_id": p["id"], "name": p["name"]} for p in P]}}]


def ask(**kw):
    return recommend(P, Ask(**kw))


def test_taste_answer_uses_what_the_admin_chose():
    menu = Menu(P, {})
    assert answers.taste("cà phê đen", menu) == ("reply", "Dạ, Cà phê đen có vị ít ngọt, đắng ạ.")
    assert answers.taste("cacao kem sữa", menu)[0] == "handoff"  # chưa chọn vị → không đoán
    assert "không có món" in answers.taste("sinh tố bơ", menu)[1]
    assert tools.run_simple(parse_call("tra_mon", {"ten": "tra vai", "hoi": "vi"}), menu) == ("reply", "Dạ, Trà vải có vị ngọt, thanh ạ.")


@pytest.mark.parametrize("raw", [None, "sweet", [], ["spicy"], ["sweet", "less_sweet"], [1]])
def test_no_usable_taste(raw):
    assert tastes.labels({"tastes": raw}) == []


def test_avoiding_a_taste():
    r = ask(like="không đắng")
    assert [i["name"] for i in r.personal] == ["Trà vải"]  # món chưa chọn vị cũng không đưa


def test_cheap_without_a_number_sorts_by_price():
    r = ask(gia="rẻ")
    assert [i["price"] for i in r.personal] == [15000, 22000, 30000]
    assert r.constraints["cheap"] and r.text == "Dạ, món giá mềm cho bạn:"
    assert [i["name"] for i in ask(gia="giá mềm", temp="cold").personal] == ["Cà phê đen", "Cacao kem sữa", "Trà vải"]


def test_cheap_words():
    assert is_cheap("mềm mềm") and is_cheap("bình dân") and is_cheap("gia re")
    assert not is_cheap("rẻ hơn 30k") and not is_cheap("30k") and not is_cheap(None) and not is_cheap("trên trời")


@pytest.mark.parametrize("gia", ["đắt nhất", "mắc nhất", "món mac nhat"])
def test_most_expensive_dish(gia):
    """Khách thử 27/12/2026: "món đắt nhất quán" bị hỏi ngược "dưới bao nhiêu tiền". Tính theo size đắt nhất của mỗi món."""
    menu = [*P, {"id": "d", "name": "Trà đào", "category": "Trà", "price": {"S": 25000, "L": 40000}, "temperature": "both"}]
    r = recommend(menu, Ask(gia=gia))
    assert [(i["name"], i["size"], i["price"]) for i in r.personal] == [("Trà đào", "L", 40000)]
    assert r.text == "Dạ, món đắt nhất cho bạn:"
    assert [i["name"] for i in recommend(menu, Ask(gia=gia, like="cà phê")).personal] == ["Cacao kem sữa"]
    assert [i["price"] for i in recommend(menu, Ask(gia=gia, size="S")).personal] == [30000]
    assert "đã là món đắt nhất" in recommend(menu, Ask(compare="pricier"), previous=r.constraints).text


def middle(message, recent=SHOWN, calls=(("tra_mon", {"ten": "Trà vải", "hoi": "thanh_phan"}),)):
    d = ordinals.fix_middle(Decision(calls=tuple(parse_call(*c) for c in calls)), message, recent, P)
    return [(c.args.ten, c.args.hoi) for c in d.calls if c.name == "tra_mon"]


@pytest.mark.parametrize("message", ["cái giữa có gì trong đó vậy", "mon o giua lam tu gi", "ly nằm giữa có những gì", "cái ở giữa á"])
def test_middle_dish_in_a_longer_question(message):
    assert middle(message) == [("Cà phê đen", "thanh_phan")]


@pytest.mark.parametrize("message", ["trà vải có gì", "giữa trưa uống trà vải được không", "ở giữa trưa nắng"])
def test_middle_not_mentioned(message):
    assert middle(message) == [("Trà vải", "thanh_phan")]


def test_middle_needs_an_odd_number_of_cards():
    two = [{**SHOWN[0], "constraints": {"shown": ["a", "b"]}}]
    assert middle("cái giữa có gì", two) == middle("cái giữa có gì", []) == [("Trà vải", "thanh_phan")]
    assert ordinals.pick("cái giữa", SHOWN, P) == ("Cà phê đen", None)
    assert ordinals.pick("cái giữa", two, P) == (None, None)


def nth(message, calls=("Trà vải", "Cà phê đen"), recent=SHOWN, hoi="size"):
    d = ordinals.fix_nth(Decision(calls=tuple(parse_call("tra_mon", {"ten": t, "hoi": hoi}) for t in calls)), message, recent, P)
    return [c.args.ten for c in d.calls]


def test_nth_dish_in_a_longer_question():
    """14/12/2026, 5 thẻ: "con thu tu co size L khong" → model tra ba món đầu."""
    dishes = [p["name"] for p in P if p["id"] in SHOWN[0]["constraints"]["shown"]]
    second = next(p["name"] for p in P if p["id"] == SHOWN[0]["constraints"]["shown"][1])
    assert nth("con thu hai co size L khong", dishes) == nth("món số 2 có size L không", dishes) == [second]
    assert nth("món 2 giá sao", ["Trà vải"] if "Trà vải" in dishes else dishes[:1]) == nth("món thứ2 giá sao", dishes) == [second]


@pytest.mark.parametrize("message", ["mấy món đó có size L không", "món thứ 9 có size L không", "số 1 với số 2 có size L không",
                                     "cho thử 2 ly, có size L không", "món 2 nghìn có không", "món 2.000 có không"])
def test_nth_dish_not_clear(message):
    dishes = [p["name"] for p in P if p["id"] in SHOWN[0]["constraints"]["shown"]]
    assert nth(message, dishes) == dishes
    assert nth("số 2 có size L không", ["Món ngoài thẻ"]) == ["Món ngoài thẻ"]
    assert nth("số 2 có size L không", dishes, []) == dishes


@pytest.mark.parametrize("message,again", [
    ("món thứ 6 giá bao nhiêu", True), ("cai so 9 co size L khong", True), ("món thứ 1 giá bao nhiêu", False),
    ("thứ 6 quán mở cửa không", False), ("ship tới số 9 Nguyễn Huệ", False), ("món thứ 1 với món thứ 6", False)])
def test_longer_question_about_a_card_that_is_not_there(message, again):
    name, text = ordinals.pick(message, SHOWN, P)
    assert name is None and bool(text) is again
    assert ordinals.pick(message, [], P) == (None, None)


def test_number_typed_without_a_space():
    assert ordinals.parse("món thứ1") == ordinals.parse("món thứ 1") == ordinals.parse("số1") == 1


def test_each_model_gets_the_tools_it_was_trained_with():
    assert tools.toolset("bạc xỉu giá sao", (), "meow-tools") == (tools.TOOLS, tools.SYSTEM_PROMPT)
    for message in ("bạc xỉu giá sao", "ship bao nhiêu"):
        for model in ("meow-tools-v2", "meow-tools-v3"):
            assert tools.toolset(message, (), model) == (tools.TOOLS_V2, tools.SYSTEM_PROMPT_V2)
    assert [t["function"]["name"] for t in tools.TOOLS_V2] == list(tools.ARGS)
    assert ToolLLM(None, client=object(), model="meow-tools-v2").messages([], "chào")[0]["content"] == tools.SYSTEM_PROMPT_V2
    for t in tools.TOOLS_V2:  # tham số khai cho model = tham số code nhận
        fn = t["function"]
        assert set(fn["parameters"]["properties"]) == set(tools.ARGS[fn["name"]].model_fields)


def test_round_one_tools_do_not_offer_taste():
    """v1 được train với đúng chữ này: thêm "vi" vào đây là đổi đầu vào của model đang chạy."""
    assert "vi" not in tools.TOOLS[0]["function"]["parameters"]["properties"]["hoi"]["enum"]
