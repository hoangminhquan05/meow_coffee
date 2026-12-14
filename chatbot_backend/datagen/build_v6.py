"""Ráp dataset v6 (vòng 2, meow-tools-v2): cách làm như v5, thêm phí giao, vị món, giá rẻ không nói số, câu nối tiếp khó.

Khác v5:
- Công cụ + lời nhắc: tools.TOOLS_V2 / SYSTEM_PROMPT_V2 (luôn đủ 5 công cụ). Menu chụp được ghép vị + thành phần ở data/menu_details.json.
- train sinh lại toàn bộ từ seeds_v6 (câu gốc v5 + phần thêm).
- val = NGUYÊN 334 dòng val v5 (chỉ thay lời nhắc, giữ id → so được với v1 từng câu) + val của các nhóm mới (id "n…").
- Câu khách của train không trùng / gần trùng (≥ 0,85): bộ test khóa, val, và câu phiếu tìm lỗi (datagen/sheet_sentences.txt).

    .venv\\Scripts\\python.exe -m datagen.build_v6
"""

import json
import re
from collections import Counter
from datetime import date
from pathlib import Path

from app import compare, delivery, tools
from app.llm import ToolLLM
from app.recommend import _likes, parse_price_range

from . import build_v5 as b5
from . import check_v5, render_v5
from . import seeds_v6 as S6
from .build import DEMO_SHOP
from .noise import DISH, DISH2, LIKE, MONEY, strip_marks

ROOT = b5.ROOT
OUT = ROOT / "dataset" / "v6"
SHEETS = Path(__file__).with_name("sheet_sentences.txt")
DETAILS = ROOT / "data" / "menu_details.json"
SEED = 20261213
# nhóm cũ: (train, 0) — val lấy từ v5. Nhóm mới: (train, val).
TARGETS = {
    "tra_mon": (450, 0), "tra_mon_khong_co": (120, 0), "tra_mon_2": (200, 0), "tra_mon_noi_tiep": (170, 0),
    "goi_y": (450, 0), "goi_y_chung": (190, 0), "goi_y_ban_chay": (60, 0), "goi_y_noi_tiep": (300, 0),
    "thong_tin_quan": (150, 0), "chuyen_nhan_vien": (450, 0), "chao": (80, 0), "hoi_lai": (80, 0),
    "tra_vi": (110, 12), "goi_y_vi": (120, 12), "goi_y_re": (50, 6), "goi_y_thoi_tiet": (40, 5), "so_sanh_gia": (50, 6),
    "the_vua_goi_y": (90, 10), "phi_giao": (150, 16), "phi_giao_tiep": (60, 7), "di_ung_tiep": (40, 5),
    "co_size": (35, 4), "so_ly": (30, 4),
}
NEW = [g for g, (_, val) in TARGETS.items() if val]
P_DIALECT, P_OPENING = 0.18, 0.08
P_NO_MARKS = 0.2  # thêm câu không dấu: khách thật gõ không dấu nhiều hơn mức của v5
HEALTH = ("di_ung", "caffeine", "suc_khoe")
SHOP = {**DEMO_SHOP, "location": {"lat": 10.7626, "lng": 106.6602}, "max_delivery_km": 7, "min_order_value": 20000,
        "shipping_fee": {"enabled": True, "base_km": 3, "base_fee": 15000, "per_km": 5000}}


HANDOFF = {"di_ung": 75, "caffeine": 75, "suc_khoe": 95, "don_hang": 85, "khieu_nai": 50, "ngoai_pham_vi": 70}


