"""API /assistant/chat với cách D: model (giả, theo kịch bản) gọi công cụ — các hành vi mới so với cách A."""

import uuid

import pytest
from fastapi.testclient import TestClient

from app import answers, tools, unclear
from app.history import MemoryHistory
from app.llm import Decision, decision_from
from app.main import Deps, create_app
from app.tools import parse_call

A = {"Authorization": "Bearer token-A"}


class ScriptedLLM:
    """Trả lần lượt các Decision cho sẵn (hoặc ném lỗi) — như model thật đã chọn công cụ."""

    def __init__(self, *steps, writes=None):
        self.steps, self.calls = list(steps), []
        self.writes, self.facts = writes, []  # writes=None → không có lần gọi 2 (dùng câu mẫu)

    def __getattr__(self, name):
        if name == "write" and self.writes is not None:
            return self._write
        raise AttributeError(name)

    def _write(self, message, facts):
        self.facts.append(facts)
        step = self.writes.pop(0)
        if isinstance(step, Exception):
            raise step
        return step

    def decide(self, history, message):
        self.calls.append((history, message))
        step = self.steps.pop(0)
        if isinstance(step, Exception):
            raise step
        return step


def call(name, **args):
    return Decision(calls=(parse_call(name, args),))


@pytest.fixture
def make(menu):
    def _make(*steps, writes=None, **kw):
        llm = ScriptedLLM(*steps, writes=writes)
        deps = Deps(menu=menu, llm=llm, verify_uid=lambda t: "uid-A", history=MemoryHistory(), **kw)
        return TestClient(create_app(deps)), llm
    return _make


def send(client, message="câu hỏi", **extra):
    body = {"message": message, "request_id": uuid.uuid4().hex, **extra}
    r = client.post("/assistant/chat", json=body, headers=A)
    assert r.status_code == 200, r.text
    return r.json()


def test_bad_tool_call_asks_again_not_ai_down(make):
    client, _ = make(tools.BadCall("goi_y: budget_op literal_error"))
    with client:
        r = send(client, "món trên 30k")
        assert r["status"] == "clarify" and r["text"] == unclear.NEED
        assert r["text"] != answers.AI_DOWN and r["id"]  # lưu lịch sử như một lượt hỏi lại


def test_network_error_is_ai_down_and_not_saved(make):
    client, _ = make(TimeoutError())
    with client:
        r = send(client)
        assert r["status"] == "handoff" and r["text"] == answers.AI_DOWN and r["id"] is None


def test_above_budget_end_to_end(make):
    client, _ = make(call("goi_y", gia="trên 25k"))
    with client:
        r = send(client, "các món trên 25k", location_skipped=True)
        assert r["status"] == "recommend" and r["text"] == "Dạ, món trên 25.000đ cho bạn:"
        assert all(i["price"] > 25000 for i in r["tabs"]["personal"])


def test_pricier_follow_up_end_to_end(make):
    client, _ = make(call("goi_y", gia="tối đa 22k", nong_da="da"), call("goi_y", so_voi_truoc="dat_hon"))
    with client:
        first = send(client, "món đá tầm 22k", location_skipped=True)
        top = max(i["price"] for i in first["tabs"]["personal"])
        again = send(client, "đắt hơn xíu", location_skipped=True)
        cards = again["tabs"]["personal"]
        assert again["status"] == "recommend" and cards and all(i["price"] > top for i in cards)
        assert again["text"] == f"Dạ, món đá trên {answers.money(top)} cho bạn:"


def test_two_dishes_in_one_question(make):
    both = Decision(calls=(parse_call("tra_mon", {"ten": "cà phê đen", "hoi": "gia"}),
                           parse_call("tra_mon", {"ten": "trà gừng", "hoi": "nong_da"})))
    client, _ = make(both)
    with client:
        r = send(client, "giá cà phê đen, trà gừng có nóng không")
        assert r["status"] == "reply" and r["text"].count("Dạ, ") == 1
        assert "Cà phê đen" in r["text"] and "Trà gừng mật ong chỉ có nóng" in r["text"]


def test_handoff_wins_over_other_tools(make):
    mixed = Decision(calls=(parse_call("tra_mon", {"ten": "bạc xỉu", "hoi": "gia"}),
                            parse_call("chuyen_nhan_vien", {"ly_do": "caffeine"})))
    client, _ = make(mixed)
    with client:
        assert send(client, "bạc xỉu giá bao nhiêu, có nhiều caffeine không")["status"] == "handoff"


