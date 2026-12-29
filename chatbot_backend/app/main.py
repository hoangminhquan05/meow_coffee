"""FastAPI: chat với trợ lý AI + lịch sử chat theo tài khoản.

    POST   /assistant/chat                       hỏi 1 câu (chống trùng theo request_id)
    POST   /assistant/weather                    nhiệt độ chỗ khách chọn (thanh vị trí của app)
    GET    /assistant/history?limit=&cursor=     xem lịch sử, mới → cũ
    DELETE /assistant/history                    xóa toàn bộ lịch sử của chính mình

uid luôn lấy từ Firebase ID token, không nhận uid từ client.

Cách D (11/12/2026): model chọn công cụ (app/tools.py), code chạy công cụ trên dữ liệu thật.
Câu nhắc dị ứng / caffeine / bệnh / thai kỳ / sức khỏe (app/safety.py) → luôn mời chat với nhân viên, không gợi ý món;
phần hỏi về một món ("trà đào có những gì") model vẫn tra và trả lời (safety.with_staff). Chỉ tính đúng câu đó: câu sau trả lời như thường, model chỉ được biết món khách vừa nhắc (safety.for_model).
Câu chỉ chọn số thứ tự sau thẻ gợi ý ("số 2", app/ordinals.py) → code lấy đúng món, không gọi model.
Model chép "rẻ hơn" của lượt trước cho câu hỏi mới (app/compare.py) → gọi lại model một lần, không kèm lịch sử.
Gợi ý món: công cụ `goi_y` → 1 tab thẻ món (Dành cho bạn HOẶC Bán chạy). Nếu app chưa gửi `location` hay
`location_skipped` → trả `ask_location` + `pending_id` (không lưu lịch sử); app gửi lại câu hỏi với
request_id MỚI + pending_id → dùng lại lời gọi công cụ đã có, không gọi model lần 2. Tọa độ không lưu, không log.

Chạy:
    . .\\scripts\\env.ps1
    .venv\\Scripts\\uvicorn.exe app.main:create_app --factory --host 127.0.0.1 --port 8000
Luôn gọi model thật; nơi chạy chọn bằng LLM_MODE=kaggle|local|api trong .env (xem config.py).
LLM_MODE=api: khuôn công cụ riêng (api_contract.py), tắt hết LAYERS và ordinals.pick; lưới an toàn vẫn chạy (rules_for).
Không có model giả khi chạy. Nơi đã chọn không trả lời → báo lỗi AI, không tự chuyển nơi khác.
"""

import hashlib
import logging
import secrets
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from typing import Callable

from fastapi import FastAPI, Header, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware

from . import answers, catalog, compare, delivery, handoff_echo, history, no_info, ordinals, recommend, safety, said, tools, unclear, writer
from .llm import Decision
from .menu import Menu
from .pending import PendingIntents
from .schemas import ChatRequest, HistoryPage, Location, Turn, WeatherNow

log = logging.getLogger("chatbot")
READY_TIMEOUT = 20  # giây chờ listener nạp menu khi khởi động
ASK_LOCATION = "Dạ, mình xem thời tiết chỗ bạn để gợi ý món hợp hơn nhé?"
SOURCE_TIMEOUT = 5  # giây chờ tối đa CẢ BA nguồn (thời tiết, đơn của khách, món bán chạy); quá → bỏ yếu tố chưa xong
# Các lớp luật tắt thử được bằng Deps.off (scripts/tat_lop.py) → việc bị tắt. Tắt một lớp KHÔNG đổi cách các lớp khác quyết định;
# lớp chạy sau chỉ khác đi vì nhận lời gọi khác. Không tắt được ở đây: lưới an toàn, ordinals.pick, và phần chỉ đọc menu / trạng
# thái chứ không đọc chữ của khách (unclear.which: hai món trùng tên; only_question: bỏ câu hỏi lại khỏi lịch sử; món lạ → goi_y).
LAYERS = {
    "no_info": "nhận ra câu hỏi chưa có dữ liệu (wifi, chỗ đậu xe…) và hỏi giờ mở cửa",
    "unclear": "hỏi lại câu chưa rõ, ghép câu trả lời với câu hỏi lại, thôi hỏi khi vẫn chưa rõ",
    "other_part": "cắt chữ sức khỏe khỏi câu trước khi đưa cho model",
    "for_model": "rút gọn lượt sức khỏe trong lịch sử đưa cho model",
    "compare": "model so với món trước mà khách không so sánh → gọi lại model",
    "handoff_echo": "model chép việc chuyển nhân viên của lượt trước → gọi lại model",
    "keep_said_price": "câu so sánh: bỏ mức giá khách không nói trong câu này",
    "fix_middle": "\"cái giữa\" → món ở giữa các thẻ",
    "said": "thêm điều kiện khách nói mà model bỏ sót, giữ điều kiện lượt trước, không lặp món đã gợi ý",
}
_POOL = ThreadPoolExecutor(max_workers=16, thread_name_prefix="recommend")


