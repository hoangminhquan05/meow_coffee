"""Lịch sử chat (bước 6) qua API, với Firestore giả trong bộ nhớ (MemoryHistory)."""

import threading

import pytest
from fastapi.testclient import TestClient

from app.history import RECENT_PAIRS, MemoryHistory
from fake_llm import FakeLLM
from app.main import Deps, create_app
from tests.test_main import chat, fake_verify

AUTH = {"Authorization": "Bearer token-A"}
AUTH_B = {"Authorization": "Bearer token-B"}


class RecordingLLM(FakeLLM):
    """FakeLLM ghi lại lịch sử nhận được; có thể bắt chờ (giả lập model đang chạy)."""

    def __init__(self):
        self.calls: list[list] = []
        self.entered = threading.Semaphore(0)
        self.release = threading.Event()
        self.release.set()

    def intent(self, history, message):
        self.calls.append(history)
        self.entered.release()
        assert self.release.wait(5), "test treo"
        return super().intent(history, message)


@pytest.fixture
def llm():
    return RecordingLLM()


@pytest.fixture
def store():
    return MemoryHistory()


@pytest.fixture
def client(menu, llm, store):
    deps = Deps(menu=menu, llm=llm, verify_uid=fake_verify, history=store)
    with TestClient(create_app(deps)) as c:
        yield c


def history(client, headers=AUTH, **params):
    r = client.get("/assistant/history", headers=headers, params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_saved_and_listed_newest_first(client):
    first = chat(client, "bac xiu bao nhieu").json()
    second = chat(client, "matcha").json()
    assert first["id"] and second["id"]
    items = history(client)["items"]
    assert [i["id"] for i in items] == [second["id"], first["id"]]
    assert items[1]["user"] == "bac xiu bao nhieu"
    assert items[1]["assistant"] == first["text"]
    assert items[0]["status"] == "clarify"
    assert set(items[0]) == {"id", "user", "assistant", "status", "created_at"}


def test_a_cannot_see_or_delete_b(client):
    chat(client, "bac xiu", token="token-A")
    chat(client, "cacao", token="token-B")
    assert [i["user"] for i in history(client)["items"]] == ["bac xiu"]
    assert [i["user"] for i in history(client, AUTH_B)["items"]] == ["cacao"]

    assert client.delete("/assistant/history", headers=AUTH).status_code == 204
    assert history(client)["items"] == []
    assert len(history(client, AUTH_B)["items"]) == 1  # B không bị ảnh hưởng


@pytest.mark.parametrize("method", ["get", "delete"])
def test_history_requires_token(client, method):
    assert getattr(client, method)("/assistant/history").status_code == 401


def test_45_pairs_three_pages(client):
    sent = [chat(client, f"bac xiu lan {n}").json()["id"] for n in range(45)]
    pages, cursor = [], None
    while True:
        page = history(client, limit=20, **({"cursor": cursor} if cursor else {}))
        pages.append(page["items"])
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert [len(p) for p in pages] == [20, 20, 5]
    got = [i["id"] for p in pages for i in p]
    assert got == sent[::-1]  # không trùng, không sót, mới → cũ đúng thứ tự gửi


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 51}, {"cursor": "../x"},
                                    {"cursor": "abc"}])
def test_bad_page_params_422(client, params):
    r = client.get("/assistant/history", headers=AUTH, params=params)
    assert r.status_code == 422


def test_same_request_id_saved_once(client, llm):
    one = chat(client, "bac xiu", request_id="req-same-0001").json()
    two = chat(client, "bac xiu", request_id="req-same-0001").json()
    assert one == two
    assert len(llm.calls) == 1  # lần 2 không gọi model
    assert len(history(client)["items"]) == 1


def test_same_request_id_in_parallel_saved_once(client, llm):
    llm.release.clear()
    results = []
    threads = [threading.Thread(target=lambda: results.append(
        chat(client, "bac xiu", request_id="req-parallel-01").json())) for _ in range(2)]
    for t in threads:
        t.start()
    for _ in threads:  # cả 2 đều đang "chờ model"
        assert llm.entered.acquire(timeout=5)
    llm.release.set()
    for t in threads:
        t.join(5)
    assert results[0]["id"] == results[1]["id"]
    assert len(history(client)["items"]) == 1


def test_delete_while_model_running_leaves_history_empty(client, llm):
    chat(client, "cacao")
    assert llm.entered.acquire(timeout=5)  # tiêu lượt "cacao"
    llm.release.clear()
    result = []
    t = threading.Thread(target=lambda: result.append(chat(client, "cau khac").json()))
    t.start()
    assert llm.entered.acquire(timeout=5)  # lượt mới đã đọc generation, model đang chạy
    assert client.delete("/assistant/history", headers=AUTH).status_code == 204
    llm.release.set()
    t.join(5)

    assert result[0]["status"] == "reply" and result[0]["id"] is None  # vẫn trả lời, không lưu
    assert history(client)["items"] == []
    assert chat(client, "matcha").json()["id"]  # sau khi xóa vẫn chat/lưu bình thường
    assert len(history(client)["items"]) == 1


def test_model_gets_last_6_pairs_old_to_new(client, llm):
    for n in range(8):
        chat(client, f"cau {n}")
    chat(client, "bac xiu")
    sent = llm.calls[-1]
    assert len(sent) == RECENT_PAIRS
    assert [h["user"] for h in sent] == [f"cau {n}" for n in range(2, 8)]
    assert set(sent[0]) <= {"user", "assistant", "tools", "tool_result"}  # không gửi id/uid/status


def test_ai_down_not_saved_and_retry_works(menu, store):
    class Flaky(FakeLLM):
        down = True

        def intent(self, history, message):
            if self.down:
                raise ConnectionError
            return super().intent(history, message)

    llm = Flaky()
    deps = Deps(menu=menu, llm=llm, verify_uid=fake_verify, history=store)
    with TestClient(create_app(deps)) as c:
        first = chat(c, "bac xiu", request_id="req-retry-0001").json()
        assert first["status"] == "handoff" and first["id"] is None
        assert history(c)["items"] == []
        llm.down = False
        again = chat(c, "bac xiu", request_id="req-retry-0001").json()
        assert again["status"] == "reply" and again["id"]


def _data(request_id, text="x"):
    return {"user": text, "assistant": "a", "status": "reply", "request_id": request_id,
            "created_at": "2026-12-09T00:00:00+00:00"}


def test_interleaved_turns_same_uid_both_saved():
    """2 tab cùng tài khoản: cả hai đọc hồ sơ rồi mới ghi → lượt sau thử lại, không mất."""
    from app.history import SAVED, new_turn_id

    h = MemoryHistory()
    a, b = h.begin("u", "req-aaaaaaaa"), h.begin("u", "req-bbbbbbbb")
    assert h.save("u", a, new_turn_id("req-aaaaaaaa"), _data("req-aaaaaaaa")) == SAVED
    assert h.save("u", b, new_turn_id("req-bbbbbbbb"), _data("req-bbbbbbbb")) == SAVED
    assert len(h.page("u", 10, None)[0]) == 2


def test_stale_after_clear_direct():
    from app.history import STALE, new_turn_id

    h = MemoryHistory()
    h.save("u", h.begin("u", "req-first-01"), new_turn_id("req-first-01"), _data("req-first-01"))
    late = h.begin("u", "req-late-001")
    h.clear("u")
    assert h.save("u", late, new_turn_id("req-late-001"), _data("req-late-001")) == STALE
    assert h.page("u", 10, None) == ([], None)
