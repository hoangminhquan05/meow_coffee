"""FastAPI: chat với trợ lý AI + lịch sử chat theo tài khoản.

    POST   /assistant/chat                       hỏi 1 câu (chống trùng theo request_id)
    GET    /assistant/history?limit=&cursor=     xem lịch sử, mới → cũ
    DELETE /assistant/history                    xóa toàn bộ lịch sử của chính mình

uid luôn lấy từ Firebase ID token, không nhận uid từ client. Chạy:
    . .\\scripts\\env.ps1
    .venv\\Scripts\\uvicorn.exe app.main:create_app --factory --host 127.0.0.1 --port 8000
Mặc định gọi model thật trên Kaggle (cần notebook đang chạy); $env:USE_MOCK_LLM='1' để dùng MockLLM.
"""

import logging
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

from fastapi import FastAPI, Header, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware

from . import answers, history
from .menu import Menu
from .schemas import ChatRequest, HistoryPage, Turn, checked

log = logging.getLogger("chatbot")
READY_TIMEOUT = 20  # giây chờ listener nạp menu khi khởi động


@dataclass
class Deps:
    menu: Menu
    llm: object  # có .intent(history, message) -> Intent
    verify_uid: Callable[[str], str]
    history: object  # FirestoreHistory | MemoryHistory
    on_startup: Callable[[], None] = lambda: None
    on_shutdown: Callable[[], None] = lambda: None


def _production_deps() -> Deps:
    from . import config, firebase
    from .llm import MockLLM, OllamaLLM
    from .llm_endpoint import EndpointFile
    from .menu import watch

    # Log của chatbot (không bao giờ ghi nội dung câu hỏi hay token)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s:     %(name)s %(message)s")
    cfg = config.load()
    firebase.init(cfg)
    menu = Menu()
    llm = MockLLM() if cfg.use_mock_llm else OllamaLLM(EndpointFile(cfg.llm_file))
    watches: list = []

    def start():
        watches.extend(watch(menu, firebase))
        if not menu.wait_ready(READY_TIMEOUT):
            log.warning("Chưa nạp xong menu sau %ss — /assistant/chat trả 503 tới khi xong",
                        READY_TIMEOUT)
        log.info("Model: %s", "MOCK" if cfg.use_mock_llm else "Kaggle (OllamaLLM)")

    def stop():
        for w in watches:
            w.unsubscribe()

    return Deps(menu=menu, llm=llm, verify_uid=firebase.verify_uid,
                history=history.FirestoreHistory(firebase), on_startup=start, on_shutdown=stop)


def _turn(item: dict) -> Turn:
    return Turn(status=item["status"], text=item["assistant"],
                created_at=item["created_at"], id=item["id"])


def create_app(deps: Deps | None = None) -> FastAPI:
    deps = deps or _production_deps()

    @asynccontextmanager
    async def lifespan(_app):
        deps.on_startup()
        yield
        deps.on_shutdown()

    app = FastAPI(title="Meow Coffee assistant", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"http://(localhost|127\.0\.0\.1):\d+",  # Flutter web khi dev
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

    def uid_from(authorization: str | None) -> str:
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(401, "Thiếu Firebase ID token")
        try:
            return deps.verify_uid(authorization[7:].strip())
        except Exception as e:  # token sai/hết hạn/khác project
            log.info("Token bị từ chối: %s", type(e).__name__)
            raise HTTPException(401, "Token không hợp lệ") from None

    @app.get("/health")
    def health():
        return {"ok": True, "menu_ready": deps.menu.ready}

    @app.post("/assistant/chat", response_model=Turn)
    def chat(body: ChatRequest, authorization: str | None = Header(None)) -> Turn:
        uid = uid_from(authorization)
        if not deps.menu.ready:
            raise HTTPException(503, "Đang nạp menu, thử lại sau vài giây")

        # 1) đọc generation + cặp cũ cùng request_id + 6 cặp gần nhất (trước khi gọi model)
        start = deps.history.begin(uid, body.request_id)
        if start.existing:  # app gửi lại (mạng chập chờn) → trả cặp cũ, không ghi thêm
            return _turn(start.existing)
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")

        # 2) Lần gọi A → Intent; lỗi/timeout → không đoán, không lưu (gửi lại được)
        started = time.perf_counter()
        recent = [{"user": t["user"], "assistant": t["assistant"]} for t in start.recent]
        try:
            intent = checked(deps.llm.intent(recent, body.message))
        except Exception as e:
            log.warning("Lần gọi A lỗi: %s", type(e).__name__)
            return Turn(status="handoff", text=answers.AI_DOWN, created_at=now)

        # 3) câu trả lời từ dữ liệu thật
        status, text = answers.answer(intent, deps.menu)

        # 4) lưu bằng transaction: bỏ nếu lịch sử vừa bị xóa trong lúc chờ model
        turn_id = history.new_turn_id(body.request_id)
        data = {"user": body.message, "assistant": text, "status": status,
                "request_id": body.request_id, "created_at": now}
        saved = deps.history.save(uid, start, turn_id, data)
        log.info("chat action=%s status=%s save=%s %.0fms", intent.action, status,
                 saved if isinstance(saved, str) else "dup",
                 (time.perf_counter() - started) * 1000)
        if isinstance(saved, dict):  # 2 request cùng request_id chạy song song
            return _turn(saved)
        return Turn(status=status, text=text, created_at=now,
                    id=turn_id if saved == history.SAVED else None)

    @app.get("/assistant/history", response_model=HistoryPage)
    def get_history(authorization: str | None = Header(None),
                    limit: int = Query(20, ge=1, le=history.MAX_PAGE),
                    cursor: str | None = Query(None, pattern=history.TURN_ID.pattern)):
        uid = uid_from(authorization)
        items, next_cursor = deps.history.page(uid, limit, cursor)
        return HistoryPage(items=items, next_cursor=next_cursor)

    @app.delete("/assistant/history", status_code=204)
    def delete_history(authorization: str | None = Header(None)):
        uid = uid_from(authorization)
        deps.history.clear(uid)  # lỗi giữa chừng → 500; gọi lại là xóa tiếp
        return Response(status_code=204)

    return app
