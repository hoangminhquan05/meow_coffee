"""Bộ sinh dataset v5 (cách D): tái lập, qua check_v5, đúng khuôn lúc chạy, chặn câu bộ test khóa."""

import json
import random

import pytest

from app import tools, writer
from datagen import build_v5, check_v5, write_v5


@pytest.fixture(scope="module")
def tiny(request):
    """Bộ nhỏ (mỗi nhóm vài mẫu) dựng 2 lần cùng SEED."""
    mp = pytest.MonkeyPatch()
    mp.setattr(build_v5, "TARGETS", {k: (5, 2) for k in build_v5.TARGETS})
    mp.setattr(build_v5, "WRITE_TARGETS", {k: (4, 2) for k in build_v5.WRITE_TARGETS})
    outs, products = [], None
    for _ in range(2):
        b = build_v5.Builder()
        try:
            outs.append(b.build(near=check_v5.near_test()))
        finally:
            b.close()
        products = b.products
    mp.undo()
    return outs, products


def test_reproducible_with_same_seed(tiny):
    (a, b), _ = tiny
    assert json.dumps(a, ensure_ascii=False) == json.dumps(b, ensure_ascii=False)


def test_tiny_build_passes_checks_on_train_and_val(tiny):
    (out, _), products = tiny
    near = check_v5.near_test()
    for split in ("train", "val"):
        assert out[split]
        assert check_v5.check_split(out[split], products, near) == []
    assert {r["group"] for r in out["val"]} == set(build_v5.TARGETS) | set(build_v5.WRITE_TARGETS)


def test_call_samples_match_runtime_format(tiny):
    (out, _), _ = tiny
    calls = [r for r in out["train"] if r["kind"] == "call"]
    assert all(r["messages"][0] == {"role": "system", "content": tools.SYSTEM_PROMPT} for r in calls)
    # lượt cũ có công cụ: assistant(tool_calls) → tool(kết quả) → assistant(câu trả lời), như ToolLLM.messages
    with_tool = [r for r in calls if any(m["role"] == "tool" for m in r["messages"])]
    assert with_tool
    for r in with_tool:
        ms = r["messages"]
        for i, m in enumerate(ms[:-1]):
            if m["role"] == "tool":
                assert ms[i - 1].get("tool_calls") and ms[i + 1]["role"] == "assistant"


def test_write_samples_use_write_prompt_and_pass_check(tiny):
    (out, _), _ = tiny
    writes = [r for r in out["train"] if r["kind"] == "write"]
    assert writes
    for r in writes:
        system, user, answer = r["messages"]
        assert system["content"] == writer.WRITE_PROMPT
        assert writer.check(answer["content"], json.loads(user["content"].split("\nDữ liệu: ", 1)[1]))


def test_near_test_blocks_exact_and_near_duplicates():
    near = check_v5.near_test(["bạc xỉu bao nhiêu tiền", "quán ở đâu"])
    assert near("Bạc xỉu bao nhiêu tiền?")  # khác hoa/thường, dấu câu
    assert near("bac xiu bao nhieu tien")  # mất dấu
    assert near("bạc xỉu bao nhiêu tiền vậy")  # gần trùng
    assert not near("trà đào cam sả có nóng không")


def test_locked_test_messages_never_in_dataset(tiny):
    (out, _), _ = tiny
    tests = {check_v5._norm(m) for m in check_v5.test_messages()}
    for rows in out.values():
        for r in rows:
            user = r["messages"][-2]["content"]
            if r["kind"] == "write":
                user = user.split("\n", 1)[0].removeprefix("Khách hỏi: ")
            assert check_v5._norm(user) not in tests


def test_history_mixes_written_and_template_replies():
    """Lượt qua lần gọi 2 trong lịch sử: lúc là câu "model viết", lúc là câu mẫu (Script.write trả "")."""
    facts = {"dieu_kien": "món đá", "mon": [{"ten": "Trà vải", "size": "S", "gia": "20.000đ"},
                                           {"ten": "Trà ổi hồng", "size": "S", "gia": "22.000đ"}]}
    script = build_v5.Script(random.Random(3))
    got = [script.write("món đá", facts) for _ in range(200)]
    written = [g for g in got if g]
    assert written and len(written) < len(got)
    assert 0.45 < len(written) / len(got) < 0.75
    assert all(writer.check(g, facts) for g in written)


def test_compose_never_claims_best_seller_without_data():
    facts = {"dieu_kien": "món", "mon": [{"ten": "Bạc Xỉu", "size": "S", "gia": "25.000đ"},
                                         {"ten": "Cà phê đen", "size": "S", "gia": "15.000đ"}]}
    for seed in range(30):
        text = write_v5.compose(facts, random.Random(seed))
        assert text and "bán chạy" not in text and len(text.split()) <= write_v5.MAX_WORDS


def test_compose_prefers_full_info_for_one_dish():
    facts = {"ten": "Bạc Xỉu", "gia": {"S": "25.000đ", "M": "30.000đ"}, "con_ban": True,
             "nong_da": "có cả nóng và đá", "thanh_phan": ["Cà phê", "Sữa đặc"]}
    for seed in range(20):
        text = write_v5.compose(facts, random.Random(seed))
        assert "25.000đ" in text and "có cả nóng và đá" in text


def _templates(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, tuple):
        yield x[0]
    elif isinstance(x, list):
        for y in x:
            yield from _templates(y)
    elif isinstance(x, dict):
        for y in x.values():
            yield from _templates(y)


def test_no_slot_free_template_is_near_locked_test():
    from datagen import seeds_v5
    near = check_v5.near_test()
    assert [t for t in _templates(seeds_v5.POOLS) if "{" not in t and near(t)] == []


def test_every_template_pool_has_train_and_val():
    from datagen import seeds_v5

    def leaves(x, path):
        if isinstance(x, dict) and set(x) == {"train", "val"}:
            yield path, x
        elif isinstance(x, dict):
            for k, v in x.items():
                yield from leaves(v, f"{path}.{k}")
    for path, pool in leaves(seeds_v5.POOLS, "S"):
        assert pool["train"] and pool["val"], path
