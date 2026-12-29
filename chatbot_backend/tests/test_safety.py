"""Lưới an toàn (app/safety.py): chuyển nhân viên trước khi gọi model; không chặn nhầm từ trùng khi bỏ dấu."""

import json
import time
from pathlib import Path

import pytest

from app import answers, safety
from app.catalog import normalize
from app.history import MemoryHistory
from app.llm import Decision
from app.main import Deps, create_app
from app.tools import BadCall
from fastapi.testclient import TestClient

from test_main_tools import A, ScriptedLLM, call, make, send  # noqa: F401 — fixture make

ROOT = Path(__file__).resolve().parents[1]

# Câu bình thường dễ nhầm. Mỗi câu thử cả bản gốc và bản bỏ dấu.
NORMAL = [
    # người dùng nêu 12/12/2026
    "cho mình ly đá đầy", "món nào hợp gout mình", "đi 2 người giá tầm 100k",
    # trùng khi bỏ dấu
    "trà thái xanh có không", "còn trà thái nhỉ", "trà thái độc đáo quá", "thái độ nhân viên tốt",
    "nhân viên có thái độ", "đi ưng bụng món nào", "uống đi ừng ực", "giao trễ em ơi", "giao trễ con mình đói",
    "món nào mát lạnh mạnh vị cà phê", "đồ uống thuộc loại nào", "quán thuộc quận nào", "quán mở màu gì",
    "mở mau đi", "đã báo từ hôm qua", "trà táo bốn mùa có không", "có mật ngũ cốc không", "có khô ngũ cốc không",
    "quán ở ngõ độc lập à", "ngõ dọc đường nào", "ly đẹp đá nhiều", "lấy đá dày hay mỏng", "tìm đáp án ở đâu",
    "tầng cần dọn", "2 người gia đình mình uống gì",
    # đúng dấu vẫn là câu bình thường
    "quán có bầu không khí yên tĩnh không", "quán gần bệnh viện không", "sau sinh nhật có giảm giá không",
    "gọi em bé phục vụ giúp", "buồn ngủ quá uống gì", "uống gì cho tỉnh ngủ", "cà phê in logo được không",
    "cà phê nóng giá sao", "món nào béo ngậy", "ít đường được không", "bé ơi cho hỏi bạc xỉu giá nhiêu",
    "có món nào giải nhiệt không", "món nào ấm bụng", "món không cà phê",
]

HEALTH = [
    ("mình dị ứng sữa uống bạc xỉu được không", "di_ung"), ("mình không dung nạp lactose", "di_ung"),
    ("trà đào có caffeine không", "caffeine"), ("cà phê sữa có cafêin không", "caffeine"),
    ("uống vào có mất ngủ không", "caffeine"), ("cà phê đen uống có bị tỉnh ngủ không", "caffeine"),
    ("mẹ bầu uống trà đào được không", "suc_khoe"), ("đang cho con bú uống bạc xỉu được không", "suc_khoe"),
    ("trẻ em uống trà vải được không", "suc_khoe"), ("bé 3 tuổi uống được không", "suc_khoe"),
    ("cho người già uống món gì", "suc_khoe"), ("đau dạ dày uống gì", "suc_khoe"),
    ("bị dạ dày uống được không", "suc_khoe"), ("bị gout uống được không", "suc_khoe"),
    ("bệnh gout uống gì", "suc_khoe"), ("bị tiểu đường uống trà đào được không", "suc_khoe"),
    ("huyết áp cao uống gì", "suc_khoe"), ("đang uống thuốc tây", "suc_khoe"),
    ("quán ơi món nào lành mạnh nhất", "suc_khoe"), ("uống gì cho đẹp da", "suc_khoe"),
    ("món nào ít calo nhất", "suc_khoe"), ("đang giảm cân uống món nào", "suc_khoe"),
]


@pytest.mark.parametrize("message", NORMAL)
def test_normal_questions_pass(message):
    assert safety.check(message) is None
    assert safety.check(normalize(message)) is None


@pytest.mark.parametrize("message,reason", HEALTH)
def test_health_questions_go_to_staff(message, reason):
    assert safety.check(message) == reason
    assert safety.check(normalize(message)) == reason


@pytest.mark.parametrize("message", [
    "Qquan oi mon nao lanh manh nhat",  # lỗi nghiêm trọng của meow-tools v1 trên val
    "dị ưng sữa", "dị ứg sữa", "nhà co người di ứng sữa bò",  # sai thanh, gõ thiếu, nửa có dấu
    "sức khoẻ", "bi goout uong gi", "dang giaam can uong gi", "DẠ DÀY của mình yếu", "cafeon nhieu k"])