def test_model_reply_without_tool(make):
    client, _ = make(Decision(reply="Dạ, chào bạn! Bạn muốn hỏi món nào ạ?"),
                     Decision(reply="Dạ, Bạc Xỉu giá 25.000đ ạ."))
    with client:
        r = send(client, "chào shop")
        assert r["status"] == "reply" and r["text"] == "Dạ, chào bạn! Bạn muốn hỏi món nào ạ?"
        hi =client.get("/assistant/history", headers=A).json()["items"][0]
        assert hi["assistant"] == "Dạ, chào bạn! Bạn muốn hỏi món nào ạ?" and hi["status"] == "reply"
        guess = send(client, "bạc xỉu bao nhiêu")  # model tự nêu giá khi chưa tra → code tự tra
        assert guess["status"] == "reply" and "Bạc Xỉu có giá: S 25.000đ" in guess["text"]


def test_history_goes_to_model_as_turns(make):
    client, llm = make(Decision(reply="Dạ, chào bạn ạ!"), call("tra_mon", ten="nó", hoi="gia"))
    with client:
        send(client, "chào")
        send(client, "giá nó sao")
        history, message = llm.calls[1]
        assert history == [{"user": "chào", "assistant": "Dạ, chào bạn ạ!"}] and message == "giá nó sao"


@pytest.mark.parametrize("message, expected", [
    ({"content": "", "tool_calls": [{"function": {"name": "tra_mon",
                                                  "arguments": {"ten": "bạc xỉu", "hoi": "gia"}}}]},
     Decision(calls=(parse_call("tra_mon", {"ten": "bạc xỉu", "hoi": "gia"}),))),
    ({"content": '<tool_call>\n{"name": "goi_y", "arguments": {"gia": "trên 30k"}}\n</tool_call>'},
     Decision(calls=(parse_call("goi_y", {"gia": "trên 30k"}),))),
    ({"content": " Dạ, chào bạn! "}, Decision(reply="Dạ, chào bạn!")),
])
def test_decision_from_ollama_message(message, expected):
    assert decision_from(message) == expected


@pytest.mark.parametrize("message", [
    {"tool_calls": [{"function": {"name": "dat_hang", "arguments": {}}}]},
    {"tool_calls": [{"function": {"name": "goi_y", "arguments": {"nong_da": "am"}}}]},
    {"tool_calls": ["hỏng"]},
    {"content": "<tool_call>{không phải json}</tool_call>"},
])
def test_decision_from_bad_message(message):
    with pytest.raises(tools.BadCall):
        decision_from(message)


# ---- lần gọi 2: model viết câu từ dữ kiện ---------------------------------------------------

def test_recommend_uses_written_reply_when_it_checks_out(make):
    client, llm = make(call("goi_y", gia="dưới 18k"), writes=["Dạ, món dưới 18.000đ đây ạ, bạn xem nhé."])
    with client:
        r = send(client, "món nào dưới 18k", location_skipped=True)
        assert r["status"] == "recommend" and r["text"] == "Dạ, món dưới 18.000đ đây ạ, bạn xem nhé."
        facts = llm.facts[0]
        assert facts["dieu_kien"] == "món dưới 18.000đ"
        assert [m["ten"] for m in facts["mon"]] == [i["name"] for i in r["tabs"]["personal"]]


def test_unknown_kind_keeps_template_and_is_not_remembered(make):
    """"món ngọt" mà menu không lưu vị: không cho model viết ("món ngọt thì…"), không lưu "ngọt" vào điều kiện."""
    client, llm = make(call("goi_y", loai="ngọt"), call("goi_y", so_voi_truoc="dat_hon"),
                       writes=["Dạ, món này đắt hơn một chút ạ."])
    with client:
        r = send(client, "có món nào ngọt không", location_skipped=False)  # loại lạ bị bỏ → gợi ý chung, không hỏi vị trí
        assert r["status"] == "recommend" and r["text"].startswith("Dạ, mình chưa tìm được món đúng ý bạn.")
        assert llm.facts == [] and r["tabs"]["popular"]
        send(client, "đắt hơn", location_skipped=True)
        assert "ngọt" not in llm.calls[1][0][0]["tool_result"]
        assert "ngọt" not in llm.facts[0]["dieu_kien"]


