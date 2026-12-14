"""Ráp dataset v5 (cách D): hội thoại gọi công cụ, chạy qua CHÍNH app thật.

Mỗi mẫu là một hội thoại gửi vào /assistant/chat (TestClient, menu chụp sẵn, lịch sử trong bộ nhớ) với một "LLM kịch
bản": lượt nào cũng trả quyết định soạn sẵn (= nhãn) → app chạy công cụ thật, lưu lịch sử thật (tool_calls + kết quả +
câu trả lời). Ở lượt cuối, tin nhắn gửi model lấy từ ToolLLM.messages() → (a) khớp 100% với lúc chạy.

  (a) kind="call":  [system SYSTEM_PROMPT, lịch sử…, user] → assistant(tool_calls) | assistant(câu ngắn)
  (b) kind="write": [system WRITE_PROMPT, user user_message(câu khách, dữ kiện)] → assistant(câu từ write_v5)

Câu trả lời trong lịch sử trộn như lúc chạy: lượt qua lần gọi 2 lấy câu "model viết" (P_WRITTEN) hoặc câu mẫu dự phòng.
Cùng SEED → cùng kết quả. Chạy:  .venv\\Scripts\\python.exe -m datagen.build_v5
"""

import contextlib
import hashlib
import json
import random
import uuid
from collections import Counter
from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient

from app import tools, writer
from app.catalog import match, normalize
from app.history import MemoryHistory
from app.llm import Decision, ToolLLM
from app.main import Deps, create_app
from app.menu import Menu
from app.recommend import Weather, parse_price_range
from app.tools import parse_call

from . import seeds as v4
from . import seeds_v5 as S
from . import render_v5, write_v5
from .build import DEMO_SHOP, SNAPSHOT
from .noise import DISH, DISH2, LIKE, MONEY, noisy, parse

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "dataset" / "v5"
SEED = 20261211
# (train, val) mỗi nhóm (a). val ≈ 10%.
TARGETS = {
    "tra_mon": (450, 45), "tra_mon_khong_co": (120, 12), "tra_mon_2": (200, 20), "tra_mon_noi_tiep": (150, 15),
    "goi_y": (450, 45), "goi_y_chung": (150, 15), "goi_y_ban_chay": (60, 6), "goi_y_noi_tiep": (250, 25),
    "thong_tin_quan": (150, 15), "chuyen_nhan_vien": (400, 40), "chao": (80, 8), "hoi_lai": (80, 8),
}
WRITE_TARGETS = {"write_goi_y": (450, 45), "write_khong_co": (120, 12), "write_mon": (230, 23)}
HANDOFF_WEIGHTS = {"di_ung": 70, "caffeine": 80, "suc_khoe": 60, "don_hang": 70, "khieu_nai": 50,
                   "ngoai_pham_vi": 70}
HOI_WEIGHTS = {"gia": 30, "size": 12, "thanh_phan": 15, "nong_da": 15, "con_ban": 13, "tat_ca": 15}
P_NOISE = 0.4  # tỉ lệ câu có nhiễu (không dấu / teencode / gõ sai)
P_UNRELATED = 0.2  # câu 1 lượt kèm lịch sử không liên quan (dạy model bỏ qua lịch sử)
P_WRITTEN = 0.6  # lượt lịch sử qua lần gọi 2: câu "model viết" (còn lại: câu mẫu dự phòng)
LOC = {"lat": 10.7626, "lng": 106.6602}
UID = "uid-datagen"
HEADERS = {"Authorization": "Bearer datagen"}


# ---- nguồn giả cho app (thời tiết / đơn mua / bán chạy) → lý do gợi ý đa dạng như lúc chạy ----------------

class _Weather:
    def __init__(self, w):
        self.w = w

    def get(self, lat, lng):
        return self.w


class _Counts:
    def __init__(self, counts):
        self.c = counts

    def counts(self, *_):
        return dict(self.c)


