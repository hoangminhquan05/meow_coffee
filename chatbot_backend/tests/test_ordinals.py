"""Câu chỉ chọn số thứ tự sau thẻ gợi ý → đúng món trong thẻ, không gọi model."""

import json

import pytest
from test_main_tools import call, make, send  # noqa: F401 — fixture make

from app import answers, catalog
from app.catalog import normalize
from app.debug_log import DebugLog
from app.llm import Decision
from app.ordinals import LAST, parse, pick


@pytest.mark.parametrize("message,n", [
    ("số 2", 2), ("Số 2?", 2), ("số hai", 2), ("món thứ 2", 2), ("món thứ hai", 2), ("món số 3 nhé", 3), ("cái đầu tiên", 1),
    ("món đầu tiên đi", 1), ("đầu tiên", 1), ("cái thứ nhất", 1), ("cái thứ nhì", 2), ("món thứ tư", 4), ("cái cuối", LAST),
    ("món cuối cùng ạ", LAST), ("cho mình món số 2 nha", 2), ("lấy cái thứ 3 đi shop", 3), ("món 2", 2),
    ("số 2 thì sao", 2), ("vậy còn số 1", 1), ("số 12", 12), ("số 0", 0)])
def test_whole_sentence_is_an_ordinal(message, n):
    assert parse(message) == n
    assert parse(normalize(message)) == n


@pytest.mark.parametrize("message", [
    "2 ly", "cho 2 người", "cho mình 2 ly", "lấy 2 cái", "2 món", "đi 2 người", "2", "size 2", "thứ 2", "thứ 2 quán mở không",
    "số 2 còn không", "món thứ 2 giá bao nhiêu", "món đầu tiên có gì", "số điện thoại", "cho xin số", "số 0901234567",
    "số 2 đường Nguyễn Huệ", "món thứ 2 và thứ 3", "lần đầu tiên tới quán", "món nào số 1", "món ba chỉ", "món nấm",
    "cuối tuần mở không", "đầu tháng", "số 2 người", "gợi ý 2 món", "món 2 người uống", "rẻ hơn", "ly thứ 2 giảm giá không"])
def test_other_sentences_are_left_to_the_model(message):
    assert parse(message) is None
    assert parse(normalize(message)) is None


CARDS = [{"product_id": "a", "name": "Trà A"}, {"product_id": "b", "name": "Trà B"}, {"product_id": "c", "name": "Trà C"}]
REC = {"status": "recommend", "constraints": {"shown": ["a", "b", "c"]}, "tabs": {"personal": CARDS, "popular": []}}
MENU = [{"id": "a", "name": "Trà A"}, {"id": "b", "name": "Trà B mới"}]


def test_pick_follows_the_order_of_the_cards():
    assert [pick(m, [REC], MENU)[0] for m in ("số 1", "số 2", "số 3", "cái cuối")] == ["Trà A", "Trà B mới", "Trà C", "Trà C"]


def test_pick_uses_the_latest_cards():
    newer = {"status": "recommend", "constraints": {"shown": ["c"]}, "tabs": {"popular": CARDS[2:]}}
    looked_up = {"status": "reply", "tools": [{"name": "tra_mon"}]}
    assert pick("số 1", [REC, newer, looked_up], MENU) == ("Trà C", None)


def test_out_of_range_asks_again():
    for m in ("số 4", "số 0", "món thứ 10"):
        name, text = pick(m, [REC], MENU)
        assert name is None and "gợi ý 3 món" in text and "(1–3)" in text
    one = {**REC, "constraints": {"shown": ["a"]}}
    assert "1 món là Trà A" in pick("số 2", [one], MENU)[1]


def test_no_cards_or_newer_list_is_left_to_the_model():
    asked = {"status": "clarify", "tools": [{"name": "tra_mon"}], "assistant": "Bạn muốn hỏi món nào: A, B?"}
    assert pick("số 2", [], MENU) == pick("số 2", [{"status": "reply"}], MENU) == (None, None)
    assert pick("số 2", [REC, asked], MENU) == (None, None)
    assert pick("2 ly", [REC], MENU) == (None, None)