class Builder(b5.Builder):
    S = S6
    P_NOISE = 0.45
    suggesting = False  # đang sinh nhóm goi_y*

    def __init__(self, seed: int = SEED):
        super().__init__(seed)
        self.script.fmt = ToolLLM(None, client=object(), model=tools.V2_MODEL)
        details = {d["id"]: d for d in json.loads(DETAILS.read_text(encoding="utf-8"))}
        self.menu.set_products([{**p, **{k: details[p["id"]][k] for k in ("ingredients", "tastes") if p["id"] in details}}
                                for p in self.products])
        self.menu.set_shop(SHOP)
        self.products = self.menu.products()

    def extra_deps(self) -> dict:
        n = len(self.apps)  # mỗi app một khách: có đủ địa chỉ / chỉ có nhà / chưa lưu gì
        home = {"label": "home", "location": {"lat": 10.77, "lng": 106.67}, "is_default": True}
        work = {"label": "work", "location": {"lat": 10.78, "lng": 106.69}, "is_default": False}
        saved = [[home, work], [home], [home, work], []][n % 4]
        far = [2.4, 4.1, 5.6, 8.3][n % 4]
        return {"addresses": lambda _uid: saved, "distance": lambda _a, _b: (far, True)}

    # ---- chữ khách gõ: thêm cách nói vùng miền, câu đệm đầu câu ------------------------------------
    def message(self, tpl, fill):
        if self.rng.random() < P_DIALECT:
            parts = re.split(r"(\{\w+\})", tpl)
            for word, options in self.rng.sample(S6.VUNG_MIEN, 4):
                parts = [x if x.startswith("{") else re.sub(rf"(?<!\w){word}(?!\w)", self.rng.choice(options), x) for x in parts]
            tpl = "".join(parts)
        if self.rng.random() < P_OPENING:
            tpl = self.rng.choice(S6.DEM_DAU) + tpl
        msg, roles = super().message(tpl, fill)
        if self.rng.random() < P_NO_MARKS:
            msg, roles = strip_marks(msg), {k: strip_marks(v) for k, v in roles.items()}
        return msg, roles

    @property
    def HANDOFF_WEIGHTS(self):
        """Lịch sử trước câu xin gợi ý không có chuyện dị ứng / sức khỏe: lúc đó phải chuyển nhân viên (nhóm di_ung_tiep),
        không được dạy model gợi ý món như thường."""
        return {k: v for k, v in HANDOFF.items() if not (self.suggesting and k in HEALTH)}

    def vi(self, pool=None) -> tuple[str, str]:
        label = self.rng.choice(pool or list(S6.VI))
        return self.rng.choice(S6.VI[label]), label

    # ---- câu một lượt của nhóm mới ------------------------------------------------------------------
    def q_goi_vi(self, split):
        avoid = self.rng.random() < 0.45
        tpl = self.rng.choice((S6.TRANH_VI if avoid else S6.GOI_VI)[split])
        fill, args = self.goi_fill(tpl.replace("{like}", ""), split)
        if avoid:
            label = self.rng.choice(S6.TRANH)
            fill["vi"], label = label, "ít ngọt" if label == "ngọt" else f"không {label}"
        else:
            fill["vi"], label = self.vi()
        if "{like}" in tpl:  # quán phải có món đúng cả loại lẫn vị ("trà sữa không béo" thì không có)
            kinds = [k for k in S6.VI_LOAI if any(_likes(p, f"{k} {label}") for p in self.products)]
            if not kinds:
                return self.q_goi_vi(split)
            fill["like"] = self.rng.choice(kinds)
        msg, roles = self.message(tpl, fill)
        if MONEY in roles:
            args["gia"] = roles[MONEY]
        return msg, b5.goi(**args, loai=f"{roles[LIKE]} {label}" if LIKE in roles else label)

    def q_re(self, split):
        msg, call = self.q_goi_y(split, pool=S6.GOI_RE)
        return msg, b5.goi(**{**call["args"], "gia": "rẻ"})

    def q_phi(self, split):
        kind = self.rng.choices(["chung", "km", "luu", "noi"], weights=[35, 30, 18, 17])[0]
        return self._phi(S6.PHI[kind][split], kind, split)

    def _phi(self, pool, kind, split):
        tpl, args, fill = self.rng.choice(pool), {}, {}
        if kind == "luu":
            tpl, args["dia_chi"] = tpl
        if kind == "km":
            fill["km"] = (self.rng.choice(S6.KM).format(n=self.rng.randint(1, 12)) if self.rng.random() < 0.7
                          else self.rng.choice(S6.KM_KHAC))
        if kind == "noi":
            fill["noi"] = self.rng.choice(S6.NOI[split])
        msg, roles = self.message(tpl, fill)
        if kind in ("km", "noi"):
            args[kind] = roles[LIKE]
        return msg, {"name": "phi_giao_hang", "args": args}

    # ---- nhóm mới ------------------------------------------------------------------------------------
    def _one(self, split, question):
        chat = self.chat()
        self.unrelated(chat, split)
        msg, call = question(split)
        return chat.final(msg, [call])

    def g_goi_y_vi(self, split):
        return self._one(split, self.q_goi_vi)

    def g_goi_y_re(self, split):
        return self._one(split, self.q_re)

    def g_phi_giao(self, split):
        if self.rng.random() < 0.12:  # đang hỏi món thì hỏi sang phí giao
            chat = self.chat()
            msg, call = self._tra_mon_turn(split)
            chat.turn(msg, [call])
            msg, call = self._phi(S6.PHI_SAU_MON[split], "chung", split)
            return chat.final(msg, [call])
        return self._one(split, self.q_phi)

    def g_goi_y_thoi_tiet(self, split):
        def ask(sp):
            tpl, nong_da = self.rng.choice(S6.GOI_Y_THOI_TIET[sp])
            return self.message(tpl, {})[0], b5.goi(nong_da=nong_da)
        return self._one(split, ask)

    def g_tra_vi(self, split):
        chat, r = self.chat(), self.rng.random()
        if r < 0.2:  # "nó có đắng không" sau một lượt hỏi món
            msg, calls, _ = self.q_tra_mon(split, hoi=self.rng.choice(["gia", "thanh_phan", "con_ban"]))
            chat.turn(msg, calls)
            msg, _ = self.message(self.rng.choice(S6.FOLLOW_DISH["vi"][split]), {})
            return chat.final(msg, [b5.tra(calls[0]["args"]["ten"], "vi")])
        self.unrelated(chat, split, allow=("quan", "chao", "chuyen"))
        a, _ = self.dish(split, generic_share=0)
        b, _ = self.dish(split, generic_share=0)
        while b5.match(a, self.products) == b5.match(b, self.products):
            b, _ = self.dish(split, generic_share=0)
        taste, plain = self.vi(["ngọt", "chua", "đắng", "béo"])
        if r < 0.45:
            msg, roles = self.message(self.rng.choice(S6.TRA_VI_2[split]), {"dish": a, "dish2": b, "vi": plain})
            return chat.final(msg, [b5.tra(roles[DISH], "vi"), b5.tra(roles[DISH2], "vi")])
        if r < 0.65:
            tpl, h1, h2 = self.rng.choice(S6.TRA_VI_KEM[split])
            fill, size = {"dish": a, "vi": plain}, None
            if "{size}" in tpl:
                fill["size"], size = self.size()
            msg, roles = self.message(tpl, fill)
            return chat.final(msg, [b5.tra(roles[DISH], h, size if h == "gia" else None) for h in (h1, h2)])
        msg, roles = self.message(self.rng.choice(S6.TRA_VI[split]), {"dish": a, "vi": taste})
        return chat.final(msg, [b5.tra(roles[DISH], "vi")])

    def _recommended(self, chat, split) -> list[dict]:
        """Một lượt gợi ý (đôi khi thêm một lượt rẻ / đắt hơn) → thẻ khách đang thấy."""
        ask = self.rng.choices([self.q_goi_y, self.q_chung, self.q_goi_vi, self.q_re], weights=[50, 25, 15, 10])[0]
        msg, call = ask(split)
        resp = chat.turn(msg, [call])
        if resp["status"] == "recommend" and self.rng.random() < 0.35:
            way, pool = self.rng.choice([("re_hon", S6.GOI_Y_RE_HON), ("dat_hon", S6.GOI_Y_DAT_HON)])
            msg, _ = self.message(self.rng.choice(pool[split]), {})
            resp = chat.turn(msg, [b5.goi(so_voi_truoc=way)])
        return (resp.get("tabs") or {}).get(resp.get("default_tab") or "", []) if resp["status"] == "recommend" else []

    def g_the_vua_goi_y(self, split):
        chat = self.chat()
        cards = self._recommended(chat, split)
        if len(cards) != 3:
            return None
        if self.rng.random() < 0.2:
            tpl, hoi, size = self.rng.choice(S6.CA_BA[split])
            msg, _ = self.message(tpl, {})
            return chat.final(msg, [b5.tra(c["name"], hoi, size) for c in cards])
        tpl, idx, hoi, size = self.rng.choice(S6.THEO_THE[split])
        msg, _ = self.message(tpl, {})
        return chat.final(msg, [b5.tra(cards[idx]["name"], hoi, size)])

    def g_so_sanh_gia(self, split):
        """Câu so sánh kèm mức giá, hoặc một câu xin gợi ý MỚI sau chuỗi "rẻ hơn" (không được chép so_voi_truoc)."""
        chat = self.chat()
        cards = self._recommended(chat, split)
        if not cards:
            return None
        if self.rng.random() < 0.5:
            for _ in range(self.rng.choice([1, 2])):
                msg, _ = self.message(self.rng.choice(S6.GOI_Y_RE_HON[split]), {})
                chat.turn(msg, [b5.goi(so_voi_truoc="re_hon")])
            msg, call = self.rng.choice([self.q_goi_y, self.q_goi_y, self.q_goi_vi, self.q_re])(split)
            return chat.final(msg, [call])
        way, pool = self.rng.choice([("re_hon", S6.RE_HON_GIA), ("dat_hon", S6.DAT_HON_GIA)])
        # mức giá phải hợp lý với thẻ đang thấy: rẻ hơn → không quá món đắt nhất, đắt hơn → trên món đắt nhất
        money = self.rng.choice(S6.GIA_TRAN).format(m=self.amount())
        if (parse_price_range(money).hi > max(c["price"] for c in cards)) != (way == "dat_hon"):
            return None
        msg, roles = self.message(self.rng.choice(pool[split]), {"money": money})
        return chat.final(msg, [b5.goi(gia=roles[MONEY], so_voi_truoc=way)])

    def g_phi_giao_tiep(self, split):
        chat = self.chat()
        msg, call = self.q_phi(split)
        chat.turn(msg, [call])
        kind = self.rng.choices(["km", "luu", "noi"], weights=[50, 30, 20])[0]
        msg, call = self._phi(S6.PHI_TIEP[kind][split], kind, split)
        return chat.final(msg, [call])

    def g_di_ung_tiep(self, split):
        chat = self.chat()
        reason = self.rng.choice(["di_ung", "di_ung", "suc_khoe", "caffeine"])
        dish = self.dish(split, generic_share=0)[0]
        first = [t for t in S6.CHUYEN[reason][split] if "{dish2}" not in t]
        msg, _ = self.message(self.rng.choice(first), {"dish": dish})
        call = {"name": "chuyen_nhan_vien", "args": {"ly_do": reason}}
        chat.turn(msg, [call])
        msg, _ = self.message(self.rng.choice(S6.DI_UNG_TIEP[split]), {"dish": self.dish(split, generic_share=0)[0]})
        return chat.final(msg, [call])

    def g_co_size(self, split):
        chat = self.chat()
        for _ in range(self.rng.choice([1, 2, 2, 3])):
            msg, call = (self._tra_mon_turn if self.rng.random() < 0.6 else self.q_goi_y)(split)
            chat.turn(msg, [call])
        size = self.rng.choice("SML")
        msg, roles = self.message(self.rng.choice(S6.CO_SIZE[split]).replace("{size}", size if self.rng.random() < 0.7 else size.lower()),
                                  {"dish": self.dish(split, generic_share=0)[0]})
        return chat.final(msg, [b5.tra(roles[DISH], "size", size)])

    def g_so_ly(self, split):
        chat = self.chat()
        msg, calls, _ = self.q_tra_mon(split, hoi=self.rng.choice(["gia", "gia", "con_ban", "size"]))
        chat.turn(msg, calls)
        msg, _ = self.message(self.rng.choice(S6.SO_LY[split]).replace("{n}", self.rng.choice(["2", "2", "3", "4", "hai", "ba"])), {})
        return chat.final(msg, [{"name": "chuyen_nhan_vien", "args": {"ly_do": "don_hang"}}])

    # ---- sửa nhỏ nhóm cũ -----------------------------------------------------------------------------
    def q_goi_y(self, split, pool=None, ban_chay=False):
        if pool is None and self.rng.random() < 0.02:
            tpl, args = self.rng.choice(list(S6.CO_DINH.items()))
            return self.message(tpl, {})[0], b5.goi(**args)
        pool = {k: [t for t in v if t not in S6.CO_DINH] for k, v in (pool or S6.GOI_Y).items()}
        return super().q_goi_y(split, pool=pool, ban_chay=ban_chay)

    # ---- ráp --------------------------------------------------------------------------------------
    def build_split(self, split, sizes, near, writes=False) -> list[dict]:
        out, seen = [], set()
        self.script.writes = []
        for group, size in sizes.items():
            n = tries = 0
            self.suggesting = group.startswith("goi_y") or group == "so_sanh_gia"
            while n < size:
                tries += 1
                assert tries < size * 60, f"{group}/{split}: sinh không đủ mẫu ({n}/{size})"
                msgs = getattr(self, f"g_{group}")(split)
                if msgs is None or near(msgs[-2]["content"]):
                    continue
                calls = [c["function"]["arguments"] for c in msgs[-1].get("tool_calls") or []]
                if any(a.get("so_voi_truoc") for a in calls) and not compare.has_compare_word(msgs[-2]["content"]):
                    continue  # gõ sai mất chữ so sánh: lúc chạy app/compare.py sẽ bỏ so_voi_truoc, dạy cũng vô ích
                key = json.dumps(msgs, ensure_ascii=False)
                if key in seen:
                    continue
                seen.add(key)
                out.append({"kind": "call", "group": group, "messages": msgs})
                n += 1
        self.suggesting = False
        return out + (self._writes(split, 0, near) if writes else [])