def test_written_reply_with_wrong_price_falls_back_to_template(make):
    client, _ = make(call("goi_y", gia="dưới 18k"), writes=["Dạ, Cà phê đen chỉ 9.000đ thôi ạ."])
    with client:
        r = send(client, "món nào dưới 18k", location_skipped=True)
        assert r["text"] == "Dạ, món dưới 18.000đ cho bạn:"


def test_write_error_falls_back_not_ai_down(make):
    client, _ = make(call("goi_y", gia="dưới 18k"), writes=[TimeoutError()])
    with client:
        r = send(client, "món nào dưới 18k", location_skipped=True)
        assert r["status"] == "recommend" and r["text"] == "Dạ, món dưới 18.000đ cho bạn:"


class FakePopular:
    def __init__(self, counts):
        self._counts = counts

    def counts(self):
        return dict(self._counts)


def test_popular_tab_condition_for_writer_with_sales(make, menu):
    ids = {p["name"]: p["id"] for p in menu.products()}
    client, llm = make(call("goi_y", ban_chay=True), writes=["Dạ, mấy món này đây ạ."],
                       popular=FakePopular({ids["Bạc Xỉu"]: 50}))
    with client:
        r = send(client, "món bán chạy")
        assert r["default_tab"] == "popular" and llm.facts[0]["dieu_kien"] == "món bán chạy"


@pytest.mark.parametrize("popular", [None, FakePopular({})])  # không có nguồn / quán chưa bán ly nào
def test_popular_tab_without_sales_never_says_best_seller(make, popular):
    client, llm = make(call("goi_y", ban_chay=True), writes=["Dạ, mấy món này bán chạy lắm ạ."],
                       popular=popular)
    with client:
        r = send(client, "món bán chạy")
        facts = llm.facts[0]
        assert r["default_tab"] == "popular" and facts["dieu_kien"] == "món"
        assert "bán chạy" not in str(facts)
        assert r["text"] == "Dạ, mình gợi ý cho bạn nhé:"  # câu model nói "bán chạy" bị loại → câu mẫu


def test_single_fact_stays_template_no_second_call(make):
    client, llm = make(call("tra_mon", ten="cà phê đen", hoi="gia"), writes=[])
    with client:
        r = send(client, "cà phê đen giá sao")
        assert r["text"].startswith("Dạ, Cà phê đen có giá") and llm.facts == []


def test_not_found_says_so_and_shows_dishes(make):
    """Không có món khách gọi: có món tên gần giống → nêu tên + giá thật; không có → thẻ món, không hỏi vị trí. Không nhờ model viết."""
    client, llm = make(call("tra_mon", ten="sinh tố bơ", hoi="gia"), call("tra_mon", ten="trà sữa khoai môn", hoi="gia"),
                       Decision(calls=(parse_call("tra_mon", {"ten": "matcha dâu"}), parse_call("tra_mon", {"ten": "matcha dâu", "hoi": "gia"}))), writes=[])
    with client:
        r = send(client, "sinh tố bơ bao nhiêu")
        assert r["status"] == "recommend" and r["tabs"] and r["text"].startswith("Dạ, quán không có món \"sinh tố bơ\". Bạn xem thử")
        r = send(client, "trà sữa khoai môn giá sao")
        assert r["status"] == "reply" and r["text"].startswith("Dạ, quán không có đúng món \"trà sữa khoai môn\". Gần nhất trong menu có Trà sữa")
        r = send(client, "có matcha dâu hông, nhiêu tiền")
        assert r["text"].count("matcha dâu") == 1 and "Matcha Latte" in r["text"] and llm.facts == []


def test_all_facts_go_to_writer(make):
    client, llm = make(call("tra_mon", ten="cacao dầm flan", hoi="tat_ca"), writes=["Dạ, Cacao dầm flan có giá 99.000đ ạ."])
    with client:
        r = send(client, "cacao dầm flan thế nào")  # model viết sai giá → câu mẫu
        assert llm.facts[0]["ten"] == "Cacao dầm flan" and r["text"].startswith("Dạ, Cacao dầm flan có giá")
        assert "99.000" not in r["text"]


