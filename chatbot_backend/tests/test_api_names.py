"""LLM_MODE=api: tên món model tra phải đúng tên trong menu. Món quán không có thì nói không có, không lấy giá / thành phần của món gần giống.

Lỗi thật khi thử app 29/12/2026: model gửi đúng "Trà sữa dâu", "Cà phê dừa", "Hồng trà", backend trả lời bằng Trà sữa hạt dẻ, Cà phê sữa, Trà ổi hồng."""

import pytest
from test_api_llm import api, cards, reply, send  # noqa: F401 — api là fixture
from test_main_tools import call, make  # noqa: F401

from app import answers, catalog
from app import tools as T

WRONG = [("Trà sữa dâu", "Trà sữa hạt dẻ"), ("Cà phê dừa", "Cà phê sữa"), ("Hồng trà", "Trà ổi hồng")]


def look(name, field="gia", **more):
    return ("tra_mon", {"ten": name, "hoi": field, **more})


@pytest.mark.parametrize("field", ["gia", "con_ban", "thanh_phan", "nong_da", "vi", "tat_ca"])
@pytest.mark.parametrize("name, guess", WRONG)
def test_a_dish_we_do_not_have_is_never_answered_as_another(api, menu, name, guess, field):  # noqa: F811
    client, _ = api(reply(look(name, field)))
    turn = send(client, "hỏi món")
    assert turn["status"] == "reply" and turn["text"] == answers.missing(name, menu.products())
    assert turn["text"].startswith(f'Dạ, quán không có đúng món "{name}". Gần nhất trong menu có ')
    assert "vẫn đang bán" not in turn["text"] and f"{guess} gồm" not in turn["text"] and f"{guess} có giá" not in turn["text"]


@pytest.mark.parametrize("name, dish", [("ca phe sua", "Cà phê sữa"), ("CÀ PHÊ SỮA", "Cà phê sữa"), ("cf sữa", "Cà phê sữa"), ("tra oi hong", "Trà ổi hồng"), ("  Trà   vải ", "Trà vải")])
def test_marks_capitals_and_short_forms_are_the_same_name(api, menu, name, dish):  # noqa: F811
    client, _ = api(reply(look(name)))
    assert send(client, "giá nhiêu")["text"] == T.run_simple(T.parse_call("tra_mon", {"ten": dish, "hoi": "gia"}), menu)[1]


@pytest.mark.parametrize("name, dish", [("bạc sỉu", "Bạc Xỉu"), ("tra oi hog", "Trà ổi hồng"), ("matcha late", "Matcha Latte")])
def test_a_typo_is_answered_with_the_nearest_dish(api, name, dish):  # noqa: F811
    client, _ = api(reply(look(name)))
    text = send(client, "giá nhiêu")["text"]
    assert text.startswith(f'Dạ, quán không có đúng món "{name}". Gần nhất trong menu có ') and dish in text


def test_a_name_shared_by_many_dishes_still_asks_which(api):  # noqa: F811
    client, _ = api(reply(look("cà phê")))
    turn = send(client, "cà phê bao nhiêu")
    assert turn["status"] == "clarify" and "Bạn muốn hỏi món nào" in turn["text"]


def test_two_dishes_with_the_same_name_are_not_picked_by_menu_order(api, menu):  # noqa: F811
    first = next(p for p in menu.products() if p["name"] == "Trà vải")
    menu.set_products([*menu.products(), {**first, "id": "trung", "name": "TRÀ VẢI", "price": {"S": 99000}, "ingredients": ["Đậu phộng"]}])
    assert catalog.exact("Trà vải", menu.products()) is None
    client, _ = api(reply(look("Trà vải")), reply(look("Trà vải", "thanh_phan")))
    assert send(client, "trà vải nhiêu")["status"] == "clarify"
    turn = send(client, "mình dị ứng đậu phộng, trà vải có gì")
    assert turn["status"] == "handoff" and turn["text"] == answers.HANDOFF


def test_each_dish_in_one_message_is_checked_on_its_own(api, menu):  # noqa: F811
    client, _ = api(reply(look("Cà phê sữa"), look("Hồng trà")), reply(("goi_y", {"loai_mon": ["trà"]}), look("Hồng trà")))
    text = send(client, "cà phê sữa với hồng trà nhiêu")["text"]
    price = T.run_simple(T.parse_call("tra_mon", {"ten": "Cà phê sữa", "hoi": "gia"}), menu)[1]
    assert price in text and 'uán không có đúng món "Hồng trà"' in text
    both = send(client, "gợi ý trà đi, hồng trà nhiêu")  # đi kèm gợi ý món cũng vậy
    assert both["status"] == "recommend" and cards(both) and 'uán không có đúng món "Hồng trà"' in both["text"]


@pytest.mark.parametrize("name, guess", [*WRONG, ("bạc sỉu", "Bạc Xỉu"), ("cà phê", "Cà phê sữa"), ("sữa trà đào", "Trà Đào Cam Sả")])
@pytest.mark.parametrize("message, from_model", [("mình dị ứng sữa, món này có gì", ()), ("câu lưới không bắt được", (("chuyen_nhan_vien", {"ly_do": "di_ung"}),))])
def test_health_keeps_only_dishes_named_exactly(api, name, guess, message, from_model):  # noqa: F811
    """Người đang nói chuyện dị ứng: không nêu thành phần của món khác, cũng không giới thiệu món gần giống."""
    client, _ = api(reply(look(name, "thanh_phan"), *from_model), reply(look("Trà vải", "thanh_phan"), look(name, "thanh_phan"), *from_model))
    alone = send(client, message)
    assert alone["status"] == "handoff" and alone["text"] == answers.HANDOFF and "tabs" not in alone
    mixed = send(client, message)
    assert mixed["status"] == "handoff" and "Trà vải gồm" in mixed["text"] and mixed["text"].endswith(answers.HEALTH_TOO)
    assert guess not in mixed["text"] and "Gần nhất" not in mixed["text"]


@pytest.mark.parametrize("name, guess", WRONG)
def test_v2_still_answers_as_before(make, name, guess):  # noqa: F811
    """Model chạy Ollama không được đưa menu nên hay gõ lệch tên: vẫn dùng cách khớp gần đúng."""
    client, _ = make(call("tra_mon", ten=name, hoi="gia"))
    assert guess in send(client, "món này giá bao nhiêu")["text"]