def sheet_sentences() -> list[str]:
    return [x.strip() for x in SHEETS.read_text(encoding="utf-8").splitlines() if x.strip()]


def val_v5() -> list[dict]:
    rows = check_v5.load(ROOT / "dataset" / "v5" / "val.jsonl")
    for r in rows:
        if r["kind"] == "call":
            r["messages"][0]["content"] = tools.SYSTEM_PROMPT_V2
    return rows


def build(seed: int = SEED) -> dict:
    old_val = val_v5()
    builder = Builder(seed)
    try:
        # val trước, train sau: câu train phải tránh được cả câu val mới
        near_locked = check_v5.near_test()
        sheets = check_v5.near_test(sheet_sentences())
        new_val = builder.build_split("val", {g: TARGETS[g][1] for g in NEW}, lambda t: near_locked(t) or sheets(t))
        said = [r["messages"][-2]["content"] for r in old_val + new_val if r["kind"] == "call"] + sheet_sentences()
        near_val = check_v5.near_test(said)
        train = builder.build_split("train", {g: n for g, (n, _) in TARGETS.items()}, lambda t: near_locked(t) or near_val(t), writes=True)
        builder.rng.shuffle(train)
    finally:
        builder.close()
    train = [{"id": f"t{i:05d}", **r} for i, r in enumerate(train)]
    return {"train": train, "val": old_val + [{"id": f"n{i:05d}", **r} for i, r in enumerate(new_val)]}


