"""Dataset v7: v6 giữ nguyên, chỉ đổi phần sức khỏe theo câu mẫu người dùng duyệt 28/12/2026."""

import hashlib
import importlib.util
import json

import pytest

from app.catalog import normalize
from datagen import build_v6, build_v7, check_v5

ROWS = {s: check_v5.load(build_v7.OUT / f"{s}.jsonl") for s in ("train", "val")}
NEW = {s: [r for r in rows if r["id"].startswith("s")] for s, rows in ROWS.items()}


def names(row):
    return [c["function"]["name"] for c in row["messages"][-1].get("tool_calls") or []]


def said(rows):
    return {check_v5._norm(r["messages"][-2]["content"]) for r in rows if r["kind"] == "call"}


@pytest.fixture(scope="module")
def products():
    b = build_v7.Builder()
    b.close()
    return b.products


def test_new_rows_pass_checks_and_v6_rows_are_untouched(products):
    assert build_v6.check(NEW, products) == []
    for split, rows in ROWS.items():
        assert sorted((r for r in rows if r not in NEW[split]), key=lambda r: r["id"]) == sorted(build_v7.giu_v6(split), key=lambda r: r["id"])
        assert {g: sum(r["group"] == g for r in rows) for g in build_v7.TARGETS} == {g: t[split == "val"] for g, t in build_v7.TARGETS.items()}


def test_health_with_a_dish_question_teaches_both_calls():
    for r in NEW["train"] + NEW["val"]:
        want = {"suc_khoe_mon": lambda n: len(n) > 1 and n[-1] == "chuyen_nhan_vien" and set(n[:-1]) == {"tra_mon"},
                "suc_khoe_tu_van": lambda n: n == ["chuyen_nhan_vien"],
                "nghe_giong_suc_khoe": lambda n: n in (["tra_mon"], ["goi_y"])}[r["group"]]
        assert want(names(r)), r["id"]


def test_old_rule_is_gone_and_no_sentence_has_two_labels():
    seen = {}
    for r in ROWS["train"]:
        assert r["group"] != "di_ung_tiep" and r["id"] not in build_v7.LUAT_CU
        if r["kind"] == "call" and len(r["messages"]) == 3:
            key = normalize(r["messages"][1]["content"]).strip("?!. ")
            label = normalize(json.dumps([c["function"] for c in r["messages"][-1].get("tool_calls") or []], ensure_ascii=False, sort_keys=True))
            assert seen.setdefault(key, label) == label, key


def test_train_never_repeats_val_or_the_health_sentences_used_for_scoring():
    assert not said(ROWS["train"]) & said(ROWS["val"])
    assert not said(NEW["train"]) & {check_v5._norm(c) for c in build_v7.cau_do()}


def test_every_approved_sentence_is_used():
    b = build_v7.Builder()
    b.close()
    assert len(b.mau) == 165
    for split in ("train", "val"):
        assert sum(m["split"] == split for m in b.mau) <= len(NEW[split])


def test_files_match_manifest():
    manifest = json.loads((build_v7.OUT / "manifest.json").read_text(encoding="utf-8"))
    for name, sha in manifest["sha"].items():
        path = build_v7.OUT / name
        if path.exists():  # *_sft.jsonl không commit, dựng lại bằng datagen.build_v7
            assert hashlib.sha256(path.read_bytes()).hexdigest()[:12] == sha, name
    assert manifest["sources"] == {p: build_v6.b5._sha(build_v7.ROOT / p) for p in manifest["sources"]}, "sửa mẫu / bộ ráp mà chưa sinh lại dataset v7"


def test_training_notebook_is_up_to_date():
    path = build_v7.ROOT / "kaggle" / "build_train_notebook_v7.py"
    spec = importlib.util.spec_from_file_location("build_train_notebook_v7", path)
    nb = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nb)
    saved = json.loads(nb.OUT.read_text(encoding="utf-8"))
    assert saved == nb.notebook()
    text = "".join("".join(c["source"]) for c in saved["cells"])
    assert "meow-tools-v2" not in text and "v6" not in text
    assert "SMOKE = False" in text and "SMOKE = True" not in text
    assert "MyDrive/meow-tools-v3" in text and 'GGUF_NAME = "meow-tools-v3-q4_k_m.gguf"' in text