def rules_for(mode: str) -> dict:
    """Phần đọc câu khách theo nơi chạy model. Model qua API đọc thẳng câu khách và lịch sử, không cần luật sửa hộ v2."""
    return {"off": frozenset(LAYERS), "pick": lambda *_: (None, None)} if mode == "api" else {}


@dataclass
class Deps:
    menu: Menu
    llm: object  # ToolLLM | ApiLLM: có .decide(history, message) -> llm.Decision; .write(message, facts) -> str (không bắt buộc)
    verify_uid: Callable[[str], str]
    history: object  # FirestoreHistory | MemoryHistory
    on_startup: Callable[[], None] = lambda: None
    on_shutdown: Callable[[], None] = lambda: None
    # ---- gợi ý món (giai đoạn 2); None = bỏ yếu tố đó ----
    weather: object | None = None  # WeatherClient (.get(lat, lng)); None khi chưa có OWM_API_KEY
    purchases: object | None = None  # PurchaseHistory (.counts(uid))
    popular: object | None = None  # PopularItems (.counts())
    thresholds: recommend.Thresholds = recommend.Thresholds()
    # ---- phí giao về địa chỉ đã lưu; None = chỉ tính theo số km khách nói ----
    addresses: Callable[[str], list[dict]] | None = None  # firebase.customer_addresses(uid)
    distance: Callable[[tuple, tuple], tuple[float, bool]] | None = None  # delivery.RoadDistance
    pending: PendingIntents = field(default_factory=PendingIntents)
    # lưới an toàn: câu khách → ly_do chuyển nhân viên | None. Chỉ tắt (lambda m: None) khi chấm riêng model.
    guard: Callable[[str], str | None] = safety.check
    # câu chỉ chọn số thứ tự → (tên món | None, câu hỏi lại | None). Tắt (lambda *_: (None, None)) khi chấm riêng model.
    pick: Callable[[str, list, list], tuple] = ordinals.pick
    # câu không có từ so sánh mà model gửi so_voi_truoc, hoặc model chuyển nhân viên theo lượt chuyển nhân viên cũ
    # (handoff_echo.py) → gọi lại model một lần không kèm lịch sử; hỏi lại câu chưa rõ (unclear.py), câu chưa có dữ liệu (no_info.py).
    # Tắt (False) khi chấm riêng model và khi dựng dữ liệu train.
    recheck: bool = True
    # Lần gọi 2: model viết câu từ dữ kiện (writer.py). App chạy thật TẮT (28/12/2026): v2 viết giá trong mọi câu gợi ý, code không
    # bắt hết được giá sai trong câu tự do. Mọi con số giá khách thấy là của backend (câu mẫu + thẻ món). V4 viết không có giá thì bật lại.
    model_writes: bool = True
    off: frozenset = frozenset()  # tên lớp trong LAYERS đang tắt: để trống với v2 (chỉ tắt khi đo), tắt hết với API (rules_for)
    debug_log: object | None = None  # debug_log.DebugLog khi CHAT_DEBUG_LOG=1; None = không ghi gì

    def __post_init__(self):
        if wrong := self.off - LAYERS.keys():  # gõ sai tên thì không tắt gì cả mà vẫn ra số đo
            raise ValueError(f"không có lớp {sorted(wrong)}")


def _production_deps() -> Deps:
    from . import config, firebase
    from .api_llm import ApiLLM
    from .debug_log import DebugLog
    from .llm import ToolLLM
    from .llm_endpoint import describe, source
    from .menu import watch
    from .popular import PopularItems
    from .purchases import PurchaseHistory
    from .weather import WeatherClient

    # Log của chatbot (không bao giờ ghi nội dung câu hỏi hay token). Nội dung chỉ có trong nhật ký thử nghiệm,
    # mặc định tắt (CHAT_DEBUG_LOG, xem debug_log.py).
    logging.basicConfig(level=logging.INFO, format="%(levelname)s:     %(name)s %(message)s")
    cfg = config.load()
    firebase.init(cfg)
    menu = Menu()
    m = cfg.llm
    llm = (ApiLLM(m.api_url, m.api_model, m.api_key_file, menu.products, timeout=m.timeout) if m.mode == "api"
           else ToolLLM(source(m), timeout=m.timeout))
    watches: list = []
    w = cfg.weather
    weather = WeatherClient(w.api_key, cache_seconds=w.cache_seconds) if w.api_key else None
    popular = PopularItems(firebase.orders_since, cache_seconds=cfg.popular_cache_seconds)
    debug = DebugLog() if cfg.chat_debug_log else None

    def start():
        watches.extend(watch(menu, firebase))
        _POOL.submit(popular.counts)  # nạp sẵn món bán chạy → câu gợi ý đầu tiên không phải chờ
        log.info("Thời tiết: %s", "OpenWeatherMap" if weather else "TẮT (chưa có OWM_API_KEY trong .env)")
        if not menu.wait_ready(READY_TIMEOUT):
            log.warning("Chưa nạp xong menu sau %ss — /assistant/chat trả 503 tới khi xong",
                        READY_TIMEOUT)
        log.info("Model: %s", describe(cfg.llm))
        if debug:
            log.warning("Nhật ký thử nghiệm ĐANG BẬT, có ghi câu khách: %s", debug.path)

    def stop():
        for w in watches:
            w.unsubscribe()

    return Deps(menu=menu, llm=llm, verify_uid=firebase.verify_uid,
                history=history.FirestoreHistory(firebase), on_startup=start, on_shutdown=stop, model_writes=False,
                weather=weather, purchases=PurchaseHistory(firebase.customer_orders), popular=popular,
                thresholds=recommend.Thresholds(cold_min=w.cold_min, hot_max=w.hot_max), debug_log=debug,
                addresses=firebase.customer_addresses, distance=delivery.RoadDistance(), **rules_for(m.mode))


