"""LLM_MODE=api: khuôn riêng (api_contract.py), lớp kết nối (api_llm.py) và cách nối vào app. Không gọi mạng thật."""

import hashlib
import importlib.util
import itertools
import json
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from app import answers, api_contract, api_llm, compare, config, firebase, handoff_echo, main, no_info, ordinals, recommend, safety, said, tools, unclear
from app.api_llm import ApiLLM
from app.debug_log import DebugLog
from app.history import MemoryHistory
from app.llm import ToolLLM
from app.main import LAYERS, Deps, create_app, rules_for
from app.schemas import Intent

KEY = "khoa-bi-mat-1234567890"
URL = "https://ai.test/v1"


def reply(*calls, content=None, usage=None, finish="tool_calls"):
    """Trả lời chuẩn OpenAI: mỗi lời gọi là (tên, tham số)."""
    return httpx.Response(200, json={
        "choices": [{"message": {"content": content, "tool_calls": [
            {"id": str(i), "type": "function", "function": {"name": n, "arguments": a if isinstance(a, str) else json.dumps(a, ensure_ascii=False)}}
            for i, (n, a) in enumerate(calls)]}, "finish_reason": finish}],
        "usage": usage or {"prompt_tokens": 2700, "completion_tokens": 30, "total_tokens": 2730}})


@pytest.fixture
def api(menu, tmp_path, monkeypatch):
    """(app chạy đúng cấu hình LLM_MODE=api, các nội dung đã gửi). steps: Response hoặc lỗi cần ném."""
    monkeypatch.setattr(api_llm, "RETRY_AFTER", 0)

    def _make(*steps, model="model-thu", **deps):
        sent, left = [], list(steps)

        def server(request):
            sent.append(SimpleNamespace(url=str(request.url), key=request.headers["authorization"], body=json.loads(request.content)))
            step = left.pop(0)
            if isinstance(step, Exception):
                raise step
            return step

        key = tmp_path / "key.txt"
        key.write_text(KEY + "\n", encoding="utf-8-sig")
        llm = ApiLLM(URL, model, key, menu.products, client=httpx.Client(transport=httpx.MockTransport(server)), usage_path=tmp_path / "usage.jsonl")
        app = create_app(Deps(menu=menu, llm=llm, verify_uid=lambda t: "uid-A", history=MemoryHistory(), model_writes=False,
                              debug_log=DebugLog(tmp_path / "chat.jsonl"), **rules_for("api"), **deps))
        return TestClient(app), sent
    return _make


def send(client, message, **extra):
    r = client.post("/assistant/chat", headers={"Authorization": "Bearer t"},
                    json={"message": message, "request_id": uuid.uuid4().hex, "location_skipped": True, **extra})
    assert r.status_code == 200, r.text
    return r.json()


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def cards(turn):
    return [c["name"] for tab in turn["tabs"].values() for c in tab or []]


# ---- khuôn và bộ chuyển đổi --------------------------------------------------------------------

def test_contract_is_the_one_that_was_graded():
    """Đổi khuôn hay lời dặn (kể cả qua tools.TOOLS của v2) → điểm đã chấm không còn đúng: chấm lại bằng bộ câu mới rồi mới sửa dấu này."""
    text = json.dumps([api_contract.TOOLS, api_contract.PROMPT], ensure_ascii=False, sort_keys=True)
    assert hashlib.sha256(text.encode()).hexdigest() == "889d8145d7e7fb8a11901b8d25e79b5c33dc498d5fda75e68b281d9ec5702d82"


def same(a: dict) -> dict:
    return {k: sorted(v) if isinstance(v, list) else v for k, v in a.items()}


def merged(a: dict) -> dict:
    out = {k: v for k, v in a.items() if k not in ("loai_mon", "co_nguyen_lieu")}
    return out | {"muon": [*(a.get("loai_mon") or []), *(a.get("co_nguyen_lieu") or [])]}


CONDITIONS = [
    {k: v for k, v in zip(("loai_mon", "co_nguyen_lieu", "tranh", "vi_muon", "vi_tranh"), combo) if v}
    for combo in itertools.product(([], ["trà"], ["trà sữa", "cacao"]), ([], ["xoài"], ["trân châu", "sữa dừa"]), ([], ["sữa"], ["trân châu", "trà"]),
                                   ([], ["ít ngọt"], ["chua", "ngọt"]), ([], ["đắng"], ["béo", "thanh"]))]
PRICES = [{}, {"gia_duoi": 30000}, {"gia_toi_da": 30000}, {"gia_tren": 25000}, {"gia_toi_thieu": 25000}, {"gia_toi_thieu": 20000, "gia_toi_da": 30000},
          {"gia_tren": 20000, "gia_duoi": 30000}, {"xep_gia": "re"}, {"xep_gia": "dat_nhat"}]