def write(out: dict, folder: Path = OUT) -> None:
    folder.mkdir(parents=True, exist_ok=True)

    def dump(name, rows):
        with (folder / name).open("w", encoding="utf-8", newline="\n") as f:
            f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    for split, rows in out.items():
        dump(f"{split}.jsonl", rows)
        sft = []
        for r in rows:
            prompt, completion = render_v5.split(r["messages"], tools.TOOLS_V2 if r["kind"] == "call" else None)
            sft.append({"id": r["id"], "kind": r["kind"], "group": r["group"], "prompt": prompt, "completion": completion.removesuffix("\n")})
        dump(f"{split}_sft.jsonl", sft)
    (folder / "tools.json").write_text(json.dumps(tools.TOOLS_V2, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    manifest = {
        "created": date.today().isoformat(), "seed": SEED, "sizes": {s: len(r) for s, r in out.items()},
        "groups": {s: dict(sorted(Counter(r["group"] for r in rows).items())) for s, rows in out.items()},
        "kinds": {s: dict(Counter(r["kind"] for r in rows)) for s, rows in out.items()},
        "sha": {p.name: b5._sha(p) for p in sorted(folder.glob("*.json*")) if p.name != "manifest.json"},
        "sources": {p: b5._sha(ROOT / p) for p in (
            "datagen/seeds_v5.py", "datagen/seeds_v6.py", "datagen/build_v5.py", "datagen/build_v6.py", "datagen/write_v5.py",
            "datagen/sheet_sentences.txt", "datagen/render_v5.py", "local/qwen3_instruct_2507.jinja", "app/tools.py", "app/writer.py",
            "fixtures/menu_snapshot.json", "data/menu_details.json", "dataset/v5/val.jsonl")}}
    (folder / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")


def check(out: dict, products) -> list[str]:
    """Lỗi của bộ dữ liệu (dùng lại check_v5), cộng nhãn riêng của vòng 2."""
    from app import tastes
    near = check_v5.near_test()
    errs = []
    for split, rows in out.items():
        errs += check_v5.check_split(rows, products, near, tools.SYSTEM_PROMPT_V2)
        for r in rows:
            if r["kind"] != "call":
                continue
            user = r["messages"][-2]["content"]
            for c in r["messages"][-1].get("tool_calls") or []:
                name, a = c["function"]["name"], c["function"]["arguments"]
                if name == "phi_giao_hang" and a.get("km") and delivery.parse_km(a["km"]) is None:
                    errs.append(f"{r['id']} km không đọc được: {a}")
                if r["group"] == "goi_y_vi" and (not tastes.parse(a["loai"]) or not any(_likes(p, a["loai"]) for p in products)):
                    errs.append(f"{r['id']} vị không món nào khớp: {a}")
                if split == "train" and a.get("so_voi_truoc") and not compare.has_compare_word(user):
                    errs.append(f"{r['id']} lúc chạy sẽ bị coi là chép câu trước: {user!r}")
    return errs


def main() -> None:
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    out = build()
    write(out)
    b = Builder()
    products = b.products
    b.close()
    for split, rows in out.items():
        print(split, json.dumps(check_v5.stats(rows, products), ensure_ascii=False))
    errs = check(out, products)
    for split, rows in out.items():
        errs += check_v5.check_sft(rows, check_v5.load(OUT / f"{split}_sft.jsonl"), tools.TOOLS_V2)
    print(f"{len(errs)} lỗi" if errs else "OK: train + val qua kiểm tra")
    for e in errs[:40]:
        print("  " + e)
    sys.exit(bool(errs))


if __name__ == "__main__":
    main()
