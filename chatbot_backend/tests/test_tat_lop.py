"""Nhật ký từng lớp luật, công tắc Deps.off (app/main.py) và script phát lại scripts/tat_lop.py."""

import importlib.util
import json

import pytest
from test_main_tools import call, make, send  # noqa: F401

from app import config
from app.debug_log import DebugLog
from app.main import Deps

spec = importlib.util.spec_from_file_location("tat_lop", config.REPO_ROOT / "chatbot_backend" / "scripts" / "tat_lop.py")
tat_lop = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tat_lop)


def rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


COLD = {"ten": "goi_y", "tham_so": {"nong_da": "da", "khong_ca_phe": True}}


@pytest.fixture
def talk(make, tmp_path):  # noqa: F811
    """Lượt 1: model bỏ sót "không cà phê", lớp said thêm lại. Lượt 2: model chép "rẻ hơn", compare gọi lại model không kèm lịch sử."""
    path = tmp_path / "log.jsonl"
    client, _ = make(call("goi_y", nong_da="da"), call("goi_y", so_voi_truoc="re_hon"), call("tra_mon", ten="Bạc Xỉu", hoi="gia"),
                     debug_log=DebugLog(path))
    with client:
        send(client, "món đá không cà phê", location_skipped=True)
        send(client, "bạc xỉu giá sao", location_skipped=True)
    return path


def test_log_has_raw_calls_and_layers(talk):
    first, second = rows(talk)
    assert first["goi_model"] == [{"luot_cu": 0, "cau": "món đá không cà phê", "cong_cu": [{"ten": "goi_y", "tham_so": {"nong_da": "da"}}]}]
    assert first["cac_lop"] == [{"lop": "said", "cong_cu": [COLD]}] and first["cong_cu"] == [COLD]
    assert [(g["luot_cu"], g["cong_cu"][0]["ten"]) for g in second["goi_model"]] == [(1, "goi_y"), (0, "tra_mon")]
    assert second["goi_lai"] and second["cac_lop"][0]["lop"] == "compare"
    assert (first["luot_truoc"], second["luot_truoc"]) == (0, 1)
    assert first["khach"] == second["khach"] and len(first["khach"]) == 8


def test_health_part_is_logged(make, tmp_path):  # noqa: F811
    path = tmp_path / "log.jsonl"
    client, _ = make(call("tra_mon", ten="Bạc Xỉu", hoi="gia"), debug_log=DebugLog(path))
    with client:
        send(client, "mình dị ứng sữa, bạc xỉu giá sao")
    [row] = rows(path)
    assert [x["lop"] for x in row["cac_lop"]] == ["other_part", "with_staff"]
    assert "dị ứng" in row["cau_khach"] and "dị ứng" not in row["goi_model"][0]["cau"]


def test_layer_can_be_switched_off(make):  # noqa: F811
    client, _ = make(call("goi_y", nong_da="da"), off=frozenset({"said"}))
    with client:
        assert "không cà phê" not in send(client, "món đá không cà phê", location_skipped=True)["text"]


def test_unknown_layer_stops():
    with pytest.raises(ValueError, match="saidd"):
        Deps(menu=None, llm=None, verify_uid=None, history=None, off=frozenset({"saidd"}))


def test_replay_counts_each_layer(talk, menu):
    stats, changed, off_log = tat_lop.replay(rows(talk), menu)
    assert off_log == 0
    assert stats["said"] == {"co_tac_dung": 1, "doi": 1, "can_model": 0}
    assert stats["compare"] == {"co_tac_dung": 1, "doi": 1, "can_model": 0}
    assert stats["unclear"] == {"co_tac_dung": 0, "doi": 0, "can_model": 0}
    assert [(c["lop"], c["cau_khach"]) for c in changed if c["lop"] != tat_lop.ALL] == [
        ("said", "món đá không cà phê"), ("compare", "bạc xỉu giá sao")]
    assert "không cà phê" in changed[0]["bat_cau"] and changed[0]["dung_hon"] == ""


@pytest.mark.parametrize("off", [frozenset(), frozenset({"said"})])
def test_switching_said_off_does_not_change_when_compare_asks_again(make, off):  # noqa: F811
    client, llm = make(call("goi_y", loai="trà"), call("goi_y", so_voi_truoc="re_hon"), off=off)
    with client:
        send(client, "gợi ý trà đi", location_skipped=True)
        send(client, "còn món nào khác không", location_skipped=True)
    assert len(llm.calls) == 2  # câu nói tiếp: compare không gọi lại model, dù said bật hay tắt


def test_ambiguous_dish_is_logged(make, tmp_path):  # noqa: F811
    path = tmp_path / "log.jsonl"
    client, _ = make(call("tra_mon", ten="trà sữa", hoi="gia"), debug_log=DebugLog(path), off=frozenset({"said", "unclear"}))
    with client:
        assert send(client, "trà sữa giá sao")["status"] == "clarify"
    assert [x["lop"] for x in rows(path)[0]["cac_lop"]] == ["trung_ten"]