OTHERS = [{}, {"size": "L"}, {"nong_da": "nong"}, {"khong_ca_phe": True}, {"so_voi_truoc": "re_hon"}, {"ban_chay": True}, {"mon_khac": True},
          {"size": "M", "nong_da": "da", "khong_ca_phe": True, "mon_khac": True}]


def test_every_condition_survives_the_trip_to_the_backend_and_back(products):
    """Điều kiện tránh, giá, size, loại món… → khuôn cũ → lịch sử → khuôn mới: không mất, không đổi nghĩa."""
    turns = itertools.cycle(OTHERS)
    for want in [*({**a, **price, **next(turns)} for a, price in itertools.product(CONDITIONS, PRICES)),
                 *({**price, **other} for price, other in itertools.product(PRICES, OTHERS))]:
        call = api_contract.to_call("goi_y", api_contract.check("goi_y", want))
        back = api_contract.from_history("goi_y", call.args.model_dump(exclude_defaults=True), products)
        # "xoài" có trong tên món nên quay về thành loại món thay vì nguyên liệu: backend hiểu y như nhau
        assert same(merged(back)) == same(merged(want)), (want, back)
        assert api_contract.to_call("goi_y", api_contract.check("goi_y", back)) == call


def test_backend_reads_the_same_conditions(products):
    """Phía backend: lấy đúng vị, loại, thứ cần tránh, mức giá từ lời gọi đã đổi."""
    call = api_contract.to_call("goi_y", {"loai_mon": ["Trà", "trà sữa"], "co_nguyen_lieu": ["Trân châu"], "tranh": ["sữa dừa, sữa đặc", "cà phê"],  # model gộp hai thứ vào một phần tử
                                         
                                          "vi_muon": ["thanh"], "vi_tranh": ["ngọt"], "gia_duoi": 30000, "size": "L"})
    want_t, avoid_t, want, avoid = recommend.like_parts(call.args.loai)
    assert (want_t, avoid_t, want, avoid) == ({"light"}, {"sweet"}, [["tra", "tra sua"], ["tran chau"]], ["sua dua", "sua dac"])
    ask = call.args.ask()
    assert (ask.no_coffee, ask.size, recommend.parse_price_range(ask.gia).hi_op) == (True, "L", "lt")


def test_no_sugar_is_never_claimed(api, menu, products, monkeypatch):
    """Codex 28/12/2026: món ghi ít ngọt mà nguyên liệu có Đường vẫn được giới thiệu là "món không đường"."""
    sweet = {"id": "duong1", "name": "Matcha có đường", "category": "Trà sữa", "price": {"S": 20000}, "is_available": True, "temperature": "cold",
             "ingredients": ["Bột trà xanh", "Đường"], "tastes": ["less_sweet"]}
    plain = {**sweet, "id": "duong2", "name": "Matcha mộc", "ingredients": ["Bột trà xanh"]}
    syrup = {**sweet, "id": "duong3", "name": "Trà siro", "category": "Trà trái cây", "ingredients": ["Trà", "Nước đường"], "tastes": ["sweet"]}
    fruit = {**syrup, "id": "duong4", "name": "Trà quả", "ingredients": ["Trà", "Vải"]}
    monkeypatch.setattr(menu, "products", lambda: [*products, sweet, plain, syrup, fruit])
    client, sent = api(reply(("goi_y", {"tranh": ["đường"]})), reply(("goi_y", {"tranh": ["Nước đường", "sữa"], "vi_muon": ["ngọt"]})), reply(("goi_y", {})))
    first = send(client, "có món nào không đường")
    assert first["status"] == "recommend" and "chưa có thông tin về món không đường" in first["text"] and "Món ít ngọt" in first["text"]
    assert "Matcha mộc" in cards(first) and "Matcha có đường" not in cards(first)
    assert "không đường" not in json.dumps(first["tabs"], ensure_ascii=False)
    second = send(client, "ngọt mà khỏi nước đường, khỏi sữa")
    assert "món ngọt" in second["text"].lower() and "ít ngọt" not in second["text"]
    assert "Trà quả" in cards(second) and "Trà siro" not in cards(second)
    send(client, "gì cũng được")
    asked = [json.loads(m["tool_calls"][0]["function"]["arguments"]) for m in sent[2].body["messages"] if m.get("tool_calls")]
    assert asked[0] == {"tranh": ["đường"]} and set(asked[1]["tranh"]) == {"đường", "sữa"} and asked[1]["vi_muon"] == ["ngọt"]


