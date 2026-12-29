"""Nhật ký thử nghiệm (app/debug_log.py): mặc định tắt; bật thì mỗi lượt một dòng, không có thông tin cá nhân."""

import json
import subprocess
from concurrent.futures import ThreadPoolExecutor

import pytest
from test_config import env  # noqa: F401 — fixture môi trường giả
from test_main_tools import call, make, send  # noqa: F401

from app import answers, config, debug_log, tools, unclear
from app.debug_log import DebugLog, redact
from app.llm import Decision
from app.recommend import Weather

UID, TOKEN = "uid-A", "token-A"


@pytest.fixture
def path(tmp_path):
    return tmp_path / "logs" / "chat_debug.jsonl"


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


# ---- công tắc ------------------------------------------------------------------------------

def test_off_by_default(env):  # noqa: F811
    assert config.load().chat_debug_log is False


@pytest.mark.parametrize("value,on", [("1", True), ("true", True), (" ON ", True), ("yes", True),
                                      ("0", False), ("false", False), ("off", False), ("no", False), ("", False)])
def test_switch_values(env, value, on):  # noqa: F811
    env[0].setenv("CHAT_DEBUG_LOG", value)
    assert config.load().chat_debug_log is on


def test_switch_typo_stops(env):  # noqa: F811
    env[0].setenv("CHAT_DEBUG_LOG", "bat")
    with pytest.raises(config.ConfigError, match="CHAT_DEBUG_LOG"):
        config.load()


