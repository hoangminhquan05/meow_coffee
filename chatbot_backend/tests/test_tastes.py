"""Gợi ý theo vị: `loai` của model → vị admin chọn (products.tastes)."""

import json
from pathlib import Path

import pytest
from conftest import load_products

from app import tastes
from app.catalog import normalize
from app.recommend import Ask, _likes, describe, has_coffee, recommend, Constraints

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def products():
    """Menu chụp sẵn + chi tiết đã ghi lên Firestore ngày 13/12/2026 (data/menu_details.json)."""
    menu = load_products()
    details = {d["id"]: d for d in json.loads((ROOT / "data" / "menu_details.json").read_text(encoding="utf-8"))}
    return [{**p, "ingredients": details[p["id"]]["ingredients"], "tastes": details[p["id"]]["tastes"]} for p in menu]


def tastes_of(products, name):
    return set(next(p for p in products if p["name"] == name)["tastes"])


def shown(r):
    return [i["name"] for i in r.personal + r.popular]


@pytest.mark.parametrize("text, want, avoid, rest", [
    ("ngọt", {"sweet"}, set(), ""),
    ("món chua chua", {"sour"}, set(), ""),
    ("chua chua ngọt ngọt", {"sour", "sweet"}, set(), ""),
    ("có vị béo ngậy", {"creamy"}, set(), ""),
    ("vi dang nhe", {"bitter"}, set(), ""),
    ("thanh mát", {"light"}, set(), ""),
    ("ít ngọt", {"less_sweet"}, set(), ""),
    ("không quá ngọt", {"less_sweet"}, set(), ""),
    ("ít đường", {"less_sweet"}, set(), ""),
    ("trà ít ngọt", {"less_sweet"}, set(), "tra"),
    ("trà sữa béo", {"creamy"}, set(), "tra sua"),
    ("không đắng", set(), {"bitter"}, ""),
    ("ngọt nhưng không béo", {"sweet"}, {"creamy"}, ""),
])
def test_parse(text, want, avoid, rest):
    t = tastes.parse(text)
    assert (t.want, t.avoid, t.rest) == (want, avoid, rest)


@pytest.mark.parametrize("text", [None, "", "trà", "có trân châu", "cà phê", "sữa chua", "thanh long", "nước ngọt",
                                  "đang bán chạy", "món chưa uống", "không chứa trà"])
def test_not_a_taste(text):
    assert tastes.parse(text) is None


@pytest.mark.parametrize("like, code", [("ngọt", "sweet"), ("chua chua", "sour"), ("đắng", "bitter"),
                                        ("béo béo", "creamy"), ("thanh", "light"), ("ít ngọt", "less_sweet")])
def test_only_dishes_with_that_taste(products, like, code):
    ids = {p["name"]: p["id"] for p in products}
    r = recommend(products, Ask(like=like), popular={ids["Cà phê đen"]: 99, ids["Bạc Xỉu"]: 50})
    assert r.status == "recommend" and shown(r) and "chưa tìm được" not in r.text
    assert all(code in tastes_of(products, n) for n in shown(r))
    assert r.constraints["like"] == like  # "rẻ hơn" sau đó vẫn giữ vị


def test_sweet_never_shows_black_coffee(products):
    ids = {p["name"]: p["id"] for p in products}
    r = recommend(products, Ask(like="ngọt"), purchases={ids["Cà phê đen"]: 9})
    assert len(shown(r)) == 5 and "Cà phê đen" not in shown(r)


def test_taste_with_kind_price_and_temp(products):
    r = recommend(products, Ask(like="trà chua", gia="dưới 20k", temp="cold"))
    assert set(shown(r)) == {"Trà Atiso", "Trà mãng cầu"}
    assert "trà chua đá dưới 20.000đ" in r.text
    assert describe(Constraints(temp="cold", like="ngọt", budget=30000, budget_op="lt")) == "món đá ngọt dưới 30.000đ"


def test_avoided_taste(products):
    r = recommend(products, Ask(like="cà phê không đắng"))
    assert shown(r) and all("bitter" not in tastes_of(products, n) for n in shown(r))