def test_every_menu_name_is_found_exactly(menu):
    """Tên lấy từ thẻ đưa vào tra_mon phải ra đúng 1 món ("Bạc Xỉu" không lẫn "Bạc xỉu kem muối")."""
    products = menu.products()
    for p in products:
        assert [x["id"] for x in catalog.match(p["name"], products)] == [p["id"]]


def test_second_card_end_to_end_without_the_model(make, tmp_path):  # noqa: F811
    log = tmp_path / "log.jsonl"
    client, llm = make(call("goi_y", gia="dưới 30k", nong_da="da"), debug_log=DebugLog(log))
    with client:
        cards = send(client, "gợi ý món mát dưới 30k", location_skipped=True)["tabs"]["personal"]
        for word, card in (("số 2", cards[1]), ("cái đầu tiên", cards[0]), ("món thứ 3", cards[2])):
            r = send(client, word)
            assert r["status"] == "reply" and r["text"].startswith(f"Dạ, {card['name']} ") and "giá" in r["text"]
        far = send(client, "số 7")
        assert far["status"] == "clarify" and "(1–5)" in far["text"] and far["id"]
        assert len(llm.calls) == 1  # chỉ câu gợi ý gọi model
    rows = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()]
    assert [r["chon_so"] for r in rows] == [False, True, True, True, True]
    assert rows[1]["giay_goi_1"] is None and rows[1]["cong_cu"][0]["tham_so"]["ten"] == cards[1]["name"]


def test_model_keeps_its_own_dishes_after_the_cards(make):  # noqa: F811
    """28/12/2026: "thứ 2" là ngày hoặc khách hỏi hai món → code không đổi món model đã tra đúng."""
    client, llm = make(call("goi_y", nong_da="da"))
    with client:
        names = [c["name"] for c in send(client, "gợi ý món mát", location_skipped=True)["tabs"]["personal"]]
        for message, dishes in ((f"Thứ 2 này {names[0]} giá bao nhiêu?", names[:1]), ("ly thứ 2 với ly thứ 3 khác nhau chỗ nào em", names[1:3])):
            llm.steps[:] = [Decision(calls=tuple(call("tra_mon", ten=n, hoi="gia").calls[0] for n in dishes))]
            text = send(client, message)["text"]
            assert [n for n in names if n in text] == dishes, text


def test_pick_works_after_cheaper_had_nothing_left(make):  # noqa: F811
    """Đúng chuỗi lỗi trên app thật: gợi ý → "rẻ hơn" (hết món rẻ hơn) → "số 2"."""
    client, llm = make(call("goi_y", gia="dưới 30k", nong_da="da"), call("goi_y", so_voi_truoc="re_hon"))
    with client:
        cards = send(client, "gợi ý món mát dưới 30k", location_skipped=True)["tabs"]["personal"]
        assert "đã là món đá rẻ nhất" in send(client, "rẻ hơn", location_skipped=True)["text"]
        assert cards[1]["name"] in send(client, "số 2")["text"] and len(llm.calls) == 2


def test_picked_dish_is_in_history_for_the_model(make):  # noqa: F811
    client, llm = make(call("goi_y", gia="dưới 30k", nong_da="da"), call("chuyen_nhan_vien", ly_do="don_hang"))
    with client:
        cards = send(client, "gợi ý món mát dưới 30k", location_skipped=True)["tabs"]["personal"]
        send(client, "số 2")
        send(client, "đặt món đó đi")
        history, _m = llm.calls[-1]
        assert history[-1]["tools"] == [{"name": "tra_mon", "args": {"ten": cards[1]["name"], "hoi": "gia"}}]


def test_without_cards_the_model_is_asked(make):  # noqa: F811
    client, llm = make(call("tra_mon", ten="bạc xỉu", hoi="gia"))
    with client:
        assert send(client, "số 2")["text"] != answers.HANDOFF and len(llm.calls) == 1
