"""Proxy chạy TRONG notebook Kaggle, đứng trước Ollama.

cloudflared -> proxy (127.0.0.1:8080) -> Ollama (127.0.0.1:11434)

- Bắt buộc header `Authorization: Bearer <PROXY_TOKEN>` (so sánh hằng thời gian).
- Chỉ cho đúng vài đường dẫn cần cho chatbot; chặn /api/pull, /api/delete, /api/create...
- Giới hạn kích thước body; trả stream nguyên vẹn từ Ollama.
- Log mỗi request: giờ, method, path, status, thời gian — KHÔNG log body hay token.

Biến môi trường: PROXY_TOKEN (bắt buộc), PROXY_UPSTREAM, PROXY_HOST, PROXY_PORT.
Notebook ghi đè file này bằng %%writefile; bản trong repo là nguồn gốc (có test).
"""

import hmac
import logging
import os
import time

from aiohttp import ClientSession, ClientTimeout, web

UPSTREAM = os.environ.get("PROXY_UPSTREAM", "http://127.0.0.1:11434").rstrip("/")
ALLOWED = {
    ("GET", "/api/version"),
    ("GET", "/api/tags"),
    ("GET", "/api/ps"),
    ("POST", "/api/generate"),
    ("POST", "/api/chat"),
}
MAX_BODY = 256 * 1024
MIN_TOKEN_LEN = 20

log = logging.getLogger("proxy")
TOKEN_KEY = web.AppKey("token", str)
SESSION_KEY = web.AppKey("session", ClientSession)


def _authorized(request: web.Request, token: str) -> bool:
    got = request.headers.get("Authorization", "")
    return hmac.compare_digest(got.encode(), f"Bearer {token}".encode())


async def _forward(request: web.Request) -> web.StreamResponse:
    token = request.app[TOKEN_KEY]
    key = (request.method, request.path)
    if key not in ALLOWED:
        return web.json_response({"error": "not allowed"}, status=404)
    if not _authorized(request, token):
        return web.json_response({"error": "unauthorized"}, status=401)

    body = await request.read() if request.method == "POST" else None
    session = request.app[SESSION_KEY]
    async with session.request(
        request.method,
        UPSTREAM + request.path,
        data=body,
        headers={"Content-Type": "application/json"},
    ) as up:
        resp = web.StreamResponse(
            status=up.status,
            headers={"Content-Type": up.headers.get("Content-Type", "application/json")},
        )
        await resp.prepare(request)
        async for chunk in up.content.iter_any():
            await resp.write(chunk)
        await resp.write_eof()
        return resp


@web.middleware
async def _access_log(request: web.Request, handler):
    start = time.perf_counter()
    status = 500
    try:
        resp = await handler(request)
        status = resp.status
        return resp
    except web.HTTPException as e:
        status = e.status
        raise
    finally:
        ms = (time.perf_counter() - start) * 1000
        log.info("%s %s -> %s (%.0f ms)", request.method, request.path, status, ms)


def make_app(token: str) -> web.Application:
    if len(token) < MIN_TOKEN_LEN:
        raise ValueError(f"PROXY_TOKEN phải dài ít nhất {MIN_TOKEN_LEN} ký tự")
    app = web.Application(client_max_size=MAX_BODY, middlewares=[_access_log])
    app[TOKEN_KEY] = token

    async def _session_ctx(app: web.Application):
        # sock_read dài vì model có thể mất vài chục giây cho lượt đầu (nạp model).
        app[SESSION_KEY] = ClientSession(timeout=ClientTimeout(total=None, sock_read=300))
        yield
        await app[SESSION_KEY].close()

    app.cleanup_ctx.append(_session_ctx)
    app.router.add_route("*", "/{tail:.*}", _forward)
    return app


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    web.run_app(
        make_app(os.environ["PROXY_TOKEN"]),
        host=os.environ.get("PROXY_HOST", "127.0.0.1"),
        port=int(os.environ.get("PROXY_PORT", "8080")),
        access_log=None,
        print=None,
    )


if __name__ == "__main__":
    main()