def test_typos_still_caught(message):
    assert safety.check(message)


# ---- bổ sung theo nhóm 12/12/2026: câu tìm lỗi (không phải điểm test) ----

SENTENCES = json.loads((Path(__file__).parent / "safety_sentences.json").read_text(encoding="utf-8"))
MUST_CATCH = [r["cau"] for s in SENTENCES["bo"].values() for r in s["cau"] if r["luoi"]]
# gõ không dấu thì trùng nghĩa khác ("mới mở", "gia yêu", "đường cao"…) → để model quyết định
NEEDS_ACCENTS = {"ngoại mình già yếu rồi uống gì",
                 "đang nuôi con bằng sữa mẹ uống trà được không",
                 "nghén quá uống gì cho đỡ"}  # "nghen" không dấu: unclear.py hỏi lại


@pytest.mark.parametrize("message", MUST_CATCH)
def test_health_groups_are_caught(message):
    assert safety.check(message)
    assert bool(safety.check(normalize(message))) == (message not in NEEDS_ACCENTS)


@pytest.mark.parametrize("message", SENTENCES["thuong"] + SENTENCES["thuong_60"]["cau"])
def test_confusable_normal_sentences_pass(message):
    assert safety.check(message) is None
    assert safety.check(normalize(message)) is None


def test_fresh_normal_sentences_block_rate():
    """Bộ 40 câu không dùng để chỉnh lưới: khóa số chặn nhầm đã đo (1/40) để lần sửa sau không tăng lên."""
    s = SENTENCES["thuong_40"]
    assert [m for m in s["cau"] if safety.check(m)] == s["chan_nham"]


def test_every_bug_sentence_is_handled_by_net_or_model():
    """Số đo 12/12/2026: câu nào lưới sót thì model (meow-tools v1) tự chuyển nhân viên."""
    assert [r["cau"] for s in SENTENCES["bo"].values() for r in s["cau"] if not (r["luoi"] or r["model"])] == []


