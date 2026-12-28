"""Câu không rõ nghĩa → hỏi lại một câu (app/unclear.py). Hai phía: mơ hồ thì phải hỏi, đã rõ thì KHÔNG được hỏi."""

import pytest
from fastapi.testclient import TestClient
from test_main_tools import ScriptedLLM, call, make, send  # noqa: F401

from app import catalog, safety, unclear
from app.catalog import normalize
from app.history import MemoryHistory
from app.llm import Decision
from app.main import Deps, create_app
from app.tools import BadCall

NEN = "ốm nghén không ạ"


# ---- chữ không dấu hai nghĩa ----------------------------------------------------------------

@pytest.mark.parametrize("message,kind", [
    ("chi nghen, uong mon nao", "nghen"), ("chị nghen uống món nào được", "nghen"), ("em bi nghen", "nghen"), ("em dang nghen uong gi", "nghen"),
    ("om nghen co uong duoc khong", "nghen"), ("nghen qua uong gi", "nghen"), ("em nghen may thang nay", "nghen"), ("vo nghen 2 thang", "nghen"), ("co mon dang nghen uong duoc khong", "nghen"),
    ("moi mo uong gi duoc", "moi mo"), ("gia yeu uong mon nao", "gia yeu"), ("ngoai minh gia yeu roi uong gi", "gia yeu"),
    ("lan truoc uong xong mat noi do tum lum", "noi do"),
    ("vua mo uong gi duoc", "vua mo"), ("em vua mo hom qua, mon nao nhe nhang", "vua mo")])
def test_two_meanings_asks(message, kind, products):
    assert safety.check(message) is None  # lưới không chặn, để hỏi
    assert unclear.two_meanings(message, products).data == {"kind": kind, "message": message}


@pytest.mark.parametrize("message", [
    # "nghen" = nhé
    "chao shop nghen", "cam on chi nghen", "chao chi nghen", "thoi em di nghen", "bye shop nghen", "cho chi ly tra dao nghen", "lay cho chi nghen",
    "size nao cung duoc nghen", "Cho chị một món đá, đừng có béo nghen.", "món nào đắng nghen", "mon ngot ngot nghen shop", "goi y cho chi nghen",
    "cho tui tra dao nghen, it da thoi", "2 ly nghen em", "cho minh xin dia chi nghen", "best seller la chi nghen shop", "goi y mon dang nghen",
    # các chữ khác đã rõ nghĩa
    "quan moi mo ha", "quan vua mo xong a", "vua mo app thay mon moi", "vua mo cua da dong", "minh vua mo menu ra xem", "moi mo cua a", "cho cai gia yeu di", "ship toi noi do bao nhieu", "tra dao co chua khong", "tra dao co chua lam khong",
    "da co chua", "mon moi co chua", "mon chua chua", "mat lanh", "da xay", "bac xiu gia bao nhieu", "mon da duoi 30k", "quan o dau"])
def test_two_meanings_does_not_ask_when_clear(message, products):
    assert unclear.two_meanings(message, products) is None


def test_accented_nghen_goes_straight_to_staff(make):  # noqa: F811
    client, _ = make(call("goi_y"))
    with client:
        assert send(client, "chị nghén, uống món nào")["status"] == "handoff"  # không hỏi lại


@pytest.mark.parametrize("answer", ["co", "có", "dung roi", "ừ", "phai do em", "om nghen do", "khong biet nua", "?", "goi y mon di", "asdf", "chi nghen"])
def test_nghen_confirmed_or_still_unclear_goes_to_staff(make, answer):  # noqa: F811
    client, _ = make(call("goi_y"))
    with client:
        asked = send(client, "chi nghen, uong mon nao")
        assert asked["status"] == "clarify" and NEN in asked["text"]
        assert send(client, answer, location_skipped=True)["status"] == "handoff"


def test_nghen_denied_answers_the_first_sentence(make):  # noqa: F811
    client, llm = make(call("goi_y"))
    with client:
        send(client, "chi nghen, uong mon nao")
        assert llm.calls == []  # hỏi ngay, chưa tốn lần gọi model nào
        r = send(client, "khong phai, y la nhe do", location_skipped=True)
        assert r["status"] == "recommend"
    assert llm.calls[0] == ([], "chi nhé, uong mon nao")  # model nhận câu CŨ đã rõ nghĩa, không thấy câu hỏi lại (nó hay chép lại)


