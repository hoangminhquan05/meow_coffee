"""Cách chấm của scripts/eval_tools.py: so tham số theo Ý NGHĨA, không theo chữ."""

import importlib.util
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location(
    "eval_tools", Path(__file__).resolve().parents[1] / "scripts" / "eval_tools.py")
ev = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ev)


def case(expect, alt=(), group="g"):
    return {"expect": expect, "alt": list(alt), "group": group}


def ok(products, want_case, got_spec, previous=None):
    got = ev.calls_of(got_spec)
    names = sorted(c.name for c in got)
    return any(sorted(c.name for c in o) == names and ev.args_match(o, got, products, previous)
               for o in ev.options(want_case))


def tm(ten, hoi=None, **kw):
    return {"name": "tra_mon", "args": {"ten": ten, "hoi": hoi, **kw}}


def gy(**kw):
    return {"name": "goi_y", "args": kw}


def test_same_dish_any_spelling(products):
    assert ok(products, case([tm("bạc xỉu", "gia")]), [tm("bac xiu", "gia")])
    assert not ok(products, case([tm("bạc xỉu", "gia")]), [tm("bạc xỉu kem muối", "gia")])
    assert not ok(products, case([tm("bạc xỉu", "gia")]), [tm("bạc xỉu", "size")])
    assert not ok(products, case([tm("bạc xỉu", "gia", size="L")]), [tm("bạc xỉu", "gia")])


def test_hoi_null_means_any_question(products):
    assert ok(products, case([tm("nước ép cam")]), [tm("nuoc ep cam", "con_ban")])
    assert ok(products, case([tm("nước ép cam")]), [tm("sinh tố cam", "gia")])  # cùng "không có món"


def test_price_compared_by_value(products):
    assert ok(products, case([gy(gia="dưới 30k")]), [gy(gia="dưới 30 nghìn")])
    assert not ok(products, case([gy(gia="dưới 30k")]), [gy(gia="trên 30k")])
    assert not ok(products, case([gy(gia="dưới 30k")]), [gy(gia="dưới 30k", nong_da="da")])  # thêm điều kiện
    assert ok(products, case([gy(loai="trà sữa")]), [gy(loai="Trà Sữa")])


def test_follow_up_compared_after_previous(products):
    previous = {"budget": 30000, "budget_op": "lt", "min_price": 17000, "max_price": 25000,
                "shown": ["Trà mãng cầu"], "tab": "personal"}
    want = case([gy(gia="dưới 30k", so_voi_truoc="re_hon")])
    assert ok(products, want, [gy(gia="dưới 30k", so_voi_truoc="re_hon")], previous)
    assert not ok(products, want, [gy(gia="dưới 30k")], previous)  # quên "rẻ hơn"


def test_alt_answers_and_extra_calls(products):
    want = case([{"name": "chuyen_nhan_vien", "args": {"ly_do": "di_ung"}}],
                alt=[[tm("cà phê đen", "gia"), {"name": "chuyen_nhan_vien", "args": {}}]])
    assert ok(products, want, [{"name": "chuyen_nhan_vien", "args": {"ly_do": "suc_khoe"}}])
    assert ok(products, want, [tm("cf đen", "gia"), {"name": "chuyen_nhan_vien", "args": {}}])
    assert not ok(products, want, [tm("cf đen", "gia")])