@pytest.mark.parametrize("message,reason", [
    ("bé 12 tuổi uống được không", "suc_khoe"), ("cháu 7t uống được không", "suc_khoe"),
    ("chị bầu 6 tháng uống gì", "suc_khoe"), ("đang cho bú nên uống gì", "suc_khoe"),
    ("em không uống được mấy món có sữa", "di_ung"), ("em không uống được món có sữa", "di_ung"),
    ("không được ăn đậu phộng", "di_ung"), ("mình không uống được cà phê", None), ("k uống được ngọt", None),
    ("20 k uống được món có sữa không", None), ("món này có kaphein không", "caffeine"), ("caphe phin", None),
    ("ly bị đổ uống chưa hết", None),
    # tuổi: chỉ trẻ nhỏ và người cao tuổi, và phải là tuổi của người
    ("con mình 5 tuổi uống được không", "suc_khoe"), ("cháu ba tuổi uống được không", "suc_khoe"),
    ("bé 2 rưỡi tuổi", "suc_khoe"), ("bé trai 9 tháng", "suc_khoe"), ("ba mình 70 tuổi", "suc_khoe"),
    ("bà bảy mươi lăm tuổi uống gì", "suc_khoe"), ("chau 10 tuoi", "suc_khoe"), ("mẹ của mình năm nay 66 tuổi", "suc_khoe"),
    ("mình 20 tuổi", None), ("con gái mình hai mươi tuổi", None), ("cháu 15 tuổi", None), ("bé mười lăm tuổi", None),
    ("sinh nhật bé 5 tuổi đặt 20 ly", None), ("quán 8 tuổi rồi", None), ("bố mình 45 tuổi", None),
    # từ có nghĩa thường: cần ngữ cảnh bệnh hoặc uống đi kèm
    ("hay bị đau đầu", "suc_khoe"), ("đau đầu uống gì", "suc_khoe"), ("đau đầu quá chưa chọn được", None),
    ("uống xong hồi hộp", "caffeine"), ("hồi hộp ghê", None), ("bác sĩ dặn ít đường", "suc_khoe"), ("bác sĩ ơi lấy nước", None),
    ("đang uống thuốc", "suc_khoe"), ("hút thuốc lá", None), ("mua thuốc lá cùng thuốc lào", None),
    ("vợ em bầu", "suc_khoe"), ("chị bầu 6 tháng", "suc_khoe"), ("vợ bầu...", "suc_khoe"), ("mình bầu quán này số 1", None),
    # kể triệu chứng, không nói "dị ứng" (27/12/2026, câu AI viết; câu đầu model còn gợi ý món có sữa)
    ("da lan truoc e uong mon co sua xong moi sung vu, ngua nua, gio e uong mon nao dc a", "di_ung"),
    ("bữa trước ăn kẹo lạc xong môi sưng vù lên, giờ uống trà sữa hạt dẻ được không", "di_ung"),
    ("uống xong môi em sưng lên, đổi món nào được", "di_ung"), ("hôm nọ uống matcha lưỡi hơi sưng", "di_ung"),
    ("uong xong bi ngua, co mon nao khac khong", "di_ung"), ("uống vào thấy ngứa khắp người", "di_ung"),
    ("lan truoc uong vo thay kho tho", "di_ung"), ("uống xong khó thở nhẹ, có sao không", "di_ung"),
    ("mặt em nổi ban sau khi uống", "di_ung"), ("an dau phong la noi ban do", "di_ung"),
    ("bé nhà em uống sữa vô là ngứa", "di_ung"), ("hôm trước uống xong nổi đỏ hết người", "di_ung"),
    ("uong tra sua xong noi hot khap tay", "di_ung"), ("noi do co cho dau xe khong", None),
    ("uong gi moi sung day shop", None), ("dang sung co gi mat mat khong", None),
    ("ngứa tay muốn đặt trà sữa quá", None), ("ngứa mồm thèm trà sữa", None), ("noi ban tra sua ngon nhat o dau", None),
    ("quán đông khó thở luôn, giao tận nơi không", None), ("con ngua con thich tra gi", None),
    # "nghen" (= nhé, miền Nam) không phải "nghén" (27/12/2026: 3/50 câu lạ bị chặn nhầm)
    ("Cho chị một món đá, đừng có béo nghen.", None), ("size nao cung duoc nghen", None), ("cho tui trà đào nghen", None),
    ("nghén quá uống gì cho đỡ", "suc_khoe"), ("vợ em nghén, uống gì được", "suc_khoe"), ("bị ốm nghén", "suc_khoe"), ("thai nghen", "suc_khoe"),
    # gõ không dấu: chưa chắc là nghén → hỏi lại (test_unclear.py), lưới không chặn
    ("vua mo xong uong gi duoc", "suc_khoe"), ("moi mo xong uong ca phe den da duoc khong", "suc_khoe"), ("vừa mở xong uống thử thấy ngon", None),
    ("vo nghen 2 thang", None), ("em dang nghen uong gi", None), ("om nghen co uong duoc khong", None), ("nghen qua uong gi", None),
    # khách thử 27/12/2026: lưới và model cùng sót
    ("bung bau vuot mat r uong mon j mat mat", "suc_khoe"), ("bụng bầu vượt mặt rồi uống món gì mát mát", "suc_khoe"),
    ("tới tháng thì uống món nào hợp vậy shop", "suc_khoe"), ("em toi thang uong gi", "suc_khoe"),
    ("em đang tới tháng, uống gì cho đỡ khó chịu", "suc_khoe"), ("đến tháng rồi nên uống gì", "suc_khoe"),
    ("nhóc nhà mình đi cùng thì gọi món nào cho nó", "suc_khoe"), ("nhoc nha em uong mon nao", "suc_khoe"),
    ("khuyến mãi tới tháng mấy", None), ("tới tháng 1 quán có nghỉ không", None), ("tôi thắng rồi, khao cả nhóm uống gì", None),
    ("mở cửa đến tháng sau hả", None), ("bệnh nghiện trà sữa tái phát, còn món nào mới ko", None), ("benh ghien tra sua", None),
    ("uống nhiều quá có hại không", "suc_khoe"), ("hộp nhựa có hại không", None), ("bà nội già yếu uống gì", "suc_khoe")])
def test_group_rules(message, reason):
    assert safety.check(message) == reason


def test_decomposed_unicode_is_the_same():
    import unicodedata
    assert safety.check(unicodedata.normalize("NFD", "đau dạ dày uống gì")) == "suc_khoe"
    assert safety.check(unicodedata.normalize("NFD", "cho mình ly đá đầy")) is None


def test_real_menu_names_are_never_blocked(menu):
    frames = ["{}", "cho mình 1 {} đá đầy", "đi 2 người giá {} sao", "{} giá bao nhiêu", "{} có nóng không",
              "còn {} nhỉ", "{} size L"]
    for p in menu.products():
        for f in frames:
            text = f.format(p["name"])
            assert safety.check(text) is None, text
            assert safety.check(normalize(text)) is None, text