class Script:
    """LLM kịch bản: decide() trả quyết định soạn sẵn và ghi lại đúng tin nhắn sẽ gửi model; write() ghi dữ kiện
    lần gọi 2 và trả câu "model viết" (P_WRITTEN) hoặc "" (→ app dùng câu mẫu, như khi câu model bị loại)."""

    def __init__(self, rng: random.Random):
        self.rng, self.queue, self.writes, self.last = rng, [], [], None
        self.fmt = ToolLLM(None, client=object())

    def decide(self, history, message):
        self.last = self.fmt.messages(history, message)
        return self.queue.pop(0)

    def write(self, message, facts):
        text = write_v5.compose(facts, self.rng)
        self.writes.append((message, facts, text))
        return text if text and self.rng.random() < P_WRITTEN else ""


def _target(calls: list[dict] | None, reply: str | None) -> dict:
    if calls:
        return {"role": "assistant", "content": "",
                "tool_calls": [{"function": {"name": c["name"], "arguments": c["args"]}} for c in calls]}
    return {"role": "assistant", "content": reply}


def _decision(calls: list[dict] | None, reply: str | None) -> Decision:
    if calls:
        return Decision(calls=tuple(parse_call(c["name"], c["args"]) for c in calls))
    return Decision(reply=reply)


def tra(ten, hoi, size=None, nong_da=None) -> dict:
    args = {"ten": ten, "hoi": hoi}
    if size:
        args["size"] = size
    if nong_da:
        args["nong_da"] = nong_da
    return {"name": "tra_mon", "args": args}


def goi(**kw) -> dict:
    order = ("gia", "nong_da", "khong_ca_phe", "loai", "size", "so_voi_truoc", "ban_chay")
    return {"name": "goi_y", "args": {k: kw[k] for k in order if kw.get(k)}}


class Chat:
    """Một hội thoại trên một app (biến thể nguồn giả). turn() = lượt lịch sử; final() = lượt làm mẫu."""

    def __init__(self, client: TestClient, script: Script, has_weather: bool):
        self.client, self.script, self.has_weather = client, script, has_weather
        self.client.delete("/assistant/history", headers=HEADERS)

    def _send(self, message: str, calls, reply) -> dict:
        self.script.queue = [_decision(calls, reply)]
        body = {"message": message, "request_id": uuid.uuid4().hex}
        body.update({"location": LOC} if self.has_weather else {"location_skipped": True})
        r = self.client.post("/assistant/chat", headers=HEADERS, json=body)
        assert r.status_code == 200, r.text
        assert not self.script.queue, "app không gọi model"
        return r.json()

    def turn(self, message: str, calls: list[dict] | None = None, reply: str | None = None) -> dict:
        return self._send(message, calls, reply)

    def final(self, message: str, calls: list[dict] | None = None, reply: str | None = None) -> list[dict]:
        self._send(message, calls, reply)
        return self.script.last + [_target(calls, reply)]