@pytest.mark.parametrize("sep", [", ", "; ", " và ", " hoặc ", "/", " & ", " hay "])
def test_two_things_in_one_item_are_both_avoided(api, products, sep):
    """Codex 28/12/2026: `tranh: ["sữa, trân châu"]` thành "không sữa trân châu" nên vẫn gợi ý Bạc Xỉu."""
    client, _ = api(reply(("goi_y", {"tranh": [f"sữa{sep}trân châu"]})), reply(("goi_y", {"tranh": ["sữa", "trân châu"]})))
    shown = cards(send(client, "đừng cho hai thứ đó"))
    assert shown and shown == cards(send(client, "đừng cho hai thứ đó"))
    assert not [p["name"] for p in products if p["name"] in shown and any("sữa" in i.lower() or "trân châu" in i.lower() for i in p["ingredients"])]


def test_every_pair_of_price_limits_keeps_its_open_or_closed_end():
    lows, highs = {"gia_tren": "gt", "gia_toi_thieu": "gte"}, {"gia_duoi": "lt", "gia_toi_da": "lte"}
    for (lo, lo_op), (hi, hi_op) in itertools.product([(None, None), *lows.items()], [(None, None), *highs.items()]):
        want = {k: v for k, v in ((lo, 20000), (hi, 25500)) if k}
        r = recommend.parse_price_range(api_contract.to_call("goi_y", api_contract.check("goi_y", want)).args.gia)
        assert r == (recommend.PriceRange(20000 if lo else None, lo_op, 25500 if hi else None, hi_op) if want else None), want
    assert api_contract.check("goi_y", {"gia_toi_thieu": 25000, "gia_toi_da": 25000})  # đúng 25k


@pytest.mark.parametrize("name, args, where", [
    ("dat_mon", {}, "công cụ lạ"),
    ("goi_y", {"loai": "trà"}, "goi_y: có ô lạ"),  # ô của khuôn cũ
    ("goi_y", {"vi_muon": ["cay nồng"]}, "goi_y: ô vi_muon "),
    ("goi_y", {"vi_tranh": "ngọt"}, "goi_y: ô vi_tranh "),
    ("goi_y", {"tranh": ["sữa", 3]}, "goi_y: ô tranh "),
    ("goi_y", {"gia_duoi": "30k"}, "goi_y: ô gia_duoi "),
    ("goi_y", {"gia_duoi": 0}, "goi_y: ô gia_duoi "),
    ("goi_y", {"gia_duoi": True}, "goi_y: ô gia_duoi "),
    ("goi_y", {"khong_ca_phe": "true"}, "goi_y: ô khong_ca_phe "),
    ("goi_y", {"size": "XL"}, "goi_y: ô size "),
    ("goi_y", {"gia_duoi": 30000, "gia_toi_da": 25000}, "hai ô trái nhau"),
    ("goi_y", {"vi_muon": ["ngọt"], "vi_tranh": ["ngọt"]}, "hai ô trái nhau"),
    ("goi_y", {"tranh": ["x" * 250]}, "goi_y: "),
    *(("goi_y", {box: ["sữa", x]}, f"goi_y: ô {box} trống") for box in ("tranh", "loai_mon", "co_nguyen_lieu") for x in ("  ", "\t", ",", "và", " & , ")),
    ("goi_y", {"tranh": ["hoặc"]}, "goi_y: ô tranh trống"),
    ("goi_y", {"tranh": ["/"]}, "goi_y: ô tranh trống"),
    ("tra_mon", {"ten": "\t", "hoi": "gia"}, "tra_mon: ô ten trống"),
    ("goi_y", {"tranh": ["vị chua"]}, "điều kiện khác ý"),  # khuôn cũ đọc "không vị chua" thành MUỐN chua
    ("goi_y", {"gia_toi_thieu": 30000, "gia_toi_da": 20000}, "khoảng giá ngược"),
    ("goi_y", {"gia_tren": 25000, "gia_toi_da": 25000}, "khoảng giá ngược"),
    ("goi_y", {"gia_duoi": 30}, "đọc giá khác ý"),
    ("goi_y", {"gia_duoi": 2_000_000}, "đọc giá khác ý"),
    ("tra_mon", {"ten": "Trà vải"}, "thiếu hoi"),
    ("tra_mon", {"ten": "Trà vải", "hoi": "calo"}, "tra_mon: ô hoi "),
    ("chua_co_thong_tin", {"chu_de": "bể bơi"}, "chua_co_thong_tin: ô chu_de "),
    ("noi_chuyen", {"cau": 5}, "noi_chuyen: ô cau "),
    ("goi_y", "{hỏng", "không đọc được"),
])
def test_bad_arguments_ask_again_and_are_logged(api, tmp_path, name, args, where):
    """Sai khuôn → hỏi lại khách và ghi nhật ký chỗ sai; không bỏ ô sai rồi trả lời như thường. Lời gọi đúng đi kèm cũng không chạy."""
    client, _ = api(reply(("tra_mon", {"ten": "Trà vải", "hoi": "gia"}), (name, args)))
    turn = send(client, "cho mình món gì đó")
    assert (turn["status"], turn["text"]) == ("clarify", answers.CLARIFY)
    [row] = rows(tmp_path / "chat.jsonl")
    assert row["loi"] == "BadCall" and where in row["goi_model"][0]["loi"]
    assert "cay nồng" not in json.dumps(row, ensure_ascii=False)  # chỉ nêu tên ô, không chép giá trị