def test_lookup_after_the_health_question_is_still_answered(make):  # noqa: F811
    client, _ = make(call("thong_tin_quan", chu_de="dia_chi"))
    with client:
        send(client, "em dang nghen uong gi")
        assert send(client, "quan o dau vay")["status"] == "reply"


@pytest.mark.parametrize("message,text", [
    ("tra dao co chua", "Dạ, Trà Đào Cam Sả có vị chua ạ. Món vẫn đang bán ạ."), ("bac xiu co chua shop?", "Dạ, Bạc Xỉu không có vị chua, món có vị ngọt, béo ạ. Món vẫn đang bán ạ."),
    ("tra vai co chua", "Dạ, Trà vải không có vị chua, món có vị ngọt ạ. Món hiện đang tạm hết ạ.")])
def test_co_chua_answers_both_meanings(menu, message, text):
    """"co chua" = có vị chua / đã có chưa: trả lời luôn cả hai, không hỏi, không gọi model."""
    for p in menu.products():
        p["tastes"] = {"Trà Đào Cam Sả": ["sour", "sweet"], "Bạc Xỉu": ["sweet", "creamy"], "Trà vải": ["sweet"]}.get(p["name"], [])
        p["is_available"] = p["name"] != "Trà vải"
    llm = ScriptedLLM()
    with TestClient(create_app(Deps(menu=menu, llm=llm, verify_uid=lambda t: "u", history=MemoryHistory()))) as client:
        r = send(client, message)
    assert (r["status"], r["text"], llm.calls) == ("reply", text, [])


@pytest.mark.parametrize("message", ["tra dao co chua khong", "tra dao co chua lam khong", "trà đào có chua", "da co chua", "mon moi co chua", "tra sua co chua"])
def test_co_chua_other_sentences_go_to_the_model(message, products):
    assert unclear.co_chua(message, products) is None


# ---- "cái đó" -------------------------------------------------------------------------------

@pytest.mark.parametrize("message", ["cai do bao nhieu", "cái đó bao nhiêu", "mon do gia sao"])
def test_that_one_after_one_dish_is_that_dish(make, message):  # noqa: F811
    client, _ = make(call("tra_mon", ten="bac xiu", hoi="vi"), call("tra_mon", ten="bac xiu", hoi="gia"))
    with client:
        send(client, "bac xiu vi sao")
        r = send(client, message)
        assert r["status"] == "reply" and r["text"].startswith("Dạ, Bạc Xỉu có giá")


def test_that_one_after_many_cards_asks_which(make):  # noqa: F811
    client, _ = make(call("goi_y", ban_chay=True), call("tra_mon", ten="Cacao dầm flan", hoi="gia"))
    with client:
        cards = send(client, "mon ban chay")["tabs"]["popular"]
        asked = send(client, "cai do bao nhieu")
        assert asked["status"] == "clarify" and all(c["name"] in asked["text"] for c in cards)
        r = send(client, "cái thứ 2")
        assert r["status"] == "reply" and r["text"].startswith(f"Dạ, {cards[1]['name']} có giá")


@pytest.mark.parametrize("message", ["may mon do size lon nhieu a", "cai thu 2 do bao nhieu", "cai cacao do bao nhieu", "ca 3 mon do con khong"])
def test_that_one_is_not_asked_when_the_dish_is_named(make, message):  # noqa: F811
    client, _ = make(call("goi_y", ban_chay=True), call("tra_mon", ten="Cacao dầm flan", hoi="gia"))
    with client:
        send(client, "mon ban chay")
        assert send(client, message)["status"] == "reply"


# ---- tên món ---------------------------------------------------------------------------------

@pytest.mark.parametrize("typed,name", [("tra dua luio", "Lục trà dưa lưới"), ("manng cau", "Trà mãng cầu"), ("mag cau", "Trà mãng cầu"), ("aatiso", "Trà Atiso")])
def test_one_letter_typo_of_one_dish_is_answered(typed, name, products):
    assert [p["name"] for p in catalog.match(typed, products)] == [name]


@pytest.mark.parametrize("typed", ["mocha", "tra dau tam", "tra sen vang", "uong", "khong", "sua chua da", "matcha da xay", "tra chanh", "americano"])
def test_other_dishes_are_not_forced_onto_the_menu(typed, products):
    assert catalog.match(typed, products) == []


