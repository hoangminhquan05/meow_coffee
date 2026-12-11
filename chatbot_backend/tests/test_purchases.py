"""Lịch sử mua (bước 5) + món bán chạy 30 ngày (bước 5b) — Firestore giả, không đụng Firebase."""

import logging
from datetime import datetime, timedelta, timezone

import pytest

from app import firebase
from app.popular import PopularItems
from app.purchases import FETCH_LIMIT, PurchaseHistory, count_items, valid_item
from app.recommend import recommend
from app.schemas import Intent

NOW = datetime(2026, 12, 11, 9, 0, tzinfo=timezone.utc)


def item(pid, qty=1, name=None, price=25000):
    return {"product_id": pid, "name": name or pid, "unit_price": price, "quantity": qty,
            "category": "Trà"}


def order(uid, *items, status="completed", channel="online", days_ago=1.0):
    customer = {"id": uid, "name": "Khách", "phone": "0900000000"} if uid else None
    return {"status": status, "channel": channel, "customer": customer, "items": list(items),
            "created_at": NOW - timedelta(days=days_ago), "total": 1}


class FakeOrders:
    """Mô phỏng 2 truy vấn của firebase.py trên danh sách đơn trong bộ nhớ (chỉ trả status + items)."""

    def __init__(self, orders):
        self.orders, self.calls = list(orders), []

    @staticmethod
    def _public(o):
        return {k: o[k] for k in firebase.ORDER_FIELDS if k in o}

    def customer_orders(self, uid, limit):
        self.calls.append(("customer", uid, limit))
        mine = [o for o in self.orders
                if o["channel"] == "online" and (o.get("customer") or {}).get("id") == uid]
        mine.sort(key=lambda o: o["created_at"], reverse=True)
        return [self._public(o) for o in mine[:limit]]

    def orders_since(self, start):
        self.calls.append(("since", start))
        return [self._public(o) for o in self.orders if o["created_at"] >= start]


# ---- Bước 5: lịch sử mua -------------------------------------------------------------

def test_completed_only_and_only_this_customer():
    fake = FakeOrders([
        order("u1", item("tra_vai")), order("u1", item("tra_vai"), item("tra_dao", 2)),
        order("u1", item("ca_phe_sua", 5), status="cancelled"),
        order("u1", item("bac_xiu", 3), status="delivering"),
        order("u2", item("ca_phe_sua", 9)),  # khách khác
        order(None, item("cacao", 4), channel="in_store"),  # tại quầy chưa gắn khách
    ])
    assert PurchaseHistory(fake.customer_orders).counts("u1") == {"tra_vai": 2, "tra_dao": 2}
    assert fake.calls == [("customer", "u1", FETCH_LIMIT)]


def test_only_20_most_recent_completed():
    orders = [order("u1", item("moi"), days_ago=i) for i in range(20)]
    orders += [order("u1", item("cu"), days_ago=100 + i) for i in range(5)]
    orders += [order("u1", item("huy"), status="cancelled", days_ago=0.5) for _ in range(3)]
    assert PurchaseHistory(FakeOrders(orders).customer_orders).counts("u1") == {"moi": 20}


def test_new_customer_and_errors_give_empty(caplog):
    assert PurchaseHistory(FakeOrders([]).customer_orders).counts("u1") == {}

    def broken(uid, limit):
        raise RuntimeError(f"quota exceeded for {uid}")

    caplog.set_level(logging.DEBUG)
    assert PurchaseHistory(broken).counts("secret-uid") == {}
    assert "RuntimeError" in caplog.text and "secret-uid" not in caplog.text


@pytest.mark.parametrize("bad", [
    {"product_id": "", "name": "x", "unit_price": 1, "quantity": 1},
    {"product_id": "  ", "name": "x", "unit_price": 1, "quantity": 1},
    {"name": "x", "unit_price": 1, "quantity": 1},
    {"product_id": "a", "name": "", "unit_price": 1, "quantity": 1},
    {"product_id": "a", "name": "x", "unit_price": -1, "quantity": 1},
    {"product_id": "a", "name": "x", "unit_price": 1, "quantity": 0},
    {"product_id": "a", "name": "x", "unit_price": 1, "quantity": 1.5},
    {"product_id": "a", "name": "x", "unit_price": 1, "quantity": True},
    {"product_id": "a", "name": "x", "unit_price": 1, "quantity": "2"},
    {"product_id": "a", "name": "x", "unit_price": float("inf"), "quantity": 1},
    "không phải dict", None,
])
def test_invalid_items_skipped(bad):
    assert not valid_item(bad)
    assert count_items([{"status": "completed", "items": [bad, item("ok", 2)]}]) == {"ok": 2}


def test_valid_item_edge_cases():
    assert valid_item(item("a", qty=2.0, price=0))  # 2.0 ly vẫn là số nguyên; món tặng giá 0
    assert count_items([{"status": "completed", "items": "hỏng"}, {"status": "completed"},
                        "không phải dict"]) == {}