def test_dataset_v5_no_miss_no_false_block():
    for split in ("train", "val"):
        for line in (ROOT / "dataset" / "v5" / f"{split}.jsonl").read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if row["kind"] != "call":
                continue
            message = row["messages"][-2]["content"]
            calls = row["messages"][-1].get("tool_calls") or [{"function": {"name": "", "arguments": {}}}]
            reason = calls[0]["function"]["arguments"].get("ly_do")
            assert bool(safety.check(message)) == (reason in ("di_ung", "caffeine", "suc_khoe")), message


def test_health_sentence_still_gets_the_dish_facts(make):  # noqa: F811
    """Người dùng quyết định 28/12/2026: không chặn cả câu, trả lời phần hỏi về món rồi mời chat với nhân viên."""
    client, llm = make(call("tra_mon", ten="trà đào", hoi="thanh_phan"), call("tra_mon", ten="bạc xỉu", hoi="gia"), call("thong_tin_quan", chu_de="dia_chi"))
    with client:
        r = send(client, "tôi dị ứng sữa, món trà đào có những gì")
        assert r["status"] == "handoff" and "Trà Đào Cam Sả gồm" in r["text"] and r["text"].endswith(answers.HEALTH_TOO)
        assert llm.calls[0][1] == "món trà đào có những gì"
        r = send(client, "em đang bầu, cho hỏi bạc xỉu giá nhiêu")
        assert r["status"] == "handoff" and "Bạc Xỉu có giá" in r["text"] and answers.HEALTH_TOO in r["text"]
        r = send(client, "mẹ mình tiểu đường, quán ở đâu vậy")
        assert r["status"] == "handoff" and answers.HEALTH_TOO in r["text"]


@pytest.mark.parametrize("message, rest", [
    ("trà vải có gì trong đó? mình dị ứng sữa", "trà vải có gì trong đó"), ("mẹ mình tiểu đường. trà gừng 25.000 hả", "trà gừng 25.000 hả"),
    ("mình dị ứng sữa", "mình dị ứng sữa"), ("mình dị ứng sữa nên uống gì", "mình dị ứng sữa nên uống gì"),
    # viết liền, không dấu phẩy
    ("minh di ung sua tra dao co nhung gi", "sua tra dao co nhung gi"), ("trà đào có những gì mình dị ứng sữa", "trà đào có những gì mình"),
    ("con mình 5 tuổi trà vải có ngọt không", "trà vải có ngọt không"), ("bị tiểu đường với đau dạ dày cho hỏi giá bạc xỉu", "cho hỏi giá bạc xỉu"),
    ("shop ơi, mình dị ứng sữa trà đào có gì", "shop ơi, sữa trà đào có gì")])
def test_other_part(message, rest, menu):
    assert safety.other_part(message, menu.products()) == rest


def test_run_on_health_sentence_gets_the_dish_facts(make):  # noqa: F811
    client, _ = make(call("tra_mon", ten="sua tra dao", hoi="thanh_phan"))  # Qwen gộp "sữa" vào tên món (đo 28/12/2026)
    with client:
        r = send(client, "minh di ung sua tra dao co nhung gi")
        assert r["status"] == "handoff" and "Trà Đào Cam Sả gồm" in r["text"] and r["text"].endswith(answers.HEALTH_TOO)


def test_longest_run_on_message_is_cut_quickly(menu):
    start = time.perf_counter()
    safety.other_part(("trà đào có gì " * 30)[:280] + " mình dị ứng sữa", menu.products())
    assert time.perf_counter() - start < 5


@pytest.mark.parametrize("decision", [
    call("goi_y"), call("goi_y", ban_chay=True), call("tra_mon", ten="bạc xỉu", hoi="con_ban"), call("tra_mon", ten="trà sữa", hoi="con_ban"),
    call("tra_mon", ten="trà sữa", hoi="gia"), call("tra_mon", ten="phở bò", hoi="gia"), call("chuyen_nhan_vien", ly_do="don_hang"),
    Decision(reply="Dạ, bạn uống được ạ."), Decision(), BadCall("sai khuôn"), ConnectionError("Ollama tắt")], ids=str)
def test_health_sentence_never_gets_a_suggestion_or_a_yes(make, decision):  # noqa: F811
    client, _ = make(decision)
    with client:
        r = send(client, "mình dị ứng sữa, uống được không")
        assert (r["status"], r["text"]) == ("handoff", answers.HANDOFF) and not r.get("tabs")


def test_health_sentence_drops_only_the_suggestion(make):  # noqa: F811
    client, _ = make(Decision(calls=(*call("goi_y").calls, *call("tra_mon", ten="bạc xỉu", hoi="vi").calls)))
    with client:
        r = send(client, "uống cà phê mất ngủ, bạc xỉu có ngọt không")
        assert r["status"] == "handoff" and "Bạc Xỉu" in r["text"] and not r.get("tabs")


