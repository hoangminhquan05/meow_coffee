"""Proxy token chạy trong notebook Kaggle (kaggle/proxy.py) — thử với Ollama giả."""

import asyncio
import importlib.util
from pathlib import Path

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

_spec = importlib.util.spec_from_file_location(
    "kaggle_proxy", Path(__file__).resolve().parents[1] / "kaggle" / "proxy.py"
)
proxy = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(proxy)

TOKEN = "x" * 43
AUTH = {"Authorization": f"Bearer {TOKEN}"}
CALLS = web.AppKey("calls", list)


def _fake_ollama() -> web.Application:
    calls = []

    async def version(request):
        calls.append(request.path)
        return web.json_response({"version": "fake"})

    async def generate(request):
        calls.append(request.path)
        body = await request.json()
        resp = web.StreamResponse(headers={"Content-Type": "application/x-ndjson"})
        await resp.prepare(request)
        for part in ("Xin ", "chào"):  # giả lập stream từng mảnh
            await resp.write(f'{{"response": "{part}", "model": "{body["model"]}"}}\n'.encode())
        await resp.write_eof()
        return resp

    async def pull(request):
        calls.append(request.path)
        return web.json_response({"status": "pulled"})

    app = web.Application()
    app[CALLS] = calls
    app.router.add_get("/api/version", version)
    app.router.add_post("/api/generate", generate)
    app.router.add_post("/api/pull", pull)
    return app


def run(scenario):
    """Dựng Ollama giả + proxy rồi chạy kịch bản (async) với client tới proxy."""

    async def main():
        upstream_app = _fake_ollama()
        async with TestServer(upstream_app) as upstream:
            proxy.UPSTREAM = str(upstream.make_url("")).rstrip("/")
            async with TestClient(TestServer(proxy.make_app(TOKEN))) as client:
                return await scenario(client, upstream_app[CALLS])

    return asyncio.run(main())


def test_missing_or_wrong_token_is_401_and_never_reaches_ollama():
    async def scenario(client, calls):
        no = await client.get("/api/version")
        wrong = await client.get("/api/version", headers={"Authorization": "Bearer nope"})
        bare = await client.get("/api/version", headers={"Authorization": TOKEN})
        return no.status, wrong.status, bare.status, list(calls)

    assert run(scenario) == (401, 401, 401, [])


def test_valid_token_forwards():
    async def scenario(client, calls):
        r = await client.get("/api/version", headers=AUTH)
        return r.status, await r.json(), list(calls)

    assert run(scenario) == (200, {"version": "fake"}, ["/api/version"])


def test_streams_generate_response():
    async def scenario(client, calls):
        r = await client.post("/api/generate", headers=AUTH, json={"model": "m", "prompt": "hi"})
        return r.status, await r.text()

    status, text = run(scenario)
    assert status == 200
    assert text.splitlines() == [
        '{"response": "Xin ", "model": "m"}',
        '{"response": "chào", "model": "m"}',
    ]


@pytest.mark.parametrize("method, path", [("POST", "/api/pull"), ("DELETE", "/api/delete"),
                                          ("POST", "/api/create"), ("GET", "/")])
def test_blocked_paths_even_with_token(method, path):
    async def scenario(client, calls):
        r = await client.request(method, path, headers=AUTH)
        return r.status, list(calls)

    assert run(scenario) == (404, [])


def test_body_too_large_rejected():
    async def scenario(client, calls):
        big = "a" * (proxy.MAX_BODY + 1)
        r = await client.post("/api/generate", headers=AUTH, data=big)
        return r.status, list(calls)

    assert run(scenario) == (413, [])


def test_short_token_refused():
    with pytest.raises(ValueError):
        proxy.make_app("short")