def test_bought_item_leads_personal_tab(products):
    ids = {p["name"]: p["id"] for p in products}
    fake = FakeOrders([order("u1", item(ids["Trà mãng cầu"])), order("u1", item(ids["Trà mãng cầu"])),
                       order("u1", item(ids["Cà phê sữa"], 4), status="cancelled")])
    r = recommend(products, Intent(action="recommend", budget_text="100k"),  # có điều kiện → tab cá nhân
                  purchases=PurchaseHistory(fake.customer_orders).counts("u1"))
    assert r.personal[0]["name"] == "Trà mãng cầu"
    assert r.personal[0]["reason"] == "bạn hay gọi món này"
    assert "Cà phê sữa" not in [i["name"] for i in r.personal]  # đơn hủy không tính


# ---- Bước 5b: món bán chạy 30 ngày ---------------------------------------------------

def popular_with(orders, **kw):
    fake = FakeOrders(orders)
    clock = [0.0]
    pop = PopularItems(fake.orders_since, clock=lambda: clock[0], now=lambda: NOW, **kw)
    return pop, fake, clock


def test_popular_counts_both_channels_completed_30_days():
    pop, fake, _ = popular_with([
        order("u1", item("a", 2)), order(None, item("a", 3), channel="in_store"),
        order("u2", item("b", 1), days_ago=29.9),
        order("u1", item("a", 50), status="cancelled"),
        order("u1", item("c", 7), status="delivering"),
        order("u1", item("b", 99), days_ago=30.1),  # cũ hơn 30 ngày
    ])
    assert pop.counts() == {"a": 5, "b": 1}
    assert fake.calls == [("since", NOW - timedelta(days=30))]


def test_popular_cached_for_an_hour():
    pop, fake, clock = popular_with([order("u1", item("a"))])
    pop.counts()
    clock[0] = 3599
    pop.counts()
    assert len(fake.calls) == 1
    clock[0] = 3600
    pop.counts()
    assert len(fake.calls) == 2


def test_popular_result_is_a_copy():
    pop, _, _ = popular_with([order("u1", item("a"))])
    pop.counts()["a"] = 999
    assert pop.counts() == {"a": 1}


def test_popular_error_uses_stale_cache_then_retries_after_a_minute():
    pop, fake, clock = popular_with([order("u1", item("a", 4))])
    assert pop.counts() == {"a": 4}
    calls = []

    def broken(start):
        calls.append(start)
        raise TimeoutError

    pop.fetch = broken
    clock[0] = 4000
    assert pop.counts() == {"a": 4}  # bản cũ
    clock[0] = 4030
    assert pop.counts() == {"a": 4} and len(calls) == 1  # chưa đủ 1 phút → không đọc lại
    clock[0] = 4061
    pop.counts()
    assert len(calls) == 2


def test_popular_error_without_cache_gives_empty(products):
    def broken(start):
        raise TimeoutError

    pop = PopularItems(broken, now=lambda: NOW)
    counts = pop.counts()
    assert counts == {}
    r = recommend(products, Intent(action="recommend"), popular=counts)
    assert r.status == "recommend" and len(r.popular) == 3
    assert all("ly" not in i["reason"] for i in r.popular)  # không ghi số ly


# ---- firebase.py: đúng truy vấn, chỉ đọc status + items ------------------------------

class RecordingQuery:
    def __init__(self, log, docs):
        self.log, self.docs = log, docs

    def __getattr__(self, name):
        def call(*args, **kwargs):
            self.log.append((name, args, kwargs))
            return self
        return call

    def stream(self):
        class Doc:
            def __init__(self, data):
                self._data = data

            def to_dict(self):
                return self._data
        return [Doc(d) for d in self.docs]


class RecordingDb:
    def __init__(self, docs):
        self.log, self.docs = [], docs

    def collection(self, name):
        self.log.append(("collection", (name,), {}))
        return RecordingQuery(self.log, self.docs)


def _filters(log):
    out = []
    for name, args, kwargs in log:
        if name == "where":
            f = kwargs["filter"]
            out.append((f.field_path, f.op_string, f.value))
    return out


def test_firebase_customer_orders_query(monkeypatch):
    db = RecordingDb([{"status": "completed", "items": []}, None])
    monkeypatch.setattr(firebase, "_db", db)
    assert firebase.customer_orders("u1", 50) == [{"status": "completed", "items": []}, {}]
    assert db.log[0] == ("collection", ("orders",), {})
    assert _filters(db.log) == [("channel", "==", "online"), ("customer.id", "==", "u1")]
    calls = {name: (args, kwargs) for name, args, kwargs in db.log}
    assert calls["order_by"] == (("created_at",), {"direction": "DESCENDING"})
    assert calls["limit"] == ((50,), {}) and calls["select"] == ((["status", "items"],), {})
    for bad in ("", "a/b"):
        with pytest.raises(ValueError):
            firebase.customer_orders(bad, 50)


def test_firebase_orders_since_query(monkeypatch):
    db = RecordingDb([])
    monkeypatch.setattr(firebase, "_db", db)
    start = NOW - timedelta(days=30)
    assert firebase.orders_since(start) == []
    assert _filters(db.log) == [("created_at", ">=", start)]
    assert ("select", (["status", "items"],), {}) in db.log