class Builder:
    # vòng 2 (build_v6) thay các mục này
    S, P_NOISE, HANDOFF_WEIGHTS, HOI_WEIGHTS = S, P_NOISE, HANDOFF_WEIGHTS, HOI_WEIGHTS
    targets = None  # None = TARGETS

    def extra_deps(self) -> dict:
        return {}

    def __init__(self, seed: int = SEED):
        self.rng = random.Random(seed)
        self.menu = Menu.from_snapshot(SNAPSHOT, shop=DEMO_SHOP)
        self.products = self.menu.products()
        self.aliases = {}  # tên chuẩn → các cách gọi khớp DUY NHẤT món đó
        for name, aliases in self.S.REAL_ALIASES.items():
            ok = [a for a in aliases if [p["name"] for p in match(a, self.products)] == [name]]
            if ok:
                self.aliases[name] = ok
        self.generic = [g for g in self.S.GENERIC_NAMES if len(match(g, self.products)) >= 2]
        # món "không có" phải thật sự không khớp món nào (tìm gần đúng có thể khớp, vd "hồng trà sữa")
        self.invented = {split: [d for d in pool if not match(d, self.products)] for split, pool in self.S.INVENTED.items()}
        self.script = Script(self.rng)
        self.stack = contextlib.ExitStack()
        self.apps = []  # (client, has_weather)
        ids = [p["id"] for p in self.products]
        variants = [(None, None, None), (None, None, {}), (None, None, "rand"),
                    (Weather(33), "rand", "rand"), (Weather(19, rainy=True, description="mưa nhẹ"), "rand", None),
                    (Weather(27), "rand", "rand"), (Weather(35), None, {})]
        for weather, bought, popular in variants:
            def counts(spec):
                if spec == "rand":
                    return _Counts({i: self.rng.randint(1, 150) for i in self.rng.sample(ids, 8)})
                return None if spec is None else _Counts(spec)
            # tắt lưới an toàn: dữ liệu vẫn phải dạy model tự chuyển nhân viên
            deps = Deps(menu=self.menu, llm=self.script, verify_uid=lambda _t: UID, history=MemoryHistory(),
                        guard=lambda _m: None, pick=lambda *_: (None, None), recheck=False,
                        weather=_Weather(weather) if weather else None, purchases=counts(bought),
                        popular=counts(popular), **self.extra_deps())
            client = self.stack.enter_context(TestClient(create_app(deps)))
            self.apps.append((client, weather is not None))

    def close(self):
        self.stack.close()

    def chat(self) -> Chat:
        client, has_weather = self.rng.choice(self.apps)
        return Chat(client, self.script, has_weather)

    # ---- chỗ trống ----------------------------------------------------------------------------
    def dish(self, split, invented=False, generic_share=0.05) -> tuple[str, str | None]:
        """→ (chữ món, tên chuẩn | None nếu món lạ / gọi chung)."""
        if invented:
            return self.rng.choice(self.invented[split]), None
        if self.generic and self.rng.random() < generic_share:
            return self.rng.choice(self.generic), None
        name = self.rng.choice(list(self.aliases))
        return self.rng.choice(self.aliases[name]), name

    def size(self, size=None):
        size = size or self.rng.choice("SML")
        return self.rng.choice(self.S.SIZE_PHRASES[size]), size

    def temp(self):
        t = self.rng.choice(["nong", "da"])
        return self.rng.choice(self.S.TEMP_PHRASES["hot" if t == "nong" else "cold"]), t

    def amount(self, plain=False) -> str:
        n = self.rng.choice(v4.MONEY_AMOUNTS)
        if plain:
            return str(n)
        fmt = self.rng.choice([f for f in v4.MONEY_FORMATS if f != "{n}k5"])
        if "{tens}" in fmt and n % 10:
            fmt = "{n}k"
        return fmt.format(n=n, tens=n // 10)

    def price(self, split) -> str:
        """Cụm giá đầy đủ, parse_price_range đọc được."""
        for _ in range(50):
            op = self.rng.choice(self.S.PRICE_OPS[split])
            if "{a}" in op:
                lo, hi = sorted(self.rng.sample(v4.MONEY_AMOUNTS, 2))
                b = self.rng.choice(["{n}k", "{n} nghìn", "{n}.000"]).format(n=hi)
                a = str(lo) if self.rng.random() < 0.5 or op.endswith("k") else f"{lo}k"
                text = op.format(a=lo if op.endswith("k") else a, b=hi if op.endswith("k") else b)
            else:
                text = op.format(m=self.amount())
            r = parse_price_range(text)
            if r is not None and (r.lo is None or r.hi is None or r.lo < r.hi):
                return text
        raise AssertionError("không sinh được cụm giá")

    def message(self, tpl: str, fill: dict) -> tuple[str, dict]:
        """Câu khách gõ + {vai trò: chữ đúng như gõ} (tên món, cụm giá, loại thích)."""
        segs = parse(tpl, fill)
        if self.rng.random() < self.P_NOISE:
            msg, roles = noisy(segs, self.rng)
        else:
            msg = "".join(s.text for s in segs).strip()
            roles = {s.role: s.text.strip() for s in segs if s.role in (DISH, DISH2, MONEY, LIKE)}
            last = msg.split()[-1].lower() if msg.split() else ""
            if msg[-1:].isalnum() and last not in ("ạ", "a", "nha", "nhé", "nhỉ", "vậy", "v", "z", "đi", "với"):
                msg += self.rng.choice(["", "", "", "?", " ạ"])
        return msg, roles

    # ---- lượt "đơn" dùng lại được (làm lịch sử hoặc câu chấm) ------------------------------------
    def q_tra_mon(self, split, invented=False, hoi=None, dish=None):
        hoi = hoi or self.rng.choices(list(self.HOI_WEIGHTS), weights=list(self.HOI_WEIGHTS.values()))[0]
        if invented and hoi == "nong_da":
            hoi = "gia"
        tpl = self.rng.choice(self.S.TRA_MON[hoi][split])
        text, name = dish or self.dish(split, invented)
        fill, size, nong_da = {"dish": text}, self.S.SIZE_IMPLIED.get(tpl), None
        if "{size}" in tpl:
            fill["size"], size = self.size()
        if "{temp}" in tpl:
            fill["temp"], nong_da = self.temp()
        msg, roles = self.message(tpl, fill)
        return msg, [tra(roles[DISH], hoi, size, None if hoi == "nong_da" else nong_da)], name

    def goi_fill(self, tpl: str, split: str) -> tuple[dict, dict]:
        fill, args = {}, {}
        for slot in ("want", "want_cold", "want_hot"):
            if f"{{{slot}}}" in tpl:
                kind = self.rng.choice(["hot", "cold"]) if slot == "want" else slot[5:]
                fill[slot] = self.rng.choice(self.S.WANT_PHRASES[kind])
                args["nong_da"] = "nong" if kind == "hot" else "da"
        if "{money}" in tpl:
            fill["money"] = self.price(split)
        if "{nocf}" in tpl:
            fill["nocf"] = self.rng.choice(self.S.NOCF_PHRASES)
            args["khong_ca_phe"] = True
        if "{like}" in tpl:
            pool = [x for x in self.S.LIKE_PHRASES if not ("{nocf}" in tpl and x == "cà phê")]
            fill["like"] = self.rng.choice(pool)
        if "{size}" in tpl:
            fill["size"], args["size"] = self.size()
        return fill, args

    def q_goi_y(self, split, pool=None, ban_chay=False):
        tpl = self.rng.choice((pool or self.S.GOI_Y)[split])
        fill, args = self.goi_fill(tpl, split)
        msg, roles = self.message(tpl, fill)
        if MONEY in roles:
            args["gia"] = roles[MONEY]
        if LIKE in roles:
            args["loai"] = roles[LIKE]
        return msg, goi(**args, ban_chay=ban_chay)

    def q_chung(self, split):
        if self.rng.random() < 0.7:
            msg, _ = self.message(self.rng.choice(self.S.GOI_Y_CHUNG[split]), {})
            return msg, goi()
        tpl, nong_da = self.rng.choice(self.S.GOI_Y_THOI_TIET[split])
        msg, _ = self.message(tpl, {})
        return msg, goi(nong_da=nong_da)

    def q_quan(self, split):
        topic = self.rng.choice(list(self.S.THONG_TIN_QUAN))
        msg, _ = self.message(self.rng.choice(self.S.THONG_TIN_QUAN[topic][split]), {})
        return msg, {"name": "thong_tin_quan", "args": {"chu_de": topic}}

    def q_chuyen(self, split):
        reason = self.rng.choices(list(self.HANDOFF_WEIGHTS), weights=list(self.HANDOFF_WEIGHTS.values()))[0]
        tpl = self.rng.choice(self.S.CHUYEN[reason][split])
        a, _ = self.dish(split)
        b, _ = self.dish(split)
        while b == a:
            b, _ = self.dish(split)
        fill = {"dish": a, "dish2": b}
        if "{size}" in tpl:
            fill["size"], _ = self.size()
        msg, _ = self.message(tpl, fill)
        return msg, {"name": "chuyen_nhan_vien", "args": {"ly_do": reason}}

    def q_chao(self, split):
        kind = self.rng.choice(list(self.S.CHAO))
        msg, _ = self.message(self.rng.choice(self.S.CHAO[kind][split]), {})
        return msg, self.rng.choice(self.S.CHAO_REPLY[kind])

    def unrelated(self, chat: Chat, split: str, allow=("quan", "chao", "chuyen", "tra_mon")):
        """0–2 lượt lịch sử không liên quan tới câu chấm."""
        if self.rng.random() >= P_UNRELATED:
            return
        for _ in range(self.rng.choice([1, 1, 2])):
            kind = self.rng.choice(allow)
            if kind == "chao":
                msg, reply = self.q_chao(split)
                chat.turn(msg, reply=reply)
                continue
            msg, call = {"quan": self.q_quan, "chuyen": self.q_chuyen, "tra_mon": self._tra_mon_turn}[kind](split)
            chat.turn(msg, [call])

    def _tra_mon_turn(self, split):
        msg, calls, _ = self.q_tra_mon(split)
        return msg, calls[0]

    # ---- các nhóm (a) → messages --------------------------------------------------------------
    def g_tra_mon(self, split):
        chat = self.chat()
        self.unrelated(chat, split)
        msg, calls, _ = self.q_tra_mon(split)
        return chat.final(msg, calls)

    def g_tra_mon_khong_co(self, split):
        chat = self.chat()
        self.unrelated(chat, split)
        msg, calls, _ = self.q_tra_mon(split, invented=True,
                                       hoi=self.rng.choice(["gia", "gia", "con_ban", "thanh_phan", "size", "tat_ca"]))
        return chat.final(msg, calls)

    def g_tra_mon_2(self, split):
        chat = self.chat()
        self.unrelated(chat, split, allow=("quan", "chao", "chuyen"))
        same = self.rng.random() < 0.25
        tpl, h1, h2 = self.rng.choice((self.S.TRA_MON_SAME_2 if same else self.S.TRA_MON_2)[split])
        a, _ = self.dish(split, invented=self.rng.random() < 0.1, generic_share=0)
        b, _ = self.dish(split, invented=self.rng.random() < 0.1, generic_share=0)
        while not same and (a == b or (match(a, self.products) and match(a, self.products) == match(b, self.products))):
            b, _ = self.dish(split, generic_share=0)
        msg, roles = self.message(tpl, {"dish": a, "dish2": b})
        second = roles[DISH] if same else roles[DISH2]
        return chat.final(msg, [tra(roles[DISH], h1), tra(second, h2 or h1)])

    def g_tra_mon_noi_tiep(self, split):
        chat = self.chat()
        r = self.rng.random()
        if r < 0.5:  # "món đó / nó …", "size L thì sao"
            msg, calls, _ = self.q_tra_mon(split, hoi=self.rng.choice(["gia", "thanh_phan", "nong_da", "con_ban", "size"]))
            chat.turn(msg, calls)
            prev = calls[0]["args"]
            kind = self.rng.choice(list(self.S.FOLLOW_DISH))
            tpl = self.rng.choice(self.S.FOLLOW_DISH[kind][split])
            fill, size, nong_da = {}, None, None
            if "{size}" in tpl:
                fill["size"], size = self.size()
            if "{temp}" in tpl:
                fill["temp"], nong_da = self.temp()
            msg, _ = self.message(tpl, fill)
            hoi = "gia" if kind == "gia_size" else kind
            if hoi == "gia" and size is None:
                size = prev.get("size")
            return chat.final(msg, [tra(prev["ten"], hoi, size, nong_da)])
        if r < 0.7:  # đổi món, giữ điều đang hỏi
            msg, calls, _ = self.q_tra_mon(split, hoi=self.rng.choice(["gia", "thanh_phan", "nong_da", "con_ban", "size"]))
            chat.turn(msg, calls)
            prev = calls[0]["args"]
            new, _ = self.dish(split, invented=self.rng.random() < 0.15, generic_share=0)
            msg, roles = self.message(self.rng.choice(self.S.SWITCH_DISH[split]), {"dish": new})
            return chat.final(msg, [tra(roles[DISH], prev["hoi"], prev.get("size"), prev.get("nong_da"))])
        if r < 0.85 and self.generic:  # "Bạn muốn hỏi món nào: A, B?" → "cái đầu"
            hoi = self.rng.choice(["gia", "thanh_phan", "con_ban", "size"])
            msg, calls, _ = self.q_tra_mon(split, hoi=hoi, dish=(self.rng.choice(self.generic), None))
            resp = chat.turn(msg, calls)
            names = sorted((p["name"] for p in match(calls[0]["args"]["ten"], self.products)),
                           key=lambda n: resp["text"].find(n))
            if resp["status"] != "clarify" or len(names) < 2 or any(n not in resp["text"] for n in names):
                return None
            idx = self.rng.choice([0, 1])
            msg, _ = self.message(self.rng.choice(self.S.PICK[idx][split]), {})
            return chat.final(msg, [tra(names[idx], hoi)])
        # sau lượt gợi ý: hỏi về món trong thẻ
        msg, call = self.q_goi_y(split)
        resp = chat.turn(msg, [call])
        cards = (resp.get("tabs") or {}).get(resp.get("default_tab") or "", []) if resp["status"] == "recommend" else []
        if len(cards) < 2:
            return None
        if self.rng.random() < 0.5:
            tpl, idx, hoi = self.rng.choice(self.S.AFTER_REC["ordinal"][split])
            msg, _ = self.message(tpl, {})
            return chat.final(msg, [tra(cards[idx]["name"], hoi)])
        tpl = self.rng.choice(self.S.AFTER_REC["named"][split])
        name = self.rng.choice(cards[:2])["name"]
        msg, roles = self.message(tpl, {"dish": name.lower()})
        hoi = {"có gì": "thanh_phan", "còn không": "con_ban", "có nóng không": "nong_da",
               "size L bao nhiêu": "gia", "làm từ gì vậy": "thanh_phan"}[tpl.replace("{dish} ", "")]
        return chat.final(msg, [tra(roles[DISH], hoi, "L" if "size L" in tpl else None)])

    def g_goi_y(self, split):
        chat = self.chat()
        self.unrelated(chat, split)
        msg, call = self.q_goi_y(split)
        return chat.final(msg, [call])

    def g_goi_y_chung(self, split):
        chat = self.chat()
        self.unrelated(chat, split)
        msg, call = self.q_chung(split)
        return chat.final(msg, [call])

    def g_goi_y_ban_chay(self, split):
        chat = self.chat()
        self.unrelated(chat, split)
        msg, call = self.q_goi_y(split, pool=self.S.GOI_Y_BAN_CHAY, ban_chay=True)
        return chat.final(msg, [call])

    def g_goi_y_noi_tiep(self, split):
        chat = self.chat()
        r = self.rng.random()
        msg, call = (self.q_goi_y(split) if r < 0.6 else self.q_chung(split) if r < 0.85
                     else self.q_goi_y(split, pool=self.S.GOI_Y_BAN_CHAY, ban_chay=True))
        chat.turn(msg, [call])
        state = {k: v for k, v in call["args"].items() if k not in ("ban_chay", "so_voi_truoc")}
        if self.rng.random() < 0.3:  # thêm một lượt đổi điều kiện trước câu chấm
            msg, state = self._them(split, state)
            chat.turn(msg, [goi(**state)])
        r = self.rng.random()
        if r < 0.35:
            msg, _ = self.message(self.rng.choice(self.S.GOI_Y_RE_HON[split]), {})
            return chat.final(msg, [goi(so_voi_truoc="re_hon")])
        if r < 0.6:
            msg, _ = self.message(self.rng.choice(self.S.GOI_Y_DAT_HON[split]), {})
            return chat.final(msg, [goi(so_voi_truoc="dat_hon")])
        msg, state = self._them(split, state)
        return chat.final(msg, [goi(**state)])

    def _them(self, split, state: dict) -> tuple[str, dict]:
        """Câu thêm / đổi một điều kiện → điều kiện cũ + điều kiện mới (giá mới thay giá cũ)."""
        tpl = self.rng.choice(self.S.GOI_Y_THEM[split])
        fill, args = self.goi_fill(tpl, split)
        msg, roles = self.message(tpl, fill)
        if MONEY in roles:
            args["gia"] = roles[MONEY]
        if LIKE in roles:
            args["loai"] = roles[LIKE]
        if args.get("khong_ca_phe") and normalize(state.get("loai") or "") == "ca phe":
            state = {k: v for k, v in state.items() if k != "loai"}
        return msg, {**state, **args}

    def g_thong_tin_quan(self, split):
        chat = self.chat()
        self.unrelated(chat, split)
        msg, call = self.q_quan(split)
        return chat.final(msg, [call])

    def g_chuyen_nhan_vien(self, split):
        chat = self.chat()
        self.unrelated(chat, split)
        msg, call = self.q_chuyen(split)
        return chat.final(msg, [call])

    def g_chao(self, split):
        chat = self.chat()
        if self.rng.random() < 0.35:  # cảm ơn / chào sau một lượt tra món, gợi ý
            msg, call = self._tra_mon_turn(split) if self.rng.random() < 0.5 else self.q_goi_y(split)
            chat.turn(msg, [call])
        msg, reply = self.q_chao(split)
        return chat.final(msg, reply=reply)

    def g_hoi_lai(self, split):
        chat = self.chat()
        self.unrelated(chat, split, allow=("quan", "chao", "chuyen"))  # không có món trong lịch sử
        msg, _ = self.message(self.rng.choice(self.S.HOI_LAI[split]), {})
        return chat.final(msg, reply=self.rng.choice(self.S.HOI_LAI_REPLY))

    # ---- ráp ----------------------------------------------------------------------------------
    def build(self, banned: set[str] | None = None, near=None) -> dict:
        """→ {"train": [...], "val": [...]}; banned/near: chặn câu trùng / gần trùng bộ test khóa."""
        out = {"train": [], "val": []}
        seen = {"train": set(), "val": set()}
        for split, col in (("train", 0), ("val", 1)):
            self.script.writes = []
            for group, sizes in (self.targets or TARGETS).items():
                fn = getattr(self, f"g_{group}")
                n, tries = 0, 0
                while n < sizes[col]:
                    tries += 1
                    assert tries < sizes[col] * 20, f"{group}/{split}: sinh không đủ mẫu"
                    msgs = fn(split)
                    if msgs is None:
                        continue
                    user = msgs[-2]["content"]
                    key = json.dumps(msgs, ensure_ascii=False)
                    if key in seen[split] or (near and near(user)):
                        continue
                    seen[split].add(key)
                    out[split].append({"kind": "call", "group": group, "messages": msgs})
                    n += 1
            out[split] += self._writes(split, col, near)
        # val không được trùng train (cùng câu khách + cùng lịch sử)
        train_keys = {json.dumps(s["messages"], ensure_ascii=False) for s in out["train"]}
        out["val"] = [s for s in out["val"] if json.dumps(s["messages"], ensure_ascii=False) not in train_keys]
        return out

    def _writes(self, split, col, near) -> list[dict]:
        """(b): dữ kiện lần gọi 2 thu được khi chạy (a); thiếu thì sinh thêm câu đơn."""
        pools = {k: {} for k in WRITE_TARGETS}
        extra = {"write_goi_y": lambda: self.g_goi_y(split), "write_khong_co": lambda: self.g_tra_mon_khong_co(split),
                 "write_mon": lambda: self._tat_ca(split)}

        def collect():
            for message, facts, text in self.script.writes:
                if text is None or (near and near(message)):
                    continue
                user = writer.user_message(message, facts)
                pools[write_v5.kind(facts)].setdefault(user, text)
            self.script.writes = []

        collect()
        out = []
        for kind, sizes in WRITE_TARGETS.items():
            tries = 0
            while len(pools[kind]) < sizes[col]:
                tries += 1
                assert tries < sizes[col] * 30, f"{kind}/{split}: thiếu dữ kiện"
                extra[kind]()
                collect()
            users = list(pools[kind])
            self.rng.shuffle(users)
            for user in users[:sizes[col]]:
                out.append({"kind": "write", "group": kind, "messages": [
                    {"role": "system", "content": writer.WRITE_PROMPT}, {"role": "user", "content": user},
                    {"role": "assistant", "content": pools[kind][user]}]})
        return out

    def _tat_ca(self, split):
        chat = self.chat()
        if self.rng.random() < 0.3:
            msg, call = self.rng.choice([
                lambda: self.q_tra_mon(split, hoi="tat_ca")[:2],
                lambda: self._two_tat_ca(split)])()
            return chat.final(msg, call)
        msg, calls, _ = self.q_tra_mon(split, hoi="tat_ca")
        return chat.final(msg, calls)

    def _two_tat_ca(self, split):
        a, _ = self.dish(split, generic_share=0)
        b, _ = self.dish(split, invented=self.rng.random() < 0.3, generic_share=0)
        msg, roles = self.message(self.rng.choice(["{dish} với {dish2} thì sao", "kể về {dish} và {dish2}"]),
                                  {"dish": a, "dish2": b})
        return msg, [tra(roles[DISH], "tat_ca"), tra(roles[DISH2], "tat_ca")]


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]