def _turn(item: dict) -> Turn:
    return Turn(status=item["status"], text=item["assistant"], created_at=item["created_at"],
                id=item["id"], **_cards(item))


def _cards(data: dict) -> dict:
    """tabs + default_tab + based_on chỉ có ở lượt gợi ý; lượt khác không gửi các trường này (giữ y hệt giai đoạn 1)."""
    return {k: data[k] for k in ("tabs", "default_tab", "based_on") if data.get(k) is not None}


def _previous(recent: list[dict]) -> dict | None:
    """Ràng buộc của lượt gợi ý gần nhất trong ngữ cảnh (cho "rẻ hơn chút")."""
    for turn in reversed(recent):  # recent: cũ → mới
        if (turn.get("status") == "recommend" or turn.get("tabs")) and isinstance(turn.get("constraints"), dict):  # có thẻ món mà handoff: gợi ý kèm mời nhân viên
            return turn["constraints"]
    return None


def _asked(recent: list[dict]) -> dict | None:
    """Ràng buộc của lần xin gợi ý gần nhất, kể cả lần quán không có món (cho "bỏ điều kiện nóng", "món khác")."""
    return next((t["constraints"] for t in reversed(recent) if isinstance(t.get("constraints"), dict)), None)


def _read(times: dict[str, float], name: str, fn, *args):
    """Đọc một nguồn ở luồng khác, ghi số giây (tính cả lúc chờ luồng) vào `times` để lần sau biết nguồn nào chậm."""
    started = time.perf_counter()

    def run():
        try:
            return fn(*args)
        finally:
            times[name] = time.perf_counter() - started
            if times[name] > SOURCE_TIMEOUT:
                log.warning("%s đọc xong sau %.1fs, đã bỏ", name, times[name])

    return _POOL.submit(run)


def _result(future, default, name: str, deadline: float):
    if future is None:
        return default
    try:
        return future.result(timeout=max(0.0, deadline - time.perf_counter()))
    except Exception as e:  # noqa: BLE001 — thiếu 1 yếu tố vẫn gợi ý được
        log.warning("bỏ %s (%s)", name, type(e).__name__)
        return default