def test_argument_the_backend_cannot_do_yet_is_logged(api, tmp_path, caplog):
    client, _ = api(reply(("goi_y", {"gia_duoi": 30000, "xep_gia": "re"})))
    assert "dưới 30.000đ" in send(client, "món rẻ nhất dưới 30k")["text"]
    assert rows(tmp_path / "chat.jsonl")[0]["goi_model"][0]["api"]["bo_qua"] == ["xep_gia"] and "xep_gia" in caplog.text


# ---- tham chiếu hội thoại ----------------------------------------------------------------------

def test_model_sees_cards_numbered_like_the_customer_and_its_own_conditions(api):
    client, sent = api(reply(("goi_y", {"loai_mon": ["trà sữa"], "tranh": ["trân châu"], "gia_toi_da": 30000, "size": "S"})),
                       reply(("tra_mon", {"ten": "Trà sữa sen xanh dừa", "hoi": "gia"})))
    shown = cards(send(client, "trà sữa size S không trân châu tối đa 30k"))
    send(client, "ly thứ 2 bao nhiêu")
    _, user, call, result, text, now = sent[1].body["messages"]
    assert user["content"].startswith("trà sữa") and now == {"role": "user", "content": "ly thứ 2 bao nhiêu"}
    assert json.loads(call["tool_calls"][0]["function"]["arguments"]) == {"loai_mon": ["trà sữa"], "tranh": ["trân châu"], "gia_toi_da": 30000, "size": "S"}
    assert result["tool_call_id"] == call["tool_calls"][0]["id"]
    assert len(shown) >= 2 and all(f"[{i}] {name}" in result["content"] for i, name in enumerate(shown, 1))
    assert text["role"] == "assistant"


def test_other_dishes_are_really_other(api, tmp_path):
    client, _ = api(reply(("goi_y", {"loai_mon": ["trà"]})), reply(("goi_y", {"loai_mon": ["trà"], "mon_khac": True})), reply(("goi_y", {"loai_mon": ["trà"]})))
    first, other, again = (cards(send(client, m)) for m in ("có trà gì", "còn món nào khác không", "cho xem lại các món trà"))
    assert other and not set(first) & set(other) and again == first  # chỉ bỏ món đã đưa khi model nói khách muốn món khác
    assert [x["lop"] for r in rows(tmp_path / "chat.jsonl") for x in r["cac_lop"]] == ["mon_khac"]  # không ghi nhầm là luật said


def test_history_written_by_v2_is_readable(tmp_path):
    """Đổi local → api giữa chừng: lượt cũ của v2 (ô trùng mặc định không được lưu) vẫn thành lời gọi đúng khuôn."""
    (tmp_path / "key.txt").write_text(KEY, encoding="utf-8")
    out = ApiLLM(URL, "m", tmp_path / "key.txt", lambda: []).messages([{"user": "trà vải sao", "assistant": "Dạ…", "tools": [{"name": "tra_mon", "args": {"ten": "Trà vải"}}, {"name": "chuyen_nhan_vien", "args": {}}],
                         "tool_result": "…"}], "ok")
    got = [json.loads(c["function"]["arguments"]) for c in out[2]["tool_calls"]]
    assert got == [{"hoi": "tat_ca", "ten": "Trà vải"}, {"ly_do": "ngoai_pham_vi"}]
    for c, args in zip(out[2]["tool_calls"], got):
        assert api_contract.check(c["function"]["name"], args)


# ---- nối vào app -------------------------------------------------------------------------------

RULES = [(no_info, "topics"), (no_info, "hours_if_asked"), (no_info, "keep"), (unclear, "asked"), (unclear, "co_chua"), (unclear, "resolve"), (unclear, "two_meanings"),
         (unclear, "after"), (unclear, "that_one"), (unclear, "still_unclear"), (unclear, "give_up"), (safety, "other_part"), (safety, "for_model"),
         (compare, "recheck"), (compare, "keep_said_price"), (handoff_echo, "recheck"), (ordinals, "fix_middle"), (ordinals, "fix_nth"), (ordinals, "pick"),
         (said, "complete"), (said, "seen"), (said, "continues")]