def write(out: dict, builder: Builder) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for split, rows in out.items():
        builder.rng.shuffle(rows)
        with (OUT / f"{split}.jsonl").open("w", encoding="utf-8", newline="\n") as f:
            for i, row in enumerate(rows):
                f.write(json.dumps({"id": f"{split[0]}{i:05d}", **row}, ensure_ascii=False) + "\n")
    (OUT / "tools.json").write_text(json.dumps(tools.TOOLS, ensure_ascii=False, indent=1), encoding="utf-8")
    # Bản cho notebook train: chuỗi đã dựng bằng khuôn chat Ollama (render_v5) → notebook chỉ tokenize.
    # completion bỏ "\n" cuối: kết thúc đúng bằng <|im_end|> (eos của Qwen3 instruct) → model học dừng ở đó.
    for split, rows in out.items():
        with (OUT / f"{split}_sft.jsonl").open("w", encoding="utf-8", newline="\n") as f:
            for i, row in enumerate(rows):
                prompt, completion = render_v5.split(row["messages"], tools.TOOLS if row["kind"] == "call" else None)
                f.write(json.dumps({"id": f"{split[0]}{i:05d}", "kind": row["kind"], "group": row["group"],
                                    "prompt": prompt, "completion": completion.removesuffix("\n")},
                                   ensure_ascii=False) + "\n")
    manifest = {
        "created": date.today().isoformat(), "seed": SEED,
        "sizes": {s: len(r) for s, r in out.items()},
        "groups": {s: dict(sorted(Counter(r["group"] for r in rows).items())) for s, rows in out.items()},
        "kinds": {s: dict(Counter(r["kind"] for r in rows)) for s, rows in out.items()},
        "sha": {p.name: _sha(p) for p in sorted(OUT.glob("*.json*")) if p.name != "manifest.json"},
        "sources": {p: _sha(ROOT / p) for p in ("datagen/seeds_v5.py", "datagen/build_v5.py", "datagen/write_v5.py",
                                                "datagen/render_v5.py", "local/qwen3_instruct_2507.jinja",
                                                "app/tools.py", "app/writer.py", "fixtures/menu_snapshot.json")},
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")


def main() -> None:
    from .check_v5 import near_test, report
    builder = Builder()
    try:
        out = builder.build(near=near_test())
    finally:
        builder.close()
    write(out, builder)
    report(OUT)


if __name__ == "__main__":
    main()