def test_avoided_kind(products):
    """iPhone 18/12/2026: "món không chứa trà và cafe" → loai "không chứa trà" ra toàn trà ("chứa" bị đọc thành vị chua)."""
    non_tea = {"Cacao dầm flan", "Cacao kem sữa"}
    for ask in (Ask(like="không chứa trà", no_coffee=True), Ask(like="không chứa trà và cà phê"),
                Ask(like="món không có trà, cafe")):
        r = recommend(products, ask)
        assert r.status == "recommend" and set(shown(r)) == non_tea, ask
    assert "món không chứa trà không cà phê" in recommend(products, Ask(like="không chứa trà", no_coffee=True)).text
    no_tea = shown(recommend(products, Ask(like="không trà")))
    assert no_tea and not any("Trà" in n or n == "Matcha Latte" for n in no_tea)
    ingredients = {p["name"]: " ".join(p["ingredients"]).lower() for p in products}
    milk_tea = shown(recommend(products, Ask(like="trà sữa không trân châu")))
    assert milk_tea and all("Trà sữa" in n or n == "Matcha Latte" for n in milk_tea)
    assert not any("trân châu" in ingredients[n] for n in milk_tea)


def test_avoided_kind_leaves_nothing(products):
    """Tránh hết mọi món → nói không có, KHÔNG bỏ điều kiện rồi đưa lại đúng món khách tránh."""
    teas = [p for p in products if p["category"] == "Trà"]
    r = recommend(teas, Ask(like="không chứa trà"))
    assert r.status == "clarify" and not shown(r) and "không có món không chứa trà" in r.text
    blank = {**next(p for p in products if p["name"] == "Cacao kem sữa"), "ingredients": []}
    assert not shown(recommend([blank], Ask(like="không trà")))  # thiếu thành phần → không dám nói "không trà"


@pytest.mark.parametrize("like, expected", [  # khách thử 27/12/2026: model chép đúng ý, code lọc sai
    ("không trà, không cà phê", {"Cacao dầm flan", "Cacao kem sữa"}),
    ("không trà không cà phê", {"Cacao dầm flan", "Cacao kem sữa"}),
    ("khong tra hoac khong ca phe", {"Cacao dầm flan", "Cacao kem sữa"}),
    ("ít ngọt, có béo, không cà phê", {"Matcha Latte"}),
    ("có xoài hoặc đào", {"Trà xoài nha đam", "Trà Đào Cam Sả"}),
    ("có đào hoặc có xoài", {"Trà xoài nha đam", "Trà Đào Cam Sả"}),
    ("xoài/đào", {"Trà xoài nha đam", "Trà Đào Cam Sả"}),
    ("trà sữa có trân châu, không matcha", {"Trà sữa socola", "Trà sữa hạt dẻ"}),
    ("cà phê sữa", {"Cà phê sữa"}),  # không ghép "Cà phê" (danh mục) với "Sữa đặc" (thành phần)
])
def test_several_kinds_in_one_wish(products, like, expected):
    assert set(shown(recommend(products, Ask(like=like)))) == expected


@pytest.mark.parametrize("like", ["không trà, không cà phê, không sữa", "không trà không cà phê không sữa",
                                  "khong tra, khong ca phe, khong sua"])
def test_three_avoided_kinds_leave_nothing(products, like):
    r = recommend(products, Ask(like=like))
    assert r.status == "clarify" and not shown(r)


def test_every_menu_word_still_finds_its_dish(products):
    """Tách câu theo "và / có / hoặc / ,": không được cắt nhầm tên món, danh mục, thành phần thật."""
    for p in products:
        for words in (p["name"], p["category"], *p["ingredients"]):
            if p["category"] == "Trà sữa" and normalize(words) == "tra":
                continue  # hỏi "trà" thì không tính trà sữa
            if normalize(words) == "ca phe" and not has_coffee(p):
                continue  # muốn uống cà phê thì không tính món cacao nằm trong danh mục "Cà phê"
            assert _likes(p, words) and _likes(p, normalize(words)), words