def test_two_dishes_one_fact_each_stay_template(make):
    client, llm = make(Decision(calls=(parse_call("tra_mon", {"ten": "cà phê đen", "hoi": "gia"}),
                                       parse_call("tra_mon", {"ten": "trà gừng", "hoi": "gia"}))), writes=[])
    with client:
        r = send(client, "giá cà phê đen với trà gừng")
        assert "Cà phê đen có giá" in r["text"] and "Trà gừng mật ong có giá" in r["text"] and llm.facts == []


def test_history_keeps_tool_calls_and_results(make):
    client, llm = make(call("goi_y", gia="dưới 18k"), Decision(reply="Dạ, bạn chọn món nào ạ?"))
    with client:
        first = send(client, "món dưới 18k", location_skipped=True)
        send(client, "món thứ hai còn bán không")
        history, _ = llm.calls[1]
        dishes = "; ".join(f"{i['name']} {i['size']} {answers.money(i['price'])}"
                           for i in first["tabs"]["personal"])
        assert history == [{"user": "món dưới 18k", "assistant": first["text"],
                            "tools": [{"name": "goi_y", "args": {"gia": "dưới 18k"}}],
                            "tool_result": f"Điều kiện: món dưới 18.000đ. Thẻ món: {dishes}."}]
        assert "tools" not in send(client, "món thứ hai còn bán không")  # API không lộ trường nội bộ


def test_tool_history_becomes_qwen_tool_messages():
    from app.llm import ToolLLM
    msgs = ToolLLM(endpoints=None).messages(
        [{"user": "bạc xỉu giá sao", "assistant": "Dạ, Bạc Xỉu 25.000đ ạ.",
          "tools": [{"name": "tra_mon", "args": {"ten": "bạc xỉu", "hoi": "gia"}}],
          "tool_result": "Dạ, Bạc Xỉu 25.000đ ạ."},
         {"user": "chào", "assistant": "Chào bạn!"}], "size L thì sao")
    assert [m["role"] for m in msgs] == ["system", "user", "assistant", "tool", "assistant",
                                          "user", "assistant", "user"]
    assert msgs[2]["tool_calls"] == [{"function": {"name": "tra_mon",
                                                   "arguments": {"ten": "bạc xỉu", "hoi": "gia"}}}]


# ---- ToolLLM gọi Ollama thật sự (httpx giả) ----------------------------------------------------

class _Ep:
    url, model = "http://ollama", "m"

    def headers(self):
        return {}


class _Endpoints:
    def get(self):
        return _Ep()


def _tool_llm(reply: dict):
    import httpx
    from app.llm import ToolLLM
    sent = []

    def handle(request):
        sent.append(__import__("json").loads(request.content))
        return httpx.Response(200, json=reply)
    return ToolLLM(_Endpoints(), client=httpx.Client(transport=httpx.MockTransport(handle))), sent


def test_tool_llm_write_posts_facts_and_returns_text():
    from app import writer
    llm, sent = _tool_llm({"message": {"content": " Dạ, có Trà ổi hồng ạ. "}, "done_reason": "stop"})
    facts = {"dieu_kien": "món đá"}
    assert llm.write("món đá", facts) == "Dạ, có Trà ổi hồng ạ."
    body = sent[0]
    assert "tools" not in body and body["options"]["num_predict"] == writer.NUM_PREDICT
    assert body["messages"][1]["content"] == writer.user_message("món đá", facts)


def test_tool_llm_write_cut_off_returns_empty():
    llm, _ = _tool_llm({"message": {"content": "Dạ, có Trà ổi"}, "done_reason": "length"})
    assert llm.write("x", {}) == ""


def test_tool_llm_decide_sends_tools():
    llm, sent = _tool_llm({"message": {"content": "", "tool_calls": [
        {"function": {"name": "thong_tin_quan", "arguments": {"chu_de": "dia_chi"}}}]}})
    d = llm.decide([], "quán ở đâu")
    assert d.calls[0].name == "thong_tin_quan" and sent[0]["tools"] == tools.TOOLS


def test_backend_owns_every_price(make):
    """model_writes=False (app chạy thật): không gọi model viết câu, giá chỉ nằm trên thẻ món và trong câu mẫu."""
    client, llm = make(call("goi_y", nong_da="da"), writes=["Dạ, Bạc Xỉu size S có giá ba mươi nghìn đồng ạ."], model_writes=False)
    with client:
        r = send(client, "gợi ý món đá", location_skipped=True)
    assert r["status"] == "recommend" and r["text"] == "Dạ, món đá cho bạn:" and llm.facts == []