def create_app(deps: Deps | None = None) -> FastAPI:
    deps = deps or _production_deps()
    log_key = secrets.token_bytes(16)  # mã khách trong nhật ký: đổi mỗi lần khởi động, không suy ngược ra uid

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

    # exclude_unset: trường giai đoạn 2 (tabs, pending_id…) chỉ xuất hiện khi có → app cũ không đổi
    @app.post("/assistant/chat", response_model=Turn, response_model_exclude_unset=True)
    def chat(body: ChatRequest, authorization: str | None = Header(None)) -> Turn:
        uid = uid_from(authorization)
        if not deps.menu.ready:
            raise HTTPException(503, "Đang nạp menu, thử lại sau vài giây")

        # 1) đọc generation + cặp cũ cùng request_id + 6 cặp gần nhất (trước khi gọi model)
        start = deps.history.begin(uid, body.request_id)
        if start.existing:  # app gửi lại (mạng chập chờn) → trả cặp cũ, không ghi thêm
            return _turn(start.existing)
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")

        # 2) Lần gọi 1 → công cụ model chọn (hoặc câu model tự trả lời). Lỗi mạng / quá giờ → AI_DOWN,
        #    không lưu (gửi lại được). Gọi công cụ sai khuôn → hỏi lại khách (không phải "AI tạm nghỉ").
        #    Gửi lại sau ask_location (pending_id hợp lệ) → dùng quyết định đã có, không gọi model lần 2.
        #    Trúng lưới an toàn → vẫn gọi model để trả lời phần hỏi về món, rồi luôn kèm chuyển nhân viên (cả khi model tắt).
        started = time.perf_counter()
        raw: list[tuple] = []  # nhật ký: mỗi lần gọi model (số lượt cũ gửi kèm, câu đưa vào, Decision thật | None, lỗi)
        layers: list[tuple] = []  # nhật ký: (lớp luật có tác dụng, Decision sau lớp đó | None nếu lớp đổi đầu vào / hỏi lại)

        def on(layer: str) -> bool:
            return deps.recheck and layer not in deps.off

        reason = by_guard = deps.guard(body.message)  # reason có thể do model đặt ở dưới; nhật ký chỉ ghi phần lưới bắt
        products = deps.menu.products()
        # Lượt trước vừa hỏi lại → ghép câu này với câu cũ (unclear.py). message: câu đưa cho model, đã rõ nghĩa.
        asked = unclear.asked(start.recent) if on("unclear") else None
        unknown = no_info.topics(body.message) if on("no_info") and not reason else []  # wifi, chỗ đậu xe…: chưa có dữ liệu, không để model đoán
        both = unclear.co_chua(body.message, products) if on("unclear") and not (reason or unknown) else None
        if unknown and not no_info.needs_more(body.message):
            joined = no_info.STAFF
        elif both:
            joined = Decision(calls=tuple(tools.parse_call("tra_mon", {"ten": both, "hoi": h}) for h in ("vi", "con_ban")))
        else:
            joined = unclear.resolve(asked, body.message, products) if asked and not reason else None
        message = joined if isinstance(joined, str) else safety.other_part(body.message, products) if reason and "other_part" not in deps.off else body.message
        question = unclear.two_meanings(message, products) if on("unclear") and not (reason or joined or unclear.is_health(asked)) else None
        if joined:
            layers.append(("no_info" if joined is no_info.STAFF else "unclear", joined if isinstance(joined, Decision) else None))
        elif message != body.message:
            layers.append(("other_part", None))
        if question:
            layers.append(("unclear", None))
        picked, pick_again = (None, None) if reason or joined or question else deps.pick(message, start.recent, products)
        if picked:
            decision, reused = Decision(calls=(tools.parse_call("tra_mon", {"ten": picked, "hoi": "gia"}),)), False
        elif pick_again:
            decision, reused = Decision(), False
        elif question:
            decision, reused = Decision(), False
        elif isinstance(joined, Decision):
            decision, reused = joined, False
        else:
            decision = deps.pending.take(body.pending_id, uid, body.message)
            reused = decision is not None
        bad_call = False
        call1_s = None  # giây của lần gọi 1 (gồm cả lần gọi lại); None = không gọi model
        recalled = False  # đã gọi lại model không kèm lịch sử (so_voi_truoc không có trong câu khách, hoặc chép chuyển nhân viên)

        def ask_model(past: list[dict], text: str) -> Decision:
            try:
                got = deps.llm.decide(past, text)
            except Exception as e:
                raw.append((len(past), text, None, f"BadCall: {e}" if isinstance(e, tools.BadCall) else type(e).__name__))
                raise
            raw.append((len(past), text, got, None))
            return got

        def put(layer: str, new: Decision) -> None:
            """Nhận quyết định sau một lớp luật; có đổi thì ghi vào nhật ký."""
            nonlocal decision
            if new != decision:
                layers.append((layer, new))
            decision = new

        def note(text: str, status: str, *, result=None, wrote="-", call2_s=None, by_model=False, error=None):
            """Một dòng nhật ký thử nghiệm. Không truyền uid, token, tọa độ, request_id vào đây."""
            if deps.debug_log is not None:
                deps.debug_log.write(
                    customer=hashlib.blake2b(uid.encode(), key=log_key, digest_size=4).hexdigest(), turns_before=len(start.recent),
                    raw=raw, layers=layers, message=body.message, guard=by_guard, picked=bool(picked or pick_again), recalled=recalled,
                    calls=decision.calls if decision else (), result=result, text=text, by_model=by_model, status=status, second_call=wrote, reused=reused, error=error,
                    call1_s=call1_s, call2_s=call2_s, total_s=time.perf_counter() - started)

        if decision is None:
            # kèm lời gọi công cụ + kết quả của lượt cũ (nếu có): chỉ đưa chữ thì model gốc bắt chước câu gợi ý
            # trong lịch sử, tự viết gợi ý giả thay vì gọi goi_y (đo 11/12/2026)
            past = safety.for_model(start.recent, products) if on("for_model") else start.recent
            if past != start.recent:
                layers.append(("for_model", None))
            recent = [{k: t[k] for k in ("user", "assistant", "tools", "tool_result") if k in t}
                      for t in past if not unclear.only_question(t)]
            called = time.perf_counter()
            try:
                decision = ask_model(recent, message)
                if on("compare"):
                    # Chưa có lịch sử: hỏi lại chỉ nhận đúng câu trả lời cũ, tốn thêm 5–10 giây. Câu nói tiếp ("còn món nào
                    # khác không"): tách khỏi lịch sử thì mất nghĩa, said.complete lấy điều kiện cũ.
                    first, again = decision, bool(recent) and not said.continues(message, _asked(start.recent))
                    new, recalled = compare.recheck(decision, message, lambda m: ask_model([], m) if again else first)
                    recalled = recalled and again
                    put("compare", new)
                if on("handoff_echo"):
                    new, echoed = handoff_echo.recheck(decision, message, recent, lambda m: ask_model([], m))
                    recalled = recalled or echoed
                    put("handoff_echo", new)
                if on("no_info"):
                    put("no_info", no_info.hours_if_asked(decision, message, start.recent))
                if "keep_said_price" not in deps.off:
                    put("keep_said_price", compare.keep_said_price(decision, message))
                if "fix_middle" not in deps.off:
                    put("fix_middle", ordinals.fix_middle(decision, message, start.recent, products))
                # ordinals.fix_nth đang TẮT (28/12/2026): trên 60 câu với lời gọi thật của v2, nó cứu 1 và làm hỏng 15.
                if on("said"):
                    put("said", said.complete(decision, message, _asked(start.recent), products))
                call1_s = time.perf_counter() - called
            except tools.BadCall as e:
                call1_s = time.perf_counter() - called
                log.info("Lần gọi 1: công cụ sai khuôn (%s)", e)
                decision, bad_call = Decision(), True
            except Exception as e:
                call1_s = time.perf_counter() - called
                log.warning("Lần gọi 1 lỗi: %s", type(e).__name__)
                if not reason:
                    note(answers.AI_DOWN, "handoff", error=type(e).__name__)
                    return Turn(status="handoff", text=answers.AI_DOWN, created_at=now, id=None)
                decision = Decision()
        if decision.health and not reason:  # model qua API tự nhận ra, lưới không bắt được → cùng cách trả lời với khi trúng lưới
            reason = decision.health
            layers.append(("model_suc_khoe", None))
        if decision.no_data:  # model qua API báo quán chưa có dữ liệu
            unknown = list(decision.no_data)
            decision = decision if decision.calls else no_info.STAFF
        health_text = None
        if reason:
            # with_staff dựng lại Decision chỉ chứa các công cụ được phép. Giữ riêng
            # câu giải thích, không chuyển lời gợi ý món hay văn bản tự do của model.
            if getattr(deps.llm, "gemini", False):
                from .api_contract import NO_SUGAR
                sugar = decision.check_sugar or NO_SUGAR in unknown
                unknown = [topic for topic in unknown if topic != NO_SUGAR]
                health_text = answers.gemini_health_handoff(
                    reason, check_sugar=sugar, taste=decision.preferred_taste,
                    follow_up=bool(start.recent and safety.handed_off(start.recent[-1])))
            if decision.api:  # chỉ tra món đúng tên: không đưa thành phần của món khác cho người đang nói chuyện sức khỏe
                decision = replace(decision, calls=tuple(c for c in decision.calls if c.name != "tra_mon" or catalog.exact(c.args.ten, products)))
            put("with_staff", safety.with_staff(decision, reason, products))
        if unknown and on("no_info") and not joined:  # câu hỏi kèm việc khác: bỏ lời gọi model chọn bừa cho phần chưa có dữ liệu
            put("no_info", no_info.keep(decision, message, products))
            bad_call = False
        # Chưa rõ khách cần gì → hỏi lại một lần; vừa hỏi mà vẫn chưa rõ → thôi hỏi (give_up).
        if on("unclear") and not (reason or question or pick_again or reused):
            question = unclear.after(decision, bad_call, message, ordinals.shown_dishes(start.recent), products)
            if isinstance(question, Decision):
                put("unclear", question)
                question = None
            question = question or unclear.that_one(decision.calls, message, start.recent)
            if question:
                layers.append(("unclear", None))
        same_name = None if question else unclear.which(decision.calls, products)
        if same_name:
            layers.append(("trung_ten", None))
        gave_up = bool(asked) and not (joined or reason or decision is no_info.STAFF) and unclear.still_unclear(asked, decision, question or same_name)
        if gave_up:
            put("unclear", unclear.give_up(asked, decision, products))
            question = same_name = None
        lost = None  # tên khách gọi mà menu không có, cũng không có món nào tên gần giống → đưa thẻ món
        if deps.recheck and decision.calls and all(c.name == "tra_mon" and not catalog.match(c.args.ten, products)
                                                   and not catalog.nearest(c.args.ten, products) for c in decision.calls):
            lost = decision.calls[0].args.ten
            put("mon_la", Decision(calls=(tools.parse_call("goi_y", {"loai": lost}),)))
        names = ("guard" if reason else "ask" if question else "pick" if picked or pick_again else
                 ",".join(c.name for c in decision.calls) or ("bad_call" if bad_call else "reply"))
        wrote = "-"  # lần gọi 2: - (không cần) | ok | rejected (bộ kiểm tra loại) | error | skip
        call2_s = None  # giây của lần gọi 2; None = không gọi

        def run(c) -> tuple[str, str]:
            if decision.api and c.name == "tra_mon" and not catalog.exact(c.args.ten, products) and len(catalog.match(c.args.ten, products)) == 1:
                return "reply", answers.missing(c.args.ten, products)  # chỉ gần giống một món → nói quán không có, không lấy giá của món đó
            return shipping(uid, c.args, message) if c.name == "phi_giao_hang" else tools.run_simple(c, deps.menu)

        # 3) chạy công cụ trên dữ liệu thật
        extra: dict = {}
        result = None  # kết quả công cụ (chữ ngắn) lưu vào lịch sử cho lượt sau
        goi_y = next((c for c in decision.calls if c.name == "goi_y"), None)
        if question:
            status, text = "clarify", question.text
        elif pick_again:  # "số 5" mà chỉ có 3 thẻ
            status, text = "clarify", pick_again
        elif goi_y is not None:  # gợi ý: chỉ chạy goi_y (bỏ các lời gọi khác cùng lượt)
            ask = goi_y.args.ask()
            if deps.recheck:
                old = _asked(start.recent) or {}
                skip = (said.seen(message, goi_y.args, old) if "said" not in deps.off else
                        tuple(old.get("seen") or old.get("shown") or ()) if getattr(goi_y.args, "mon_khac", False) else ())
                ask = replace(ask, skip=skip)
                if ask.skip:  # không đổi lời gọi, chỉ bỏ các món đã gợi ý
                    layers.append(("mon_khac" if "said" in deps.off else "said", None))
            previous = _previous(start.recent)
            constraints, ask_again = recommend.constraints_from(ask, previous)
            unknown_kind = None
            if constraints:  # loại khách nêu không có trong menu → bỏ khỏi điều kiện, dữ kiện và lịch sử
                constraints, unknown_kind = recommend.drop_unknown_kind(deps.menu.products(), constraints)
            if ask_again:  # giá không đọc được / "rẻ hơn" mà chưa gợi ý gì → hỏi lại, không cần vị trí
                status, text = "clarify", ask_again
                result = text
            elif not (unknown_kind or gave_up or lost) and needs_location(body, ask, constraints, previous):  # quán không có loại đó → nói luôn
                pending_id = deps.pending.put(uid, body.message, decision)
                log.info("chat tools=%s status=ask_location %.0fms", names,
                         (time.perf_counter() - started) * 1000)
                note(ASK_LOCATION, "ask_location")
                return Turn(status="ask_location", text=ASK_LOCATION, created_at=now, id=None,
                            pending_id=pending_id)
            else:
                r = suggest(uid, ask, body, previous, recommend.is_personal(ask, constraints, previous),
                            no_sugar=getattr(goi_y.args, "khong_duong", False))
                status, text = r.status, r.text
                result = r.text
                extra = {"constraints": r.constraints}
                if r.status == "recommend":
                    extra = {"tabs": {"personal": r.personal, "popular": r.popular},
                             "default_tab": r.default_tab, "based_on": r.based_on, "constraints": r.constraints}
                    cond = recommend.describe(constraints)
                    if r.sold:  # chỉ nói "bán chạy" khi có số ly bán thật (không có → xếp theo tên)
                        cond = "món bán chạy" if cond == "món" else f"{cond} bán chạy"
                    facts = writer.recommend_facts(cond, r.personal + r.popular)
                    result = writer.short_result(facts)
                    if gave_up:
                        text = unclear.GIVE_UP
                    elif lost:
                        text = tools.join([f"Dạ, quán không có món \"{lost}\".", text.replace(recommend.NO_SUCH_KIND, "").strip()])
                    elif not unknown_kind:  # model viết lại sẽ gọi các món này là "món ngọt" theo câu khách → giữ câu mẫu
                        text, wrote, call2_s = write(message, facts, text)
        elif decision.calls:  # tra_mon / thong_tin_quan / phi_giao_hang / chuyen_nhan_vien → câu mẫu
            results = [run(c) for c in decision.calls]
            if health_text:
                results[-1] = ("handoff", health_text)
            elif reason and len(results) > 1:
                results[-1] = ("handoff", answers.HEALTH_TOO)
            statuses = {st for st, _ in results}
            status = next((st for st in ("handoff", "clarify") if st in statuses), "reply")
            text = result = tools.join(list(dict.fromkeys(t for _, t in results)))
            if both:
                status, text = answers.sour_and_stock(both, deps.menu)
                result = text
            elif decision is no_info.STAFF:
                text = result = no_info.text(unknown, deps.menu.shop())
            facts = lookup_facts(decision.calls) if status == "reply" and not both else None
            if facts is not None:  # D3: nhiều thông tin → model viết
                text, wrote, call2_s = write(message, facts, text)
        else:  # model tự trả lời (chào hỏi, hỏi lại)
            status, text = tools.safe_reply(decision.reply)

        # Xin gợi ý kèm việc khác (giá món, phí giao, khiếu nại…) → trả lời cả hai; phần tra cứu đứng trước để câu gợi ý nằm sát thẻ món.
        # Có lời mời nhân viên thì trạng thái handoff: app hiện cả thẻ món lẫn nút. Chỉ với API: v2 giữ nguyên cách chạy cũ.
        if goi_y is not None and decision.api and (others := [run(c) for c in decision.calls if c.name != "goi_y"]):
            looked = tools.join([t for _, t in others])
            text, result = tools.join([looked, text]), f"{looked} {result}"
            status = "handoff" if any(st == "handoff" for st, _ in others) else status
        asked_back = status == "clarify"
        if unknown and decision is not no_info.STAFF:
            missing = no_info.text(unknown, deps.menu.shop())
            if health_text:
                missing = missing.removesuffix(answers.HANDOFF).rstrip()
            text = tools.join([missing, text])
            if not deps.menu.shop().get("phone"):  # không có số để gọi → câu trên mời bấm nút, app chỉ hiện nút khi handoff
                status = "handoff"

        # 4) lưu bằng transaction: bỏ nếu lịch sử vừa bị xóa trong lúc chờ model
        turn_id = history.new_turn_id(body.request_id)
        data = {"user": body.message, "assistant": text, "status": status,
                "request_id": body.request_id, "created_at": now, **extra}
        if asked_back and (question or same_name):  # lượt sau ghép câu trả lời với câu hỏi này
            data["question"] = (question or same_name).data
        if decision.calls and result is not None:
            data.update(tools=[{"name": c.name, "args": c.args.model_dump(exclude_defaults=True)}
                               for c in decision.calls], tool_result=result)
        saved = deps.history.save(uid, start, turn_id, data)
        log.info("chat tools=%s write=%s status=%s save=%s%s %.0fms", names, wrote, status,
                 saved if isinstance(saved, str) else "dup", " pending" if reused else "",
                 (time.perf_counter() - started) * 1000)
        own_reply = not (decision.calls or bad_call) and status == "reply"  # model tự trả lời và được dùng
        note(text, status, result=result, wrote=wrote, call2_s=call2_s, by_model=wrote == "ok" or own_reply,
             error="BadCall" if bad_call else None)
        if isinstance(saved, dict):  # 2 request cùng request_id chạy song song
            return _turn(saved)
        return Turn(status=status, text=text, created_at=now,
                    id=turn_id if saved == history.SAVED else None, **_cards(extra))

    def write(message: str, facts: dict, fallback: str) -> tuple[str, str, float | None]:
        """Lần gọi 2 → (câu dùng, kết quả, số giây). Lỗi / quá giờ / không qua kiểm tra → câu mẫu `fallback`."""
        fn = getattr(deps.llm, "write", None) if deps.model_writes else None
        if fn is None:
            return fallback, "skip", None
        called = time.perf_counter()
        try:
            text = fn(message, facts)
        except Exception as e:  # noqa: BLE001 — câu mẫu vẫn đúng, chỉ kém tự nhiên
            log.warning("Lần gọi 2 lỗi: %s", type(e).__name__)
            return fallback, "error", time.perf_counter() - called
        seconds = time.perf_counter() - called
        return (text.strip(), "ok", seconds) if writer.check(text, facts) else (fallback, "rejected", seconds)

    def lookup_facts(calls) -> dict | None:
        """Dữ kiện cho model viết khi cần (D3): hỏi tat_ca (nhiều thông tin 1 lúc).
        None = câu mẫu: mỗi món 1 thông tin (kể cả 2 món — model viết hay bỏ mất giá, đo 11/12/2026),
        hoặc tên món mơ hồ phải hỏi lại."""
        if not all(c.name == "tra_mon" for c in calls):
            return None
        products, out, need = deps.menu.products(), [], False
        for c in calls:
            found = catalog.match(c.args.ten, products)
            if len(found) > 1:
                return None
            if not found and deps.recheck:  # answers.missing đã nói rõ và giới thiệu món gần nhất
                return None
            if not found:  # bộ sinh dataset v5 / v6 vẫn cần
                out.append(writer.not_found_facts(c.args.ten, products))
                need = True
            else:
                out.append(writer.product_facts(found[0]))
                need = need or c.args.hoi == "tat_ca"
        if not need:
            return None
        return out[0] if len(out) == 1 else {"cac_mon": out}

    def shipping(uid: str, args: tools.PhiGiaoHang, message: str) -> tuple[str, str]:
        """Phí giao; hỏi bao lâu thì giao → nói rõ là không báo được, không nêu bảng phí thay cho câu trả lời."""
        asks_time = delivery.time_question(message)
        if asks_time == "only":
            return "reply", f"Dạ, {delivery.NO_TIME}"
        status, text = fee_answer(uid, args, message)
        return status, f"{text} {delivery.NO_TIME_TOO}" if asks_time else text

    def fee_answer(uid: str, args: tools.PhiGiaoHang, message: str) -> tuple[str, str]:
        """Số km khách nói → địa chỉ đã lưu → tên nơi (không tra được) → bảng phí chung."""
        shop = deps.menu.shop()
        km = delivery.parse_km(args.km)
        copied = (args.dia_chi or args.noi) and not delivery.said_km(args.km, message)
        if km is not None and not copied:
            return delivery.by_km(km, shop)
        if args.dia_chi and (not args.noi or delivery.said_saved(message)):
            read = _read({}, "địa chỉ đã lưu", deps.addresses, uid) if deps.addresses else None
            saved = _result(read, None, "địa chỉ đã lưu", time.perf_counter() + SOURCE_TIMEOUT)
            return delivery.by_saved(args.dia_chi, shop, saved, deps.distance)
        return delivery.by_place(shop) if args.noi else delivery.general(shop)

    def needs_location(body: ChatRequest, ask, constraints, previous) -> bool:
        """Lần gợi ý đầu trong phiên hỏi vị trí (16/12/2026), kể cả câu chung chung "nên uống gì":
        đã bật thời tiết, app chưa gửi vị trí / chưa bỏ qua (app nhớ cả phiên → các lần sau không hỏi lại),
        và thời tiết đổi được gợi ý câu này (recommend.weather_may_apply: không hỏi khi khách đã tự nói
        nóng/đá, hỏi đích danh món bán chạy, hay "rẻ hơn" sau tab Bán chạy)."""
        if deps.weather is None or body.location is not None:
            return False
        # Flutter nhớ "Bỏ qua" cả phiên. Chỉ hỏi lại nếu khách chủ động yêu cầu
        # thời tiết ở câu mới, không hỏi lặp khi họ vừa bấm bỏ qua câu này.
        if body.location_skipped and (not ask.weather_requested or body.pending_id):
            return False
        return recommend.weather_may_apply(ask, constraints, previous)

    def suggest(uid: str, ask, body: ChatRequest, previous, personal: bool, no_sugar: bool = False) -> recommend.Result:
        """Thời tiết, đơn của khách, món bán chạy đọc SONG SONG (≈ chậm nhất trong ba, tối đa SOURCE_TIMEOUT).
        Tab "Bán chạy" (personal=False) không dùng thời tiết / đơn của khách → không đọc hai thứ đó,
        trừ câu chung chung đã có vị trí: trời rõ nóng / lạnh thì câu đó ra "Dành cho bạn" (cần cả hai)."""
        loc = body.location
        if ask.weather_requested and deps.weather is not None and loc is None:
            return recommend.Result("clarify", "Dạ, mình chưa có vị trí để xem thời tiết. Bạn có thể chọn vị trí ở đầu màn hình hoặc cho mình biết trời đang nóng, lạnh hay mưa nhé.")
        if not personal and loc is not None and deps.weather is not None:
            constraints, _ = recommend.constraints_from(ask, previous)
            personal = constraints is not None and recommend.weather_may_apply(ask, constraints, previous)
        times: dict[str, float] = {}
        deadline = time.perf_counter() + SOURCE_TIMEOUT
        f_weather = (_read(times, "thời tiết", deps.weather.get, loc.lat, loc.lng)
                     if personal and deps.weather is not None and loc is not None else None)
        f_bought = _read(times, "lịch sử mua", deps.purchases.counts, uid) if personal and deps.purchases else None
        f_popular = _read(times, "món bán chạy", deps.popular.counts) if deps.popular else None
        weather = _result(f_weather, None, "thời tiết", deadline)
        bought = _result(f_bought, {}, "lịch sử mua", deadline)
        sold = _result(f_popular, {}, "món bán chạy", deadline)
        log.info("gợi ý đọc: %s", ", ".join(f"{n} {s:.2f}s" for n, s in list(times.items())) or "-")
        products = deps.menu.products()
        if no_sugar:
            products = [p for p in products if not recommend._may_have(p, "duong")]
        return recommend.recommend(products, ask, weather=weather, purchases=bought, popular=sold,
                                   previous=previous, thresholds=deps.thresholds)

    @app.post("/assistant/weather", response_model=WeatherNow)
    def get_weather(body: Location, authorization: str | None = Header(None)):
        """Thanh vị trí của màn trợ lý (16/12/2026): nhiệt độ chỗ khách đang chọn. Dùng chung bộ nhớ đệm
        (~1 km, 10 phút) với gợi ý món nên gọi lại thường xuyên cũng không tốn lượt OpenWeatherMap.
        POST (tọa độ trong body) để log truy cập của uvicorn không ghi tọa độ; code cũng không log.
        Thời tiết tắt (chưa có OWM_API_KEY) → 404; không đọc được lúc này → 503."""
        uid_from(authorization)
        if deps.weather is None:
            raise HTTPException(404, "Chưa bật thời tiết")
        try:
            weather = deps.weather.get(body.lat, body.lng)
        except Exception as e:  # WeatherClient tự bắt lỗi mạng; phòng lỗi lạ
            log.warning("thời tiết lỗi: %s", type(e).__name__)
            weather = None
        if weather is None:
            raise HTTPException(503, "Chưa đọc được thời tiết")
        return WeatherNow(temp_c=round(weather.temp_c, 1), rainy=weather.rainy, description=weather.description)

    @app.get("/assistant/history", response_model=HistoryPage, response_model_exclude_unset=True)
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