def test_api_mode_never_runs_the_language_rules(api, monkeypatch):
    """Gài lỗi vào mọi hàm của 9 luật + ordinals.pick rồi chat các câu vốn kích hoạt chúng ở v2: không hàm nào được chạy."""
    for module, name in RULES:
        monkeypatch.setattr(module, name, lambda *a, _n=f"{module.__name__}.{name}", **k: pytest.fail(f"luật {_n} đã chạy"))
    talk = [("quán có wifi không, mấy giờ đóng cửa", reply(("chua_co_thong_tin", {"chu_de": "wifi"}), ("thong_tin_quan", {"chu_de": "gio_mo_cua"}))),
            ("món đá không cà phê dưới 30k", reply(("goi_y", {"nong_da": "da"}))),
            ("rẻ hơn chút, còn món nào khác không", reply(("goi_y", {"so_voi_truoc": "re_hon"}))),
            ("cái giữa bao nhiêu", reply(("tra_mon", {"ten": "Trà vải", "hoi": "gia"}))),
            ("số 2", reply(("tra_mon", {"ten": "Trà ổi hồng", "hoi": "gia"}))),
            ("mình dị ứng sữa, trà vải có gì", reply(("tra_mon", {"ten": "Trà vải", "hoi": "thanh_phan"}))),
            ("vậy giá sao", reply(("chuyen_nhan_vien", {"ly_do": "ngoai_pham_vi"}))),
            ("chua", reply(("hoi_lai", {"cau": "Bạn muốn vị chua đúng không ạ?"})))]
    client, sent = api(*(r for _, r in talk))
    for message, _ in talk:
        send(client, message)
    assert [s.body["messages"][-1]["content"] for s in sent] == [m for m, _ in talk]  # câu nào cũng tới model, nguyên văn, đúng một lần
    assert rules_for("api")["off"] == LAYERS.keys()


def test_health_filter_still_runs(api, tmp_path):
    client, _ = api(reply(("goi_y", {"tranh": ["sữa"]})))
    turn = send(client, "mình dị ứng sữa, uống gì được")
    assert turn["status"] == "handoff" and "tabs" not in turn and rows(tmp_path / "chat.jsonl")[0]["luoi_chan"] == "di_ung"


def test_health_seen_only_by_the_model(api, tmp_path):
    """Lưới không bắt được, model nhận ra → không gợi ý món, vẫn trả lời phần hỏi thông tin món."""
    client, _ = api(reply(("goi_y", {}), ("tra_mon", {"ten": "Trà ổi hồng", "hoi": "thanh_phan"}), ("chuyen_nhan_vien", {"ly_do": "suc_khoe"})), guard=lambda m: None)
    turn = send(client, "câu lưới không bắt được")
    assert turn["status"] == "handoff" and "Trà ổi hồng gồm" in turn["text"] and turn["text"].endswith(answers.HEALTH_TOO) and "tabs" not in turn
    assert "model_suc_khoe" in [x["lop"] for x in rows(tmp_path / "chat.jsonl")[0]["cac_lop"]]


@pytest.mark.parametrize("staff, other, text", [
    ({"ly_do": "suc_khoe"}, {"ten": "Trà Atiso", "hoi": "thành phần"}, answers.HANDOFF),  # hoi ngoài danh sách
    ({"ly_do": "mang thai"}, {"ten": "Trà Atiso", "hoi": "thanh_phan"}, answers.HEALTH_TOO),  # lý do hỏng: coi như sức khỏe
    ("{hỏng", {"ten": "Trà Atiso", "hoi": "gia"}, answers.HEALTH_TOO),
])
def test_health_signal_survives_a_broken_call(api, tmp_path, staff, other, text):
    """Codex 28/12/2026: câu này không trúng lưới; lời gọi tra_mon sai khuôn làm mất luôn lời gọi chuyển nhân viên."""
    calls = [("chuyen_nhan_vien", staff), ("tra_mon", other)]
    client, _ = api(reply(*calls), reply(*reversed(calls)))
    for _ in range(2):
        turn = send(client, "Em vừa đón tin hai vạch, món này có dùng được không?")
        assert turn["status"] == "handoff" and turn["text"].endswith(text) and "tabs" not in turn
    for chat, use in zip(rows(tmp_path / "chat.jsonl"), rows(tmp_path / "usage.jsonl"), strict=True):
        assert chat["luoi_chan"] is None and chat["goi_model"][0]["api"]["loi_khuon"] and use["ket_qua"] == "loi_khuon"


def test_other_staff_reasons_survive_a_broken_call_too(api):
    client, _ = api(reply(("tra_mon", {"ten": "Trà vải"}), ("chuyen_nhan_vien", {"ly_do": "don_hang"})))
    assert send(client, "đơn của mình đâu rồi")["status"] == "handoff"