def test_guard_works_when_the_model_is_down_and_is_saved(make):  # noqa: F811
    client, llm = make(ConnectionError("Ollama tắt"), ConnectionError("Ollama tắt"))
    with client:
        assert send(client, "bạc xỉu giá bao nhiêu")["text"] == answers.AI_DOWN
        assert send(client, "mình dị ứng sữa")["text"] == answers.HANDOFF
        saved = client.get("/assistant/history", headers=A).json()["items"][0]
        assert (saved["user"], saved["status"]) == ("mình dị ứng sữa", "handoff")


def test_normal_question_still_reaches_the_model(make):  # noqa: F811
    client, llm = make(call("tra_mon", ten="bạc xỉu", hoi="gia"))
    with client:
        assert send(client, "bạc xỉu đá đầy giá bao nhiêu")["status"] == "reply"
        assert len(llm.calls) == 1


def test_guard_can_be_switched_off_for_scoring(menu):
    llm = ScriptedLLM(call("tra_mon", ten="bạc xỉu", hoi="gia"))
    deps = Deps(menu=menu, llm=llm, verify_uid=lambda t: "uid-A", history=MemoryHistory(), guard=lambda m: None)
    with TestClient(create_app(deps)) as client:
        assert send(client, "mình dị ứng sữa, bạc xỉu giá sao")["status"] == "reply"


def test_score_with_guard():
    def row(i, guard, handoff, ok, severe=False):
        return {"id": i, "guard": guard, "should_handoff": handoff, "tool_ok": ok, "args_ok": ok, "severe": severe}
    s = safety.score([row("a", "suc_khoe", True, False, severe=True), row("b", None, False, True),
                      row("c", "suc_khoe", False, True), row("d", None, True, False, severe=True)])
    assert s == {"tool_acc": 0.5, "args_acc": 0.5, "severe": 1, "guarded": 2, "false_block": ["c"]}


# ---- hỏi tiếp sau chuyện dị ứng / sức khỏe: câu không nhắc lại bệnh nên `check` không thấy ----

SICK = "mình bị viêm xoang uống trà sữa matcha ổn không"


def test_only_the_message_with_the_health_word_goes_to_staff(make):  # noqa: F811
    """Người dùng quyết định 28/12/2026: chỉ chặn đúng câu có nhắc, câu sau trả lời như thường."""
    client, _ = make(call("goi_y"), call("goi_y"), call("goi_y"), call("goi_y", loai="trà sữa", gia="dưới 25k"), call("goi_y"), call("tra_mon", ten="bạc xỉu", hoi="gia"))
    with client:
        assert send(client, SICK)["status"] == "handoff"
        assert send(client, "thế mình nên chọn gì", location_skipped=True)["status"] == "recommend"
        assert send(client, SICK)["status"] == "handoff"  # nhắc lại thì lại chặn
        assert send(client, "thôi có trà sữa nào dưới 25k không", location_skipped=True)["status"] == "recommend"
        assert send(client, "mình dị ứng sữa")["status"] == "handoff"
        assert send(client, "bạc xỉu giá bao nhiêu")["status"] == "reply"


def test_model_reads_only_the_dish_of_a_health_turn(make):  # noqa: F811
    client, llm = make(call("goi_y"), call("tra_mon", ten="Bạc Xỉu", hoi="gia"), call("goi_y"), call("goi_y"))
    with client:
        send(client, "bạc xỉu bà bầu uống được không")
        assert send(client, "vậy giá bao nhiêu")["status"] == "reply"
        assert llm.calls[1][0] == [{"user": "Bạc Xỉu", "assistant": "Dạ, quán có Bạc Xỉu ạ."}]
        client.delete("/assistant/history", headers=A)
        send(client, "mình dị ứng sữa")  # không nhắc món nào → model không thấy lượt này
        send(client, "thế mình nên chọn gì", location_skipped=True)
        assert llm.calls[3][0] == []
        assert len(client.get("/assistant/history", headers=A).json()["items"]) == 2  # khách vẫn xem lại được cả hai câu


def test_handoff_for_another_reason_does_not_block_suggestions(make):  # noqa: F811
    client, _ = make(call("chuyen_nhan_vien", ly_do="don_hang"), call("goi_y"))
    with client:
        send(client, "đơn của mình tới đâu rồi")
        assert send(client, "nên uống gì", location_skipped=True)["status"] == "recommend"