def test_cheaper_keeps_taste(products):
    r = recommend(products, Ask(like="chua"))
    for _ in range(9):
        nxt = recommend(products, Ask(compare="cheaper"), previous=r.constraints)
        if nxt.status != "recommend":
            break
        assert all("sour" in tastes_of(products, n) for n in shown(nxt))
        r = nxt
    assert "món chua rẻ nhất" in nxt.text


def test_no_dish_has_that_combination(products):
    r = recommend(products, Ask(like="cà phê chua"))
    assert r.text.startswith("Dạ, mình chưa tìm được món cà phê có vị chua. Bạn xem thử món cà phê của quán nhé:")
    assert r.constraints["like"] == "cà phê" and "Cacao kem sữa" not in shown(r)


def test_dishes_without_taste_never_match(products):
    plain = [{k: v for k, v in p.items() if k != "tastes"} for p in products]
    for like in ("ngọt", "không đắng"):
        assert "chưa tìm được" in recommend(plain, Ask(like=like)).text
    odd = [{**products[0], "tastes": "sweet"}, {**products[1], "tastes": None}]
    assert "chưa tìm được" in recommend(odd, Ask(like="ngọt")).text


def test_not_sweet_is_wider_than_less_sweet(products):
    """"không ngọt" = món không có nhãn "ngọt"; "ít ngọt" = món có nhãn "ít ngọt"."""
    assert tastes.parse("không ngọt") == tastes.Tastes(frozenset(), frozenset({"sweet"}), "")
    for like in ("ít ngọt", "không quá ngọt", "bớt ngọt", "không đường"):
        assert tastes.parse(like).want == {"less_sweet"}, like
    names = {p["name"] for p in products if _likes(p, "không ngọt")}
    assert names == {p["name"] for p in products if p.get("tastes") and "sweet" not in p["tastes"]}
    assert {p["name"] for p in products if _likes(p, "ít ngọt")} < names


@pytest.mark.parametrize("like", ["cà phê", "cà phê, không đắng", "cà phê béo", "ca phe ngot"])
def test_wanting_coffee_means_coffee_inside(products, like):
    found = [p for p in products if _likes(p, like)]
    assert found and all(has_coffee(p) for p in found)


@pytest.mark.parametrize("like,start,keeps", [
    ("trà sữa, không béo", "Dạ, các món trà sữa đều có vị béo.", "trà sữa"),
    ("cà phê ngọt, không béo", "Dạ, mình chưa tìm được món cà phê có vị ngọt.", "cà phê, không béo"),
    ("trà sữa đậm vị", "Dạ, mình chưa tìm được món trà sữa đúng ý \"đậm", "trà sữa"),
    ("trà có trân châu", "Dạ, mình chưa tìm được món trà đúng ý", "trà"),
    ("cà phê chua", "Dạ, mình chưa tìm được món cà phê có vị chua.", "cà phê"),
    # 28/12/2026: chữ lạ đứng cạnh vị thì chỉ bỏ chữ lạ, giữ vị
    ("béo béo thơm thơm", "Dạ, mình chưa tìm được món đúng ý \"thơm thơm\".", "béo"),
    ("sinh tố không đắng", "Dạ, mình chưa tìm được món đúng ý \"sinh tố\".", "không đắng"),
    ("trà sữa đậm trà, béo", "Dạ, mình chưa tìm được món trà sữa đúng ý \"đậm trà\".", "trà sữa béo")])
def test_says_what_cannot_be_met_and_keeps_the_rest(products, like, start, keeps):
    r = recommend(products, Ask(like=like))
    assert r.status == "recommend" and r.text.startswith(start), r.text
    assert r.constraints["like"] == keeps
    assert all(_likes(p, keeps) for p in products if p["name"] in shown(r))


def test_avoided_ingredient_is_never_dropped(products):
    r = recommend(products, Ask(like="trà sữa, không sữa"))
    assert r.status == "clarify" and not shown(r)