def test_staff_and_suggestion_in_one_turn_give_both(api):
    """Codex 28/12/2026: goi_y đi kèm khiếu nại làm mất lời mời nhân viên. Trạng thái handoff để app hiện nút; thẻ món vẫn còn."""
    client, _ = api(reply(("goi_y", {"loai_mon": ["trà"]}), ("chuyen_nhan_vien", {"ly_do": "khieu_nai"})), reply(("goi_y", {"loai_mon": ["trà"], "so_voi_truoc": "re_hon"})))
    first = send(client, "hôm qua giao trễ quá, thôi cho xem trà đi")
    assert first["status"] == "handoff" and answers.HANDOFF in first["text"] and cards(first)
    cheaper = send(client, "rẻ hơn chút")  # lượt trước vẫn được nhớ là một lượt gợi ý
    top = max(c["price"] for tab in first["tabs"].values() for c in tab or [])
    assert cheaper["status"] != "clarify" or "rẻ hơn khoảng bao nhiêu" not in cheaper["text"]
    assert all(c["price"] < top for tab in (cheaper.get("tabs") or {}).values() for c in tab or [])


def test_suggestion_with_other_questions_answers_all(api, menu):
    """T02.1, T01.2: trước đây chỉ gợi ý, mất phần phí giao và vị món. Lượt sau model cũng đọc lại được phần đã tra."""
    calls = [("goi_y", {"loai_mon": ["trà"]}), ("phi_giao_hang", {}), ("tra_mon", {"ten": "Trà ổi hồng", "hoi": "gia"})]
    client, sent = api(reply(*calls), reply(*calls, ("chuyen_nhan_vien", {"ly_do": "khieu_nai"})))
    turn = send(client, "gợi ý trà đi, ổi hồng nhiêu, có ship hông")
    price = answers.answer(Intent(action="search_menu", query="Trà ổi hồng", field="price"), menu)[1]
    text = turn["text"]
    assert turn["status"] == "recommend" and cards(turn) and price.removeprefix("Dạ, ") in text and text.count("Dạ, ") == 1
    assert text.index("quán có giao hàng") < text.index("Trà ổi hồng") < text.index("cho bạn:")  # câu gợi ý đứng sát thẻ món
    again = send(client, "vậy á")
    assert again["status"] == "handoff" and answers.HANDOFF in again["text"] and cards(again)
    seen = next(m["content"] for m in sent[1].body["messages"] if m["role"] == "tool")
    assert "quán có giao hàng" in seen and "Thẻ món: [1] " in seen


def test_answer_cut_short_is_not_used(api, tmp_path):
    """finish_reason = length: có thể thiếu lời gọi cuối → hỏi lại. Lời gọi chuyển nhân viên đã nhận thì vẫn giữ."""
    price = ("tra_mon", {"ten": "Trà ổi hồng", "hoi": "gia"})
    client, _ = api(reply(price, finish="length"), reply(price, ("chuyen_nhan_vien", {"ly_do": "suc_khoe"}), finish="length"))
    turn = send(client, "ổi hồng với trà vải nhiêu")
    assert turn["text"] == answers.CLARIFY and "đ ạ" not in turn["text"]
    assert send(client, "câu lưới không bắt được")["status"] == "handoff"
    assert [(u["ket_qua"], u["ket_thuc"]) for u in rows(tmp_path / "usage.jsonl")] == [("loi_khuon", "length")] * 2


@pytest.mark.parametrize("before", [5, 7])
def test_too_many_calls_never_drop_the_staff_call(api, before):
    """Codex 28/12/2026: năm tra_mon rồi mới tới chuyen_nhan_vien thì lời mời nhân viên bị cắt mất."""
    names = ["Trà ổi hồng", "Trà vải", "Trà Atiso", "Bạc Xỉu", "Cà phê đen", "Cà phê sữa", "Cà phê muối"][:before]
    client, _ = api(reply(*(("tra_mon", {"ten": n, "hoi": "gia"}) for n in names), ("chuyen_nhan_vien", {"ly_do": "don_hang"})))
    turn = send(client, "giá mấy món này, mà đơn hôm qua của mình đâu")
    assert turn["status"] == "handoff" and answers.HANDOFF in turn["text"] and turn["text"].count("đ ạ") >= 3


def test_no_phone_number_shows_the_staff_button(api, menu, monkeypatch):
    """Câu trả lời mời bấm "Chat với nhân viên" thì app phải có nút (chỉ hiện khi handoff)."""
    calls = [("goi_y", {"loai_mon": ["trà"]}), ("chua_co_thong_tin", {"chu_de": "wifi"})]
    client, _ = api(reply(*calls), reply(*calls))
    assert send(client, "gợi ý trà đi, có wifi hông")["status"] == "recommend"
    shop = {k: v for k, v in menu.shop().items() if k != "phone"}
    monkeypatch.setattr(menu, "shop", lambda: shop)
    turn = send(client, "gợi ý trà đi, có wifi hông")
    assert turn["status"] == "handoff" and answers.HANDOFF in turn["text"] and cards(turn)


