"""Dataset v6 (vòng 2): bản trong repo qua kiểm tra, giữ nguyên val cũ, không dạy gợi ý món ngay sau chuyện dị ứng."""

import hashlib
import importlib.util
import json

import pytest

from app import tools
from app.catalog import normalize
from datagen import build_v6, check_v5

ROWS = {s: check_v5.load(build_v6.OUT / f"{s}.jsonl") for s in ("train", "val")}


@pytest.fixture(scope="module")
def products():
    b = build_v6.Builder()
    b.close()
    return b.products


def final(row):
    return [c["function"] for c in row["messages"][-1].get("tool_calls") or []]


def test_committed_dataset_passes_checks(products, monkeypatch):
    monkeypatch.setattr("app.recommend.in_tea", lambda p, words: None)  # lúc sinh dữ liệu "trà" còn tính cả trà sữa (đổi 27/12/2026)
    assert build_v6.check(ROWS, products) == []
    assert json.loads((build_v6.OUT / "tools.json").read_text(encoding="utf-8")) == tools.TOOLS_V2
    count = {g: sum(r["group"] == g for r in ROWS["train"]) for g in build_v6.TARGETS}
    assert count == {g: n for g, (n, _) in build_v6.TARGETS.items()}


def test_old_val_is_kept_so_scores_stay_comparable():
    old = check_v5.load(build_v6.ROOT / "dataset" / "v5" / "val.jsonl")
    for a, b in zip(old, ROWS["val"]):
        assert a["id"] == b["id"]
        if a["kind"] == "call":
            a["messages"][0]["content"] = tools.SYSTEM_PROMPT_V2
        assert a["messages"] == b["messages"]
    assert {r["group"] for r in ROWS["val"][len(old):]} == set(build_v6.NEW)


def test_train_never_repeats_val_or_question_sheets():
    said = {check_v5._norm(r["messages"][-2]["content"]) for r in ROWS["train"] if r["kind"] == "call"}
    val = {check_v5._norm(r["messages"][-2]["content"]) for r in ROWS["val"] if r["kind"] == "call"}
    assert not said & val
    assert not said & {check_v5._norm(s) for s in build_v6.sheet_sentences()}


def test_no_drink_suggestion_right_after_a_health_question():
    for r in ROWS["train"]:
        if r["group"].startswith("goi_y") or r["group"] == "so_sanh_gia":
            reasons = {c["function"]["arguments"].get("ly_do") for m in r["messages"][1:-1] for c in m.get("tool_calls") or []}
            assert not reasons & set(build_v6.HEALTH), r["id"]


def test_same_sentence_never_has_two_labels():
    seen = {}
    for r in ROWS["train"]:
        if r["kind"] == "call" and len(r["messages"]) == 3:
            key = normalize(r["messages"][1]["content"]).strip("?!. ")
            label = normalize(json.dumps(final(r), ensure_ascii=False, sort_keys=True))
            assert seen.setdefault(key, label) == label, key


def test_delivery_questions_no_longer_go_to_staff():
    for r in ROWS["train"]:
        if r["group"] == "chuyen_nhan_vien":
            assert not normalize(r["messages"][-2]["content"]).strip("?!. ").startswith("phi ship bao nhieu")


def test_build_is_reproducible(monkeypatch):
    monkeypatch.setattr(build_v6, "TARGETS", {g: (3, min(v, 1)) for g, (_, v) in build_v6.TARGETS.items()})
    monkeypatch.setattr(build_v6.b5, "WRITE_TARGETS", {k: (2, 0) for k in build_v6.b5.WRITE_TARGETS})
    a, b = build_v6.build(), build_v6.build()
    assert json.dumps(a, ensure_ascii=False) == json.dumps(b, ensure_ascii=False)


def test_committed_files_match_manifest():
    manifest = json.loads((build_v6.OUT / "manifest.json").read_text(encoding="utf-8"))
    for name, sha in manifest["sha"].items():
        path = build_v6.OUT / name
        if path.exists():  # *_sft.jsonl không commit, dựng lại bằng datagen.build_v6
            assert hashlib.sha256(path.read_bytes()).hexdigest()[:12] == sha, name
    sources = {p: build_v6.b5._sha(build_v6.ROOT / p) for p in manifest["sources"] if p.endswith("seeds_v6.py") or p.endswith("build_v6.py")}
    assert sources == {p: manifest["sources"][p] for p in sources}, "sửa câu gốc / bộ ráp mà chưa sinh lại dataset v6"


def test_training_notebook_is_up_to_date():
    path = build_v6.ROOT / "kaggle" / "build_train_notebook_v6.py"
    spec = importlib.util.spec_from_file_location("build_train_notebook_v6", path)
    nb = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nb)
    saved = json.loads(nb.OUT.read_text(encoding="utf-8"))
    assert saved == nb.notebook()
    text = "".join("".join(c["source"]) for c in saved["cells"])
    assert "meow-tools-v1" not in text and "dataset/v5" not in text
    assert "MyDrive/meow-tools-v2" in text and 'GGUF_NAME = "meow-tools-v2-q4_k_m.gguf"' in text
