"""Listener on_snapshot (Firestore giả) và OllamaLLM (HTTP giả) — không mạng, không Firebase."""

import json

import httpx
import pytest
from pydantic import ValidationError

from app.llm import OllamaLLM
from app.llm_endpoint import EndpointFile
from app.menu import Menu, watch


class FakeDoc:
    def __init__(self, id_, data, exists=True):
        self.id, self._data, self.exists = id_, data, exists

    def to_dict(self):
        return dict(self._data) if self.exists else None


class FakeRef:
    """Giống CollectionReference/DocumentReference: chỉ có on_snapshot."""

    def __init__(self):
        self.callback = None
        self.unsubscribed = False

    def on_snapshot(self, callback):
        self.callback = callback
        return self

    def unsubscribe(self):
        self.unsubscribed = True

    def push(self, docs):
        self.callback(docs, [], None)


class FakeFirebase:
    def __init__(self):
        self.products_ref, self.shop_ref = FakeRef(), FakeRef()

    def products(self):
        return self.products_ref

    def shop_settings(self):
        return self.shop_ref


def test_watch_groups_fruit_tea_until_the_category_exists():
    """Firestore chưa tách danh mục → bot tự xếp; tách rồi → theo đúng Firestore."""
    fb, menu = FakeFirebase(), Menu()
    watch(menu, fb)
    peach, artichoke = {"name": "Trà đào", "category": "Trà", "ingredients": ["Đào"]}, {"name": "Trà Atiso", "category": "Trà", "ingredients": ["Hoa Atiso", "chanh"]}
    fb.products_ref.push([FakeDoc("1", peach), FakeDoc("2", artichoke)])
    assert [p["category"] for p in menu.products()] == ["Trà trái cây", "Trà"]
    fb.products_ref.push([FakeDoc("1", peach), FakeDoc("2", {**artichoke, "category": "Trà trái cây"})])
    assert [p["category"] for p in menu.products()] == ["Trà", "Trà trái cây"]


def test_watch_updates_menu():
    fb, menu = FakeFirebase(), Menu()
    watches = watch(menu, fb)
    assert not menu.ready

    fb.products_ref.push([FakeDoc("p1", {"name": "Bạc Xỉu", "price": {"M": 30000}})])
    fb.shop_ref.push([FakeDoc("shop", {"phone": "0900"})])
    assert menu.ready
    assert menu.products() == [{"id": "p1", "name": "Bạc Xỉu", "price": {"M": 30000}}]
    assert menu.shop() == {"phone": "0900"}

    fb.products_ref.push([FakeDoc("p1", {"name": "Bạc Xỉu", "price": {"M": 32000}})])
    assert menu.products()[0]["price"]["M"] == 32000  # admin đổi giá → thấy ngay

    fb.shop_ref.push([FakeDoc("shop", {}, exists=False)])
    assert menu.shop() == {}

    for w in watches:
        w.unsubscribe()
    assert fb.products_ref.unsubscribed and fb.shop_ref.unsubscribed


TOKEN = "t" * 43


@pytest.fixture
def endpoints(tmp_path):
    path = tmp_path / "kaggle_llm.json"
    path.write_text(json.dumps({"url": "https://abc.trycloudflare.com", "token": TOKEN,
                                "model": "qwen3:4b"}), encoding="utf-8")
    return EndpointFile(path)


def ollama(endpoints, content, seen):
    def handler(request: httpx.Request):
        seen.append(request)
        return httpx.Response(200, json={"message": {"role": "assistant", "content": content}})

    return OllamaLLM(endpoints, client=httpx.Client(transport=httpx.MockTransport(handler)))


def test_ollama_request_and_parse(endpoints):
    seen = []
    llm = ollama(endpoints, '{"action":"search_menu","query":"bạc xỉu","field":"price"}', seen)
    intent = llm.intent([], "bạc xỉu bao nhiêu")
    assert intent.action == "search_menu" and intent.query == "bạc xỉu"

    req = seen[0]
    assert str(req.url) == "https://abc.trycloudflare.com/api/chat"
    assert req.headers["Authorization"] == f"Bearer {TOKEN}"
    body = json.loads(req.content)
    assert body["model"] == "qwen3:4b"
    assert body["format"] == "json" and body["options"]["temperature"] == 0
    assert "bạc xỉu bao nhiêu" in body["messages"][-1]["content"]


def test_ollama_local_no_token_and_timeout():
    """LLM_MODE=local: gọi Ollama trên máy này, không header Authorization, dùng LLM_TIMEOUT."""
    from app.llm_endpoint import LocalEndpoint

    seen = []

    def handler(request: httpx.Request):
        seen.append(request)
        return httpx.Response(200, json={"message": {"role": "assistant",
                                                     "content": '{"action":"greet"}'}})

    llm = OllamaLLM(LocalEndpoint("http://127.0.0.1:11434", "meow-intent"), timeout=30,
                    client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert llm.intent([], "chào shop").action == "greet"
    req = seen[0]
    assert str(req.url) == "http://127.0.0.1:11434/api/chat"
    assert "Authorization" not in req.headers
    assert json.loads(req.content)["model"] == "meow-intent"
    assert req.extensions["timeout"]["read"] == 30


def test_ollama_bad_json_raises(endpoints):
    with pytest.raises(ValidationError):
        ollama(endpoints, '{"action":"order_now"}', []).intent([], "x")
