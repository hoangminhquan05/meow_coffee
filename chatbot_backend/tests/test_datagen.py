"""Sinh dataset (bước 7): mỗi nhóm sinh ra mẫu hợp lệ; lỗi gõ giữ đúng nhãn query; tái lập được."""

import json
import random

import pytest

from datagen import seeds
from datagen.build import TARGETS, Builder
from datagen.check import check_row, parse_user
from datagen.noise import Seg, noisy, parse, strip_marks, telex


@pytest.fixture(scope="module")
def builder():
    return Builder(seed=123)


@pytest.mark.parametrize("group", list(TARGETS))
@pytest.mark.parametrize("split", ["train", "val"])
def test_every_group_makes_valid_rows(builder, group, split):
    for _ in range(15):
        row = builder.sample(group, split)
        assert check_row(row) == [], row


def test_noise_keeps_query_verbatim():
    rng = random.Random(7)
    for _ in range(300):
        msg, roles = noisy(parse("{dish} {size} bao nhiêu", {"dish": "trà đào cam sả",
                                                              "size": "size M"}), rng)
        assert roles["dish"] in msg


def test_helpers():
    assert strip_marks("Trà Đào Cam Sả") == "Tra Dao Cam Sa"
    assert telex("không") == "khoong" and telex("được") == "dduwowcj"
    assert noisy([Seg("xin chào")], random.Random(1), fillers=False)[1] == {}


def test_reproducible():
    a = [Builder(seed=5).sample("price_size", "train") for _ in range(3)]
    b = [Builder(seed=5).sample("price_size", "train") for _ in range(3)]
    assert [r["prompt"] for r in a] == [r["prompt"] for r in b]


def test_val_uses_only_val_phrasings(builder):
    """Câu gốc của val không nằm trong train → val đo được khả năng hiểu câu lạ."""
    for group, t in seeds.TEMPLATES.items():
        assert not set(t["train"]) & set(t["val"]), group


def test_clarify_history_never_mentions_a_dish(builder):
    for _ in range(60):
        row = builder.sample("clarify", "train")
        history, _ = parse_user(row["prompt"][1]["content"])
        for h in history:
            assert not any(name in h["assistant"] for name in builder.names)


def _make_test_module():
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "scripts" / "make_test.py"
    spec = importlib.util.spec_from_file_location("make_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_make_test_from_sheet(tmp_path):
    import csv

    sheet = tmp_path / "draft.csv"
    with sheet.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["stt", "trước", "hỏi", "nhãn trước", "nhãn", "ghi chú"])
        w.writerow(["VD1", "", "ví dụ bỏ qua", "", "", ""])
        w.writerow(["1", "", "ly lớn bạc xỉu nhiêu vậy shop", "",
                    '{"action":"search_menu","query":"bạc xỉu","size":"L","field":"price"}', ""])
        w.writerow(["2", "trà đào có nóng ko", "thế size L bao nhiêu",
                    '{"action":"search_menu","query":"trà đào","field":"temperature"}',
                    '{"action":"search_menu","query":"Trà Đào Cam Sả","size":"L",'
                    '"field":"price"}', ""])
        w.writerow(["3", "", "chưa gán nhãn", "", "", ""])
    rows, errors = _make_test_module().build(sheet)
    assert len(rows) == 2 and len(errors) == 1 and "stt 3" in errors[0]
    history, message = parse_user(rows[1]["prompt"][1]["content"])
    assert message == "thế size L bao nhiêu"
    assert history[0]["assistant"].startswith("Dạ, Trà Đào Cam Sả")  # câu trả lời thật


def test_query_not_copied_is_reported(tmp_path):
    import csv

    sheet = tmp_path / "draft.csv"
    with sheet.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["stt", "trước", "hỏi", "nhãn trước", "nhãn", "ghi chú"])
        w.writerow(["1", "", "bac xiu bn", "",
                    '{"action":"search_menu","query":"Bạc Xỉu","field":"price"}', ""])
    _, errors = _make_test_module().build(sheet)
    assert errors and "không chép" in errors[0]


def test_temp_label_only_for_price_sizes_availability(builder):
    seen = set()
    for group in ("price_size", "price", "sizes", "availability", "temperature"):
        for _ in range(80):
            row = builder.sample(group, "train")
            intent = json.loads(row["completion"][0]["content"])
            if "temp" in intent:
                seen.add(group)
                assert intent["field"] != "temperature"
    assert seen == {"price_size", "price", "sizes", "availability"}