def test_free_text_without_a_tool_is_never_shown(api, tmp_path):
    client, _ = api(reply(content="Dạ Trà vải chỉ 5.000đ thôi ạ"))
    assert send(client, "trà vải giá sao")["text"] == answers.CLARIFY
    assert rows(tmp_path / "usage.jsonl")[0]["ket_qua"] == "loi_khuon" and "5.000" not in (tmp_path / "usage.jsonl").read_text("utf-8")


def test_no_data_topic_alone_and_with_another_question(api):
    both = reply(("chua_co_thong_tin", {"chu_de": "wifi"}), ("tra_mon", {"ten": "Trà ổi hồng", "hoi": "gia"}))
    client, _ = api(reply(("chua_co_thong_tin", {"chu_de": "wifi"})), both)
    alone = send(client, "có wifi hông")
    assert (alone["status"], "chưa có thông tin về wifi" in alone["text"]) == ("handoff", True)
    text = send(client, "có wifi hông, ổi hồng nhiêu")["text"]
    assert "chưa có thông tin về wifi" in text and "Trà ổi hồng có giá" in text


def test_no_data_topic_survives_the_location_question(api):
    """Hỏi vị trí rồi app gửi lại câu: dùng lời gọi đã có, không gọi API lần hai, không quên phần wifi."""
    client, sent = api(reply(("chua_co_thong_tin", {"chu_de": "wifi"}), ("goi_y", {})), weather=SimpleNamespace(get=lambda lat, lng: None))
    first = send(client, "uống gì giờ, có wifi hông", location_skipped=False)
    assert first["status"] == "ask_location"
    second = send(client, "uống gì giờ, có wifi hông", pending_id=first["pending_id"])
    assert "chưa có thông tin về wifi" in second["text"] and second["tabs"] and len(sent) == 1


def test_real_app_picks_the_right_model(monkeypatch, tmp_path):
    """_production_deps thật: local = v2 với đủ luật, không đụng tới khóa API; api = lớp kết nối riêng, tắt hết luật."""
    (tmp_path / "key.txt").write_text(KEY, encoding="utf-8")
    monkeypatch.setattr(firebase, "init", lambda cfg: None)

    def deps(**llm):
        monkeypatch.setattr(config, "load", lambda: config.Config(project_id="x", credentials_path=tmp_path, llm=config.LLMConfig(**llm)))
        return main._production_deps()

    v2 = deps(mode="local", api_key_file=tmp_path / "khong-co.txt")
    assert isinstance(v2.llm, ToolLLM) and v2.off == frozenset() and v2.pick is ordinals.pick and v2.guard is safety.check
    api_mode = deps(mode="api", api_key_file=tmp_path / "key.txt")
    assert isinstance(api_mode.llm, ApiLLM) and api_mode.off == LAYERS.keys() and api_mode.guard is safety.check
    assert api_mode.pick("số 2", [], []) == (None, None) and not api_mode.model_writes


# ---- lỗi và số đo ------------------------------------------------------------------------------

@pytest.mark.parametrize("steps, error, calls", [
    ([httpx.ReadTimeout("x")], "ApiTimeout", 1),
    ([httpx.ConnectError("x")], "ApiOffline", 1),
    ([httpx.Response(429, text="quota")], "ApiQuota", 1),
    ([httpx.Response(401)], "ApiKeyRejected", 1),
    ([httpx.Response(400, text="API key not valid")], "ApiKeyRejected", 1),
    ([httpx.Response(400, text="bad request")], "ApiError", 1),
    ([httpx.Response(503), httpx.Response(503)], "ApiError", 2),
    ([httpx.Response(200, text="<html>")], "ApiError", 1),
    ([httpx.Response(200, json={"choices": []})], "ApiError", 1),
])
def test_api_errors_are_told_apart_and_customer_sees_ai_down(api, tmp_path, caplog, steps, error, calls):
    client, sent = api(*steps)
    turn = send(client, "trà vải giá sao")
    assert (turn["status"], turn["text"], turn["id"]) == ("handoff", answers.AI_DOWN, None) and len(sent) == calls
    assert rows(tmp_path / "chat.jsonl")[0]["loi"] == error
    assert [r["ket_qua"] for r in rows(tmp_path / "usage.jsonl")] == [error] * calls
    assert KEY not in caplog.text + (tmp_path / "usage.jsonl").read_text("utf-8") + (tmp_path / "chat.jsonl").read_text("utf-8")


