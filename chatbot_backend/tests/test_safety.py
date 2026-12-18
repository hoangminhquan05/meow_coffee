"""Lưới an toàn (app/safety.py): chuyển nhân viên trước khi gọi model; không chặn nhầm từ trùng khi bỏ dấu."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app import answers, safety
from app.catalog import normalize
from app.history import MemoryHistory
from app.llm import Decision
from app.main import Deps, create_app
from fastapi.testclient import TestClient

from test_main_tools import ScriptedLLM, call, make, send  # noqa: F401 — fixture make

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
NEEDS_ACCENTS = {"mới mổ xong uống cà phê được chưa", "ngoại mình già yếu rồi uống gì",
                 "đang nuôi con bằng sữa mẹ uống trà được không"}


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


def test_guard_runs_before_the_model(make):  # noqa: F811
    client, llm = make()  # không có kịch bản nào: gọi model là lỗi ngay
    with client:
        r = send(client, "đau dạ dày uống bạc xỉu được không")
        assert (r["status"], r["text"]) == ("handoff", answers.HANDOFF)
        assert llm.calls == []


def test_guard_works_when_the_model_is_down_and_is_saved(make):  # noqa: F811
    client, llm = make(ConnectionError("Ollama tắt"), call("thong_tin_quan", chu_de="dia_chi"))
    with client:
        assert send(client, "bạc xỉu giá bao nhiêu")["text"] == answers.AI_DOWN
        assert send(client, "mình dị ứng sữa")["text"] == answers.HANDOFF
        send(client, "quán ở đâu")
        history, _message = llm.calls[-1]
        assert history[-1]["user"] == "mình dị ứng sữa"
        assert history[-1]["tools"] == [{"name": "chuyen_nhan_vien", "args": {"ly_do": "di_ung"}}]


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


def test_suggestion_right_after_a_health_question_goes_to_staff(make):  # noqa: F811
    client, llm = make(call("goi_y", nong_da="da"), call("goi_y"))
    with client:
        assert send(client, SICK)["status"] == "handoff"
        for q in ("mới đi làm về nè, thế mình nên chọn zì?", "vậy gợi ý món khác đi"):  # hỏi tiếp lần nữa vẫn chuyển
            r = send(client, q)  # không gửi vị trí: không được hỏi ask_location
            assert r["status"] == "handoff" and r["text"] == answers.HANDOFF and "tabs" not in r
        assert len(llm.calls) == 2


def test_small_talk_does_not_end_the_health_topic(make):  # noqa: F811
    client, _ = make(Decision(reply="Dạ, cảm ơn bạn ạ!"), call("goi_y"))
    with client:
        send(client, SICK)
        send(client, "ok")
        assert send(client, "thế nên uống gì", location_skipped=True)["status"] == "handoff"


def test_other_questions_after_a_health_question_are_answered(make):  # noqa: F811
    client, _ = make(call("thong_tin_quan", chu_de="dia_chi"), call("goi_y"))
    with client:
        send(client, SICK)
        assert send(client, "quán ở đâu")["status"] == "reply"
        assert send(client, "gợi ý món mát", location_skipped=True)["status"] == "recommend"  # đã sang chuyện khác


def test_handoff_for_another_reason_does_not_block_suggestions(make):  # noqa: F811
    client, _ = make(call("chuyen_nhan_vien", ly_do="don_hang"), call("goi_y"))
    with client:
        send(client, "đơn của mình tới đâu rồi")
        assert send(client, "nên uống gì", location_skipped=True)["status"] == "recommend"


def test_follow_up_expires():
    now = datetime(2026, 12, 14, 8, 0, tzinfo=timezone.utc)

    def turn(minutes):
        return [{"tools": [{"name": "chuyen_nhan_vien", "args": {"ly_do": "di_ung"}}],
                 "created_at": (now - timedelta(minutes=minutes)).isoformat(timespec="seconds")}]
    assert safety.follow_up(turn(5), call("goi_y").calls, now) == "di_ung"
    assert safety.follow_up(turn(60 * 24), call("goi_y").calls, now) is None
    assert safety.follow_up(turn(5), call("tra_mon", ten="bạc xỉu").calls, now) is None
    assert safety.follow_up([], call("goi_y").calls, now) is None


# ---- 18/12/2026: sau câu sức khỏe vẫn gợi ý khi khách nêu vị muốn / hỏi món bán chạy ----

@pytest.mark.parametrize("args", [
    {"loai": "ngọt"}, {"loai": "ngọt thanh mát"}, {"loai": "chua chua ngọt ngọt"}, {"ban_chay": True},
    {"loai": "chua", "ban_chay": True, "gia": "dưới 30k"}, {"ban_chay": True, "nong_da": "da", "size": "L"},
])
def test_own_wish(args):
    assert safety.own_wish(call("goi_y", **args).calls)


@pytest.mark.parametrize("args", [
    {}, {"nong_da": "da"}, {"gia": "dưới 30k"}, {"loai": "không sữa"}, {"loai": "ít ngọt"}, {"loai": "trà chua"},
    {"loai": "sữa chua"}, {"loai": "ngọt", "khong_ca_phe": True}, {"ban_chay": True, "khong_ca_phe": True},
    {"ban_chay": True, "loai": "không sữa"}, {"ban_chay": True, "loai": "trà"},
])
def test_not_own_wish(args):
    assert not safety.own_wish(call("goi_y", **args).calls)


def test_not_own_wish_for_other_tools():
    assert not safety.own_wish(call("tra_mon", ten="trà xoài", hoi="vi").calls)
    two = Decision(calls=call("goi_y", loai="ngọt").calls + call("tra_mon", ten="bạc xỉu").calls)
    assert not safety.own_wish(two.calls)


def test_taste_wish_and_best_sellers_right_after_a_health_question_get_suggestions(make):  # noqa: F811
    # đúng chuỗi trên iPhone 18/12/2026 (model gọi goi_y đúng nhưng trước đây bị chặn hết)
    client, llm = make(call("goi_y", loai="ngọt"), call("goi_y", ban_chay=True), call("goi_y"))
    with client:
        assert send(client, "người đang trong thai kỳ nên uống gì")["status"] == "handoff"
        assert send(client, "gợi ý món nào ngọt thanh mát cho tôi đi", location_skipped=True)["status"] == "recommend"
        assert send(client, "món nào bán chạy nhất vậy ?", location_skipped=True)["status"] == "recommend"
        assert send(client, "gợi ý món khác đi", location_skipped=True)["status"] == "recommend"  # đã sang chuyện khác
        assert len(llm.calls) == 3


def test_blocked_follow_ups_do_not_extend_the_30_minutes(menu):
    history = MemoryHistory()
    llm = ScriptedLLM(call("goi_y"), call("goi_y"), call("goi_y"))
    deps = Deps(menu=menu, llm=llm, verify_uid=lambda t: "uid-A", history=history)
    with TestClient(create_app(deps)) as client:
        assert send(client, SICK)["status"] == "handoff"
        assert send(client, "thế mình nên chọn gì")["status"] == "handoff"
        turns = sorted(history.msgs["uid-A"].values(), key=lambda d: d["created_at"])
        assert [bool(d.get(safety.FOLLOW_UP_MARK)) for d in history.msgs["uid-A"].values()].count(True) == 1
        first = next(d for d in turns if d["user"] == SICK)
        assert not first.get(safety.FOLLOW_UP_MARK)
        # câu sức khỏe đã 20 phút: vẫn là chuyện đó
        first["created_at"] = (datetime.now(timezone.utc) - timedelta(minutes=20)).isoformat(timespec="seconds")
        assert send(client, "vậy uống gì được")["status"] == "handoff"
        # 35 phút: hết, dù 2 lượt vừa bị chặn còn mới
        first["created_at"] = (datetime.now(timezone.utc) - timedelta(minutes=35)).isoformat(timespec="seconds")
        assert send(client, "thế nên uống gì", location_skipped=True)["status"] == "recommend"


def test_follow_up_skips_marked_turns():
    now = datetime(2026, 12, 18, 11, 0, tzinfo=timezone.utc)
    hand = [{"name": "chuyen_nhan_vien", "args": {"ly_do": "suc_khoe"}}]

    def at(minutes, **extra):
        return {"tools": hand, "created_at": (now - timedelta(minutes=minutes)).isoformat(timespec="seconds"), **extra}
    blocked = at(1, **{safety.FOLLOW_UP_MARK: True})
    assert safety.follow_up([at(35), blocked], call("goi_y").calls, now) is None
    assert safety.follow_up([at(20), blocked], call("goi_y").calls, now) == "suc_khoe"
    assert safety.follow_up([blocked], call("goi_y").calls, now) is None
