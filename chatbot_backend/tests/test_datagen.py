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


def test_clarify_history_user_turns_never_name_a_dish(builder):
    """Khách cũng không được tự gõ tên món trong lịch sử (vd hỏi dị ứng kèm tên món)."""
    from app.catalog import match
    for group in ("clarify", "mt_dangling"):
        for _ in range(80):
            row = builder.sample(group, "train")
            history, _ = parse_user(row["prompt"][1]["content"])
            for h in history:
                assert not match(h["user"], builder.products), (group, h["user"])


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


CAFFEINE = ("cafein", "caffein", "cafêin", "decaf", "ca phe in", "cà phê in")


def _has_caffeine(text):
    from app.catalog import normalize
    t = text.lower()
    return any(w in t for w in CAFFEINE) or "cafein" in normalize(text).replace(" ", "")


def test_caffeine_questions_are_handoff_never_ingredients(builder):
    """Caffeine là một chất, menu không lưu → không trả bằng thành phần (10/12/2026)."""
    for split in ("train", "val"):
        for _ in range(40):
            row = builder.sample("caffeine", split)
            assert json.loads(row["completion"][0]["content"]) == {"action": "handoff"}
    for group in ("ingredients", "mt_same", "mt_switch"):
        for _ in range(150):
            row = builder.sample(group, "train")
            _, message = parse_user(row["prompt"][1]["content"])
            if _has_caffeine(message):
                assert json.loads(row["completion"][0]["content"])["action"] == "handoff", message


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


# ---- dataset v3: gợi ý món ------------------------------------------------------------

from app.llm import SYSTEM_PROMPT  # noqa: E402
from app.recommend import parse_budget  # noqa: E402

REC_GROUPS = ("rec_basic", "rec_popular", "rec_cheaper", "rec_more")


def _rows(builder, group, split="train", n=40):
    return [builder.sample(group, split) for _ in range(n)]


def test_prompt_has_recommend_and_keeps_caffeine_handoff():
    assert "- recommend:" in SYSTEM_PROMPT
    handoff = SYSTEM_PROMPT.split("- handoff:", 1)[1]
    assert "caffeine" in handoff and "xin gợi ý" not in handoff


@pytest.mark.parametrize("group", REC_GROUPS)
def test_recommend_labels_copy_customer_words(builder, group):
    for row in _rows(builder, group):
        assert check_row(row) == []
        history, message = parse_user(row["prompt"][1]["content"])
        label = json.loads(row["completion"][0]["content"])
        assert label["action"] == "recommend"
        said = [message] + [h["user"] for h in history]
        for key in ("budget_text", "like"):
            if key in label:
                assert any(label[key] in s for s in said), (key, label, message)
        if "budget_text" in label:
            assert label["budget_op"] in ("lt", "lte") and parse_budget(label["budget_text"])
        assert ("popular" in label) == (group == "rec_popular")
        assert ("cheaper" in label) == (group == "rec_cheaper")


def test_followups_keep_previous_constraints(builder):
    for row in _rows(builder, "rec_cheaper", n=60):
        history, _ = parse_user(row["prompt"][1]["content"])
        label = json.loads(row["completion"][0]["content"])
        first = history[-1]["user"]
        if "budget_text" in label:  # điều kiện cũ chép từ câu gợi ý trước của khách
            assert label["budget_text"] in first


def test_money_phrases_all_parse(builder):
    for _ in range(300):
        assert parse_budget(builder.money_phrase()) is not None


def test_unsupported_preferences_stay_handoff():
    handoff = seeds.TEMPLATES["handoff"]["train"]
    for text in ("gợi ý món ít ngọt", "món nào tốt cho sức khỏe", "uống gì cho tỉnh"):
        assert text in handoff
    for moved in ("nên uống gì", "món bán chạy nhất là gì", "có món nào dưới 30k không"):
        assert moved not in handoff
    # "không caffeine" vẫn chuyển nhân viên; "không cà phê" là gợi ý (phân biệt bằng chữ, không bằng nghĩa)
    assert "món nào không có caffeine" in seeds.TEMPLATES["caffeine"]["train"]
    assert not any("caffein" in p or "cafein" in p for p in seeds.NOCF_PHRASES)


def test_make_test_builds_recommend_history(tmp_path):
    import csv

    sheet = tmp_path / "rec.csv"
    with sheet.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["stt", "trước", "hỏi", "nhãn trước", "nhãn", "ghi chú"])
        w.writerow(["1", "gợi ý món dưới 40k", "rẻ hơn chút",
                    '{"action":"recommend","budget_text":"40k","budget_op":"lt"}',
                    '{"action":"recommend","budget_text":"40k","budget_op":"lt","cheaper":true}', ""])
    rows, errors = _make_test_module().build(sheet, "test_recommend")
    assert errors == [] and rows[0]["meta"]["group"] == "test_recommend"
    history, _ = parse_user(rows[0]["prompt"][1]["content"])
    assert history[0]["assistant"].startswith("Dạ, món dưới 40.000đ")  # câu gợi ý thật của backend


def test_recommend_test_set_is_valid_and_unseen():
    from pathlib import Path

    from app.catalog import normalize

    data = Path(__file__).resolve().parents[1] / "dataset"
    path = data / "test_recommend.jsonl"
    if not path.exists():
        pytest.skip("chưa dựng test_recommend.jsonl")
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert rows and all(check_row(r) == [] for r in rows)
    seen = {normalize(parse_user(json.loads(line)["prompt"][1]["content"])[1])
            for name in ("train", "val")
            for line in (data / f"{name}.jsonl").read_text(encoding="utf-8").splitlines()}
    assert not [r for r in rows if normalize(parse_user(r["prompt"][1]["content"])[1]) in seen]