def test_off_writes_nothing(make, path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(debug_log, "DEFAULT_PATH", path)
    client, _ = make(call("tra_mon", ten="bạc xỉu", hoi="gia"))
    with client:
        assert send(client, "bạc xỉu giá sao")["status"] == "reply"
    assert not path.parent.exists()


def test_same_answer_on_and_off(make, path):  # noqa: F811
    answers_ = []
    for kw in ({}, {"debug_log": DebugLog(path)}):
        client, _ = make(call("goi_y", gia="dưới 30k", nong_da="da"), writes=["Dạ, bạn xem thẻ món bên dưới nhé."],
                         **kw)
        with client:
            r = send(client, "món đá dưới 30k", location_skipped=True)
        answers_.append({k: v for k, v in r.items() if k not in ("id", "created_at")})
    assert answers_[0] == answers_[1]


def test_default_folder_is_git_ignored():
    r = subprocess.run(["git", "check-ignore", "-q", str(debug_log.DEFAULT_PATH)], cwd=config.REPO_ROOT)
    assert r.returncode == 0


# ---- nội dung một dòng ---------------------------------------------------------------------

def test_lookup_row(make, path):  # noqa: F811
    client, _ = make(call("tra_mon", ten="bạc xỉu", hoi="gia", size="M"), debug_log=DebugLog(path))
    with client:
        r = send(client, "bạc xỉu size M giá sao")
    [row] = rows(path)
    assert row["cau_khach"] == "bạc xỉu size M giá sao" and row["luoi_chan"] is None
    assert row["cong_cu"] == [{"ten": "tra_mon", "tham_so": {"ten": "bạc xỉu", "hoi": "gia", "size": "M"}}]
    assert row["tra_loi"] == row["ket_qua_cong_cu"] == r["text"]
    assert row["nguon_cau"] == "mau" and row["trang_thai"] == "reply" and row["loi"] is None
    assert row["giay_goi_1"] >= 0 and row["giay_goi_2"] is None and row["giay_tong"] >= 0 and row["gio"]


def test_recommend_row_written_by_model(make, path):  # noqa: F811
    client, _ = make(call("goi_y", gia="dưới 30k", nong_da="da"), writes=["Dạ, bạn xem thẻ món bên dưới nhé."],
                     debug_log=DebugLog(path))
    with client:
        r = send(client, "món đá dưới 30k", location_skipped=True)
    [row] = rows(path)
    assert row["cong_cu"][0]["tham_so"] == {"gia": "dưới 30k", "nong_da": "da"}
    assert "Điều kiện: món đá dưới 30.000đ. Thẻ món:" in row["ket_qua_cong_cu"]
    assert row["tra_loi"] == r["text"] == "Dạ, bạn xem thẻ món bên dưới nhé."
    assert (row["nguon_cau"], row["lan_goi_2"]) == ("model", "ok") and row["giay_goi_2"] >= 0


@pytest.mark.parametrize("written,second", [("Dạ, món này 999.000đ ạ.", "rejected"), (TimeoutError(), "error")])
def test_second_call_failed_is_template(make, path, written, second):  # noqa: F811
    client, _ = make(call("goi_y", gia="dưới 30k", nong_da="da"), writes=[written], debug_log=DebugLog(path))
    with client:
        send(client, "món đá dưới 30k", location_skipped=True)
    [row] = rows(path)
    assert (row["nguon_cau"], row["lan_goi_2"]) == ("mau", second) and row["giay_goi_2"] is not None


def test_guard_row(make, path):  # noqa: F811
    client, _ = make(call("goi_y"), debug_log=DebugLog(path))
    with client:
        send(client, "mình dị ứng sữa")
    [row] = rows(path)
    assert row["luoi_chan"] == "di_ung" and row["trang_thai"] == "handoff"
    assert row["giay_goi_1"] is not None and row["giay_goi_2"] is None and row["nguon_cau"] == "mau"


def test_direct_reply_is_by_model(make, path):  # noqa: F811
    client, _ = make(Decision(reply="Dạ, chào bạn ạ."), Decision(reply="Giá 20.000đ ạ"), debug_log=DebugLog(path))
    with client:
        send(client, "chào quán")
        send(client, "ừ")
    first, second = rows(path)
    assert first["nguon_cau"] == "model" and first["cong_cu"] == []
    assert second["nguon_cau"] == "mau" and second["tra_loi"] == answers.CLARIFY  # câu model bị loại


def test_model_errors_are_logged_by_type(make, path):  # noqa: F811
    client, _ = make(TimeoutError("http://127.0.0.1:11434 chi tiết"), tools.BadCall("goi_y: sai"),
                     debug_log=DebugLog(path))
    with client:
        send(client, "câu 1")
        send(client, "câu 2")
    down, bad = rows(path)
    assert down["loi"] == "TimeoutError" and down["tra_loi"] == answers.AI_DOWN and down["giay_goi_1"] is not None
    assert bad["loi"] == "BadCall" and bad["tra_loi"] == unclear.NEED


def test_retry_with_same_request_id_is_one_row(make, path):  # noqa: F811
    client, _ = make(call("tra_mon", ten="bạc xỉu", hoi="gia"), debug_log=DebugLog(path))
    with client:
        for _i in range(2):
            send(client, "bạc xỉu giá sao", request_id="a" * 32)
    assert len(rows(path)) == 1


# ---- không ghi thông tin cá nhân -----------------------------------------------------------

class FakeWeather:
    def get(self, lat, lng):
        return Weather(temp_c=33)


def test_location_turn_has_no_coordinates_uid_token(make, path):  # noqa: F811
    client, _ = make(call("goi_y", gia="dưới 30k"), debug_log=DebugLog(path), weather=FakeWeather())
    with client:
        ask = send(client, "gợi ý món dưới 30k")
        assert ask["status"] == "ask_location"
        send(client, "gợi ý món dưới 30k", pending_id=ask["pending_id"],
             location={"lat": 10.762622, "lng": 106.660172})
    first, second = rows(path)
    assert first["trang_thai"] == "ask_location" and first["giay_goi_1"] is not None
    assert second["dung_lai_cong_cu"] is True and second["giay_goi_1"] is None  # không gọi model lần 1 nữa
    raw = path.read_text(encoding="utf-8")
    for secret in (UID, TOKEN, "10.762", "106.660", ask["pending_id"]):
        assert secret not in raw


def test_personal_data_in_message_is_masked(make, path):  # noqa: F811
    client, _ = make(call("tra_mon", ten="bạc xỉu 0912 345 678", hoi="gia"), debug_log=DebugLog(path))
    with client:
        send(client, "mình tên là Trần Văn An, sđt 0912 345 678, mail an.tran@example.com, bạc xỉu giá sao")
    raw = path.read_text(encoding="utf-8")
    for secret in ("Trần", "Văn An", "0912", "345 678", "an.tran", "example.com"):
        assert secret not in raw
    assert "bạc xỉu giá sao" in raw


@pytest.mark.parametrize("text,hidden", [
    ("gọi +84 912.345.678 nhé", "912"), ("số 0912345678", "0912345678"), ("84912345678", "84912345678"),
    ("ở 10.762622, 106.660172", "10.76"), ("lat=10.776812 lng=106.700923", "10.77"), ("lat=10.776812 lng=106.700923", "106.7"),
    ("10.776, 106.700", "106.7"), ("abcdefghijklmnopqrstuvwxyzabcdef", "abc"), ("a_b+c@mail.co", "mail.co"), ("tên mình là Lan Anh", "Lan"),
    ("em tên Hùng", "Hùng"), ("eyJhbGciOiJSUzI1NiIsImtpZCI6IjEyMyJ9.abc", "eyJ")])
def test_redact(text, hidden):
    assert hidden not in redact(text) and "[" in redact(text)


@pytest.mark.parametrize("text", [
    "S 30.000đ, M 35.000đ, L 40.000đ", "dưới 30k", "từ 20.000 đến 30.000 đồng", "100.000.000đ", "2 ly size M, 3 ly size L",
    "20.000, 30.000", "10.000 đến 105.000 đồng", "15.000, 100.000", "món này tên gì", "món đó tên là gì vậy", "quán mình tên gì", "7 giờ 30 tới 21 giờ", "combo 2 người giá 50000", "Trà Đào Cam Sả 30000, Bạc Xỉu 25000"])
def test_redact_keeps_normal_text(text):
    assert redact(text) == text


@pytest.mark.parametrize("text,name", [
    ("minh ten la Lan", "Lan"), ("Minh ten Lan, cho 2 ly bac xiu", "Lan"), ("ten minh la tran van an", "tran van an"),
    ("ten la Hoa nhe", "Hoa"), ("e ten Quan", "Quan"), ("toi ten la Nguyen Thi Hoa", "Nguyen Thi Hoa"), ("mk tên Vy", "Vy"),
    ("ten cua em la Binh", "Binh"), ("MINH TEN LA LAN", "LAN"), ("mình tên là Chi", "Chi"), ("ho ten: Le Van Tam", "Le Van Tam"),
    ("cho mình 1 ly, mình tên Lan", "Lan"), ("giao cho minh, ten la Lan", "Lan")])
def test_redact_names_typed_without_accents(text, name):
    assert name not in redact(text) and "[tên]" in redact(text)


@pytest.mark.parametrize("text", [
    "mon do ten la gi", "mon do ten gi", "mon nay ten la j vay", "quan minh ten gi", "ten quan la gi", "quan ten la gi",
    "món đó tên là trà đào", "mon do ten la tra dao", "cho mình tên món đó", "cho minh ten quan voi", "bạn nói rõ giúp mình tên món nhé", "xin ten cac mon",
    "minh ten gi ke toi", "em thích trà đào", "ten mon la gi", "ten nuoc uong", "tiền là bao nhiêu", "minh len la mua lien"])
def test_redact_keeps_dish_and_shop_names(text):
    assert redact(text) == text


# ---- độ bền --------------------------------------------------------------------------------

def test_write_error_does_not_break_the_answer(make, tmp_path):  # noqa: F811
    blocked = tmp_path / "file"
    blocked.write_text("x", encoding="utf-8")  # thư mục cha lại là file → không tạo được
    client, _ = make(call("tra_mon", ten="bạc xỉu", hoi="gia"), debug_log=DebugLog(blocked / "a.jsonl"))
    with client:
        assert send(client, "bạc xỉu giá sao")["status"] == "reply"


def test_parallel_writes_keep_one_row_per_line(path):
    log = DebugLog(path)

    def one(i):
        log.write(message=f"câu {i}\nxuống dòng", guard=None, calls=(), result=None, text="ờ", by_model=True,
                  status="reply", second_call="-", reused=False, error=None, call1_s=0.1, call2_s=None, total_s=0.1)

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(one, range(60)))
    assert sorted(int(r["cau_khach"].split()[1]) for r in rows(path)) == list(range(60))
