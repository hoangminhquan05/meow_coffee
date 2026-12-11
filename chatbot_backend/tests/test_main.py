"""API /assistant/chat với menu chụp sẵn + FakeLLM + xác thực giả (không đụng Firebase thật)."""

import uuid

import pytest
from fastapi.testclient import TestClient

from app import answers
from app.history import MemoryHistory
from fake_llm import FakeLLM
from app.main import Deps, create_app
from app.menu import Menu

TOKENS = {"token-A": "uid-A", "token-B": "uid-B"}


def fake_verify(token: str) -> str:
    if token not in TOKENS:
        raise ValueError("bad token")
    return TOKENS[token]


@pytest.fixture
def make_client(menu):
    def make(llm=None, menu_=None):
        deps = Deps(menu=menu_ or menu, llm=llm or FakeLLM(), verify_uid=fake_verify,
                    history=MemoryHistory())
        return TestClient(create_app(deps))

    return make


@pytest.fixture
def client(make_client):
    with make_client() as c:
        yield c


def chat(client, message, token="token-A", request_id=None, **extra):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return client.post("/assistant/chat", headers=headers, json={
        "message": message, "request_id": request_id or uuid.uuid4().hex, **extra})


def test_health(client):
    assert client.get("/health").json() == {"ok": True, "menu_ready": True}


def test_no_token_401(client):
    assert chat(client, "bac xiu", token=None).status_code == 401


def test_bad_token_401(client):
    assert chat(client, "bac xiu", token="forged").status_code == 401


def test_uid_in_body_rejected_422(client):
    assert chat(client, "bac xiu", uid="uid-B").status_code == 422


@pytest.mark.parametrize("message", ["", "   ", "x" * 301])
def test_bad_message_422(client, message):
    assert chat(client, message).status_code == 422


def test_price(client):
    r = chat(client, "Cà phê sữa size M bao nhiêu?")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "reply"
    assert body["text"] == "Dạ, Cà phê sữa size M giá 22.000đ ạ."
    assert body["created_at"]


def test_no_diacritics(client):
    assert "Bạc Xỉu có giá" in chat(client, "bac xiu bao nhieu").json()["text"]


def test_missing_size(client):
    assert "không có size L" in chat(client, "trà gừng mật ong size L").json()["text"]


def test_ambiguous(client):
    assert chat(client, "matcha").json()["status"] == "clarify"


def test_unavailable(client):
    assert chat(client, "trà vải còn không?").json()["text"] == "Dạ, Trà vải hiện đang tạm hết ạ."


def test_empty_ingredients_handoff(client):
    assert chat(client, "trà lựu đỏ có gì trong đó?").json()["status"] == "handoff"


def test_allergy_handoff(client):
    assert chat(client, "mình dị ứng sữa uống bạc xỉu được không?").json()["status"] == "handoff"


def test_price_change_seen_immediately(client, menu, products):
    """Giả lập admin đổi giá → listener on_snapshot gửi menu mới → câu sau thấy giá mới."""
    for p in products:
        if p["name"] == "Cà phê sữa":
            p["price"]["M"] = 24000
    menu.set_products(products)
    assert "24.000đ" in chat(client, "cà phê sữa size M").json()["text"]


def test_llm_down_handoff(make_client):
    class Down:
        def intent(self, history, message):
            raise TimeoutError

    with make_client(llm=Down()) as c:
        body = chat(c, "bac xiu").json()
    assert body == {**body, "status": "handoff", "text": answers.AI_DOWN}


def test_menu_not_ready_503(make_client):
    with make_client(menu_=Menu()) as c:
        assert chat(c, "bac xiu").status_code == 503


@pytest.mark.parametrize("message", ["hi shop", "cảm ơn nha", "tạm biệt"])
def test_greet(client, message):
    assert chat(client, message).json()["text"] == answers.GREET