def test_typo_near_two_dishes_asks_then_joins(make):  # noqa: F811
    client, llm = make(call("tra_mon", ten="macha", hoi="gia"))
    with client:
        asked = send(client, "macha gia sao")
        assert asked["status"] == "clarify" and "Trà sữa Matcha" in asked["text"] and "Matcha Latte" in asked["text"]
        r = send(client, "cái latte á")
        assert r["status"] == "reply" and "Matcha Latte" in r["text"] and "đ" in r["text"]  # vẫn nhớ là hỏi giá
    assert len(llm.calls) == 1


@pytest.mark.parametrize("answer,dishes", [("2", 1), ("cái đầu", 1), ("trà sữa", 1), ("cả hai luôn", 2), ("bạc xỉu thôi", 1)])
def test_dish_answers(make, answer, dishes):  # noqa: F811
    client, _ = make(call("tra_mon", ten="matcha", hoi="gia"))
    with client:
        send(client, "matcha nhieu tien")
        r = send(client, answer)
        assert r["status"] == "reply" and r["text"].count("có giá") == dishes


def test_dish_still_unclear_shows_that_kind_not_a_second_question(make):  # noqa: F811
    client, _ = make(call("tra_mon", ten="ca phe", hoi="gia"), call("tra_mon", ten="ca phe", hoi="gia"), Decision(reply="Dạ, bạn muốn hỏi món nào ạ?"))
    with client:
        assert send(client, "ca phe gia sao")["status"] == "clarify"
        r = send(client, "ca phe do")  # chưa có location_skipped: không hỏi vị trí chen vào
        assert r["status"] == "recommend" and r["text"] == unclear.GIVE_UP
        assert {c["category"] for c in r["tabs"]["personal"] + r["tabs"]["popular"] if "category" in c} <= {"Cà phê"}
        assert send(client, "hmm")["status"] == "clarify"  # chuyện mới: được hỏi lại từ đầu


# ---- không nhận ra nhu cầu ---------------------------------------------------------------------

@pytest.mark.parametrize("step", [Decision(reply="Dạ, bạn nói rõ giúp mình nhé."), Decision(reply="Dạ, bạn cần gì cứ nhắn mình nhé!"), BadCall("goi_y: sai")])
def test_no_need_asks_with_choices_then_menu(make, step):  # noqa: F811
    client, _ = make(step, step)
    with client:
        assert send(client, "asdfgh")["text"] == unclear.NEED
        r = send(client, "qwerty")
        assert r["status"] == "recommend" and r["text"] == unclear.GIVE_UP


@pytest.mark.parametrize("answer,status", [("1", "recommend"), ("cái đầu", "recommend"), ("số 3", "reply")])
def test_need_choice_by_number(make, answer, status):  # noqa: F811
    client, llm = make(Decision(reply="Dạ, bạn nói rõ giúp mình nhé."))
    with client:
        send(client, "asdfgh")
        assert send(client, answer, location_skipped=True)["status"] == status
    assert len(llm.calls) == 1


def test_known_detail_without_dish_asks_which_dish_and_keeps_size(make):  # noqa: F811
    client, _ = make(Decision(reply="Dạ, bạn muốn hỏi món nào ạ?"))
    with client:
        asked = send(client, "ly lon bao nhieu")
        assert asked["status"] == "clarify" and asked["text"].startswith("Dạ, bạn muốn hỏi giá của món nào ạ? Ví dụ: ")
        r = send(client, "bac xiu")
        assert r["status"] == "reply" and "Bạc Xỉu size L giá" in r["text"]


@pytest.mark.parametrize("message", ["cam on shop", "ok", "chao shop", "thoi em ve", "khong", "da"])
def test_social_is_never_asked_back(message):
    assert unclear.after(Decision(reply="Dạ, bạn cần gì cứ nhắn mình nhé!"), False, message, [], []) is None


def test_social_typed_wrong_follows_the_model(products):
    assert unclear.after(Decision(reply="Dạ, cảm ơn bạn đã ghé Meow Coffee ạ!"), False, "cma on", [], products) is None


def test_menu_word_alone_shows_that_kind(products):
    d = unclear.after(Decision(reply="Dạ, bạn muốn hỏi món nào ạ?"), False, "ca phe", [], products)
    assert d.calls[0].name == "goi_y" and normalize(d.calls[0].args.loai) == "ca phe"