def test_overloaded_server_is_tried_once_more(api, tmp_path):
    client, sent = api(httpx.Response(503), reply(("tra_mon", {"ten": "Trà ổi hồng", "hoi": "gia"})))
    assert "Trà ổi hồng có giá" in send(client, "ổi hồng nhiêu")["text"] and len(sent) == 2
    assert rows(tmp_path / "chat.jsonl")[0]["goi_model"][0]["api"]["lan_goi"] == 2


@pytest.mark.parametrize("first_status, calls, slow_head", [(200, 1, False), (200, 1, True), (503, 2, False)])
def test_timeout_is_for_the_whole_answer(menu, tmp_path, monkeypatch, first_status, calls, slow_head):
    """Máy chủ thật nhả từng byte: mỗi lần đọc đều nhanh nên timeout của httpx không bao giờ chạm, cả lượt thì quá hạn."""
    monkeypatch.setattr(api_llm, "RETRY_AFTER", 0.1)
    seen, body = [], reply(("tra_mon", {"ten": "Trà ổi hồng", "hoi": "gia"})).content

    class Drip(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            seen.append(1)
            if first_status != 200 and len(seen) == 1:
                self.send_response(first_status)
                self.send_header("Content-Length", "0")
                return self.end_headers()
            head = f"HTTP/1.0 200 OK\r\nX-Dem: {'x' * 200}\r\nContent-Length: {len(body)}\r\n\r\n".encode()
            at_once, slowly = (b"", head + body) if slow_head else (head, body)
            try:
                self.wfile.write(at_once)
                for i in range(len(slowly)):
                    self.wfile.write(slowly[i:i + 1])
                    time.sleep(0.02)
            except OSError:
                pass  # phía gọi đã bỏ, đúng ý

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Drip)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    key = tmp_path / "key.txt"
    key.write_text(KEY, encoding="utf-8")
    llm = ApiLLM(f"http://127.0.0.1:{server.server_port}/v1", "m", key, menu.products, timeout=0.8, usage_path=tmp_path / "usage.jsonl")
    try:
        started = time.perf_counter()
        with pytest.raises(api_llm.ApiTimeout):
            llm.decide([], "ổi hồng nhiêu")
        assert time.perf_counter() - started < 1.4
    finally:
        server.shutdown()
        server.server_close()
    uses = rows(tmp_path / "usage.jsonl")
    assert (len(seen), len(uses), uses[-1]["ket_qua"], uses[-1]["lan_goi"]) == (calls, calls, "ApiTimeout", calls)
    assert 0.7 <= uses[-1]["giay_tong"] < 1.4


def test_health_question_is_answered_even_when_the_api_is_down(api):
    client, _ = api(httpx.ConnectError("x"))
    turn = send(client, "mình dị ứng sữa, uống gì được")
    assert turn["status"] == "handoff" and turn["text"] == answers.HANDOFF


def test_each_call_is_counted_without_customer_words(api, tmp_path):
    client, sent = api(reply(("tra_mon", {"ten": "Trà ổi hồng", "hoi": "gia"}), usage={"prompt_tokens": 2700, "completion_tokens": 30, "total_tokens": 2790}))
    send(client, "ổi hồng nhiêu tiền vậy shop")
    [use] = rows(tmp_path / "usage.jsonl")
    assert set(use) == {"gio", "model", "ket_qua", "giay", "giay_tong", "lan_goi", "token_vao", "token_ra", "ket_thuc"}
    assert (use["model"], use["ket_qua"], use["token_vao"], use["token_ra"]) == ("model-thu", "ok", 2700, 90)  # gồm phần "suy nghĩ"
    [chat] = rows(tmp_path / "chat.jsonl")
    assert chat["goi_model"][0]["api"]["goi_goc"] == [{"ten": "tra_mon", "tham_so": {"ten": "Trà ổi hồng", "hoi": "gia"}}]
    assert (sent[0].url, sent[0].key, sent[0].body["tool_choice"]) == (f"{URL}/chat/completions", f"Bearer {KEY}", "required")


def test_usage_summary():
    spec = importlib.util.spec_from_file_location("api_usage", config.REPO_ROOT / "chatbot_backend" / "scripts" / "api_usage.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    day = {"gio": "2026-12-28T20:00:00+07:00", "model": "m", "giay": 1.2}
    lines = [json.dumps({**day, "ket_qua": "ok", "token_vao": 1_000_000, "token_ra": 100_000}), json.dumps({**day, "ket_qua": "ApiQuota"})]
    assert script.summary(lines, 0.30, 2.50, 26000) == [
        "2026-12-28 m: 2 lần gọi, giữa 1.2s, token 1000000 vào / 100000 ra, khoảng 14,300đ, lỗi: {'ApiQuota': 1}"]
