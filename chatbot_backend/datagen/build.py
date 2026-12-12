"""Ráp dataset: câu gốc (seeds.py) + lỗi gõ (noise.py) + lịch sử hội thoại thật.

Lịch sử dùng ĐÚNG câu trả lời backend sinh ra (app/answers.py trên menu thật chụp sẵn)
và đúng khuôn prompt lúc chạy (app/llm.py: SYSTEM_PROMPT, user_prompt) → train khớp thật.
Cùng SEED → cùng kết quả (tái lập được).
"""

import csv
import hashlib
import json
import random
from datetime import date
from pathlib import Path

from app import answers
from app.catalog import match
from app.llm import SYSTEM_PROMPT, user_prompt
from app.menu import Menu
from app.recommend import Weather, ask_from_intent, parse_budget, recommend
from app.schemas import Intent, checked

from . import seeds
from .noise import Seg, noisy, parse

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / "fixtures" / "menu_snapshot.json"
OUT = ROOT / "dataset"
SEED = 20261209
# Thông tin quán GIẢ chỉ để dựng câu trả lời FAQ trong lịch sử (không phải thông tin thật).
DEMO_SHOP = {"address": "123 Nguyễn Văn Cừ, Quận 5, TP.HCM", "phone": "0901234567",
             "open_time": "07:00", "close_time": "22:00", "online_paused": False}

# Số mẫu (train, val) mỗi nhóm — tổng train 2 660, val 270 (v3: + 500 / 51 mẫu gợi ý món).
TARGETS = {
    "price_size": (220, 22), "price": (140, 14), "sizes": (100, 10),
    "availability": (160, 16), "ingredients": (240, 24), "temperature": (160, 16),
    "faq_address": (70, 7), "faq_phone": (60, 6), "faq_hours": (70, 7),
    "not_menu": (80, 8), "greet": (90, 9), "clarify": (160, 16), "handoff": (250, 25),
    # 10/12/2026: caffeine → handoff (trước đây gán nhầm thành hỏi thành phần)
    "caffeine": (60, 8),
    # hội thoại nhiều lượt (300 / 30)
    "mt_same": (130, 13), "mt_pick": (50, 5), "mt_switch": (60, 6), "mt_long": (30, 3),
    "mt_dangling": (15, 2), "mt_ignore": (15, 2),
    # 11/12/2026 (v3): gợi ý món — 480 câu nhãn recommend + 20 câu hỏi món ngay sau lượt gợi ý
    "rec_basic": (330, 33), "rec_popular": (50, 6),
    "rec_cheaper": (50, 5), "rec_more": (50, 5), "rec_after": (20, 2),
}
REC_SINGLE = ("rec_basic", "rec_popular")
REC_MULTI = ("rec_cheaper", "rec_more", "rec_after")
# Điều kiện được giữ ở câu nối tiếp (popular / cheaper chỉ thuộc về câu nói ra nó).
REC_CARRY = ("size", "temp", "budget_text", "budget_op", "no_coffee", "like")
MENU_GROUPS = ["price_size", "price", "sizes", "availability", "ingredients", "temperature"]
TEMP_GROUPS = ("price_size", "price", "sizes", "availability")  # nhóm được kèm temp
NON_DISH_GROUPS = ["faq_address", "faq_phone", "faq_hours", "greet", "handoff"]
P_HISTORY = 0.2  # tỉ lệ câu 1 lượt kèm lịch sử không liên quan (dạy model bỏ qua lịch sử)


class Builder:
    def __init__(self, seed: int = SEED):
        self.rng = random.Random(seed)
        self.menu = Menu.from_snapshot(SNAPSHOT, shop=DEMO_SHOP)
        self.products = self.menu.products()
        self.names = [p["name"] for p in self.products]
        self.single, self.matching, self.dropped = {}, {}, []
        for name, aliases in seeds.REAL_ALIASES.items():
            assert name in self.names, f"{name} không có trong menu chụp"
            for a in aliases:
                found = [p["name"] for p in match(a, self.products)]
                if name not in found:
                    self.dropped.append(a)
                    continue
                self.matching.setdefault(name, []).append(a)
                if found == [name]:
                    self.single.setdefault(name, []).append(a)
        self.generic = [g for g in seeds.GENERIC_NAMES if len(match(g, self.products)) >= 2]

    # ---- chọn tên món ---------------------------------------------------------------
    def pick_dish(self, split: str, invented_share: float = 0.35):
        """→ (chữ món, tên chuẩn hoặc None nếu không có trong menu, generic?)."""
        r = self.rng.random()
        if r < invented_share:
            pool = seeds.INVENTED_TRAIN if split == "train" else seeds.INVENTED_VAL
            return self.rng.choice(pool), None, False
        if r < invented_share + 0.05 and self.generic:
            return self.rng.choice(self.generic), None, True
        name = self.rng.choice(list(self.matching))
        return self.rng.choice(self.matching[name]), name, False

    def size_phrase(self, size=None):
        size = size or self.rng.choice("SML")
        return self.rng.choice(seeds.SIZE_PHRASES[size]), size

    def temp_phrase(self):
        temp = self.rng.choice(["hot", "cold"])
        return self.rng.choice(seeds.TEMP_PHRASES[temp]), temp

    def money_phrase(self):
        n = self.rng.choice(seeds.MONEY_AMOUNTS)
        fmt = self.rng.choice(seeds.MONEY_FORMATS)
        if "{tens}" in fmt and n % 10:
            fmt = "{n}k"
        text = fmt.format(n=n, tens=n // 10)
        assert parse_budget(text) is not None, text
        return text

    def rec_fill(self, tpl: str) -> tuple[dict, dict]:
        """Điền chỗ trống của câu gợi ý → (fill, nhãn suy ra từ chỗ trống, chưa có budget_text/like)."""
        fill, label = {}, {}
        for slot in ("want", "want_cold", "want_hot"):
            if f"{{{slot}}}" in tpl:
                kind = self.rng.choice(["hot", "cold"]) if slot == "want" else slot[5:]
                fill[slot] = self.rng.choice(seeds.WANT_PHRASES[kind])
                label["temp"] = kind
        for slot, op in (("money", "lt"), ("money_le", "lte")):
            if f"{{{slot}}}" in tpl:
                fill[slot] = self.money_phrase()
                label["budget_op"] = op
        if "{nocf}" in tpl:
            fill["nocf"] = self.rng.choice(seeds.NOCF_PHRASES)
            label["no_coffee"] = True
        if "{like}" in tpl:
            fill["like"] = self.rng.choice(seeds.LIKE_PHRASES)
        if "{size}" in tpl:
            fill["size"], label["size"] = self.size_phrase()
        return fill, label

    def rec_single(self, group: str, split: str, template: str | None = None):
        pool = seeds.REC_TEMPLATES if group == "rec_basic" else seeds.REC_POPULAR
        tpl = template or self.rng.choice(pool[split])
        fill, label = self.rec_fill(tpl)
        msg, roles = self.make_message(tpl, fill)
        label = self._rec_label(label, roles, popular=group == "rec_popular")
        return msg, label, tpl

    @staticmethod
    def _rec_label(label: dict, roles: dict, **flags) -> Intent:
        label = dict(label, action="recommend")
        if "money" in roles:
            label["budget_text"] = roles["money"]
        if "like" in roles:
            label["like"] = roles["like"]
        label.update({k: True for k, v in flags.items() if v})
        intent = Intent(**label)
        assert checked(intent) == intent, label
        if intent.budget_text:
            assert parse_budget(intent.budget_text) is not None, intent.budget_text
        return intent

    def rec_text(self, intent: Intent) -> tuple[str, str]:
        """Câu trả lời gợi ý THẬT của backend (app/recommend.py) — thời tiết / lịch sử mua ngẫu nhiên
        để có đủ dạng câu ("…cho bạn:", "…bán chạy của quán:", câu mời chia sẻ vị trí, câu nới điều kiện)."""
        weather = self.rng.choice([None, Weather(18), Weather(26), Weather(33), Weather(24, True)])
        bought = {p["id"]: 2 for p in self.rng.sample(self.products, self.rng.choice([0, 0, 2]))}
        popular = {p["id"]: n for p, n in zip(self.rng.sample(self.products, 4), (40, 25, 12, 5))}
        r = recommend(self.products, ask_from_intent(intent), weather=weather, purchases=bought,
                      popular=popular)
        return r.status, r.text

    def make_message(self, template, fill, real_name=None, generic=False, fillers=True):
        """Thêm lỗi gõ; tên món thật sau lỗi gõ phải vẫn khớp đúng món (không thì gõ lại)."""
        for attempt in range(12):
            msg, roles = noisy(parse(template, fill), self.rng, fillers=fillers,
                               dish_typo=attempt < 8)
            q = roles.get("dish")
            if q is None or (real_name is None and not generic):
                return msg, roles
            found = [p["name"] for p in match(q, self.products)]
            if (real_name in found) if real_name else len(found) >= 2:
                return msg, roles
        raise RuntimeError(f"Không tạo được câu khớp món cho {template!r} / {fill}")

    # ---- câu 1 lượt -----------------------------------------------------------------
    def single_turn(self, group: str, split: str, template: str | None = None):
        tpl = template or self.rng.choice(seeds.TEMPLATES[group][split])
        fill, label = {}, dict(seeds.GROUP_LABEL[group] or {})
        real, generic = None, False
        if "{dish}" in tpl:
            if group == "not_menu":
                pool = seeds.FOODS + (seeds.INVENTED_TRAIN if split == "train"
                                      else seeds.INVENTED_VAL)
                fill["dish"] = self.rng.choice(pool)
            elif group in ("handoff", "caffeine"):
                fill["dish"] = self.pick_dish(split, invented_share=0.2)[0]
            else:
                fill["dish"], real, generic = self.pick_dish(split)
        if "{dish2}" in tpl:
            fill["dish2"] = self.rng.choice([a for v in self.matching.values() for a in v])
        size = temp = None
        if "{size}" in tpl:
            fill["size"], size = self.size_phrase()
        if "{temp}" in tpl:
            fill["temp"], temp = self.temp_phrase()
        fillers = group not in ("greet", "clarify")
        msg, roles = self.make_message(tpl, fill, real, generic, fillers)

        if group == "not_menu":
            label = {"action": "search_menu", "field": seeds.NOT_MENU_FIELD[tpl]}
        if label.get("action") == "search_menu":
            label["query"] = roles["dish"]
            if group == "sizes" and tpl in seeds.SIZES_WITH_SIZE:
                size = seeds.SIZES_WITH_SIZE[tpl]
            if size and group in ("price_size", "sizes"):
                label["size"] = size
            if temp and group in TEMP_GROUPS:
                label["temp"] = temp
        intent = checked(Intent(**label))
        assert intent.temp == label.get("temp"), (tpl, label)
        assert intent.action == label["action"], (tpl, label)
        return msg, intent, tpl, real

    def pair(self, msg, intent):
        if intent.action == "recommend":
            return {"user": msg, "assistant": self.rec_text(intent)[1]}
        return {"user": msg, "assistant": answers.answer(intent, self.menu)[1]}

    def rec_multi(self, group, split):
        """Lượt gợi ý có thật trước (có món để gợi ý), rồi câu nối tiếp."""
        while True:
            msg1, first, _ = self.rec_single("rec_basic", split)
            status, text = self.rec_text(first)
            if status == "recommend":
                break
        history = [{"user": msg1, "assistant": text}]
        if self.rng.random() < 0.3:  # đôi khi có lượt cũ hơn không liên quan
            history = self.random_history(split, self.rng.randint(1, 2)) + history
        if group == "rec_after":  # hỏi một món cụ thể → search_menu như thường
            msg, intent, _, _ = self.single_turn(self.rng.choice(MENU_GROUPS), split)
            return history, msg, intent
        carry = {k: v for k, v in first.model_dump(exclude_none=True).items() if k in REC_CARRY}
        if group == "rec_cheaper":
            msg, _ = self.make_message(self.rng.choice(seeds.REC_CHEAPER[split]), {})
            return history, msg, self._rec_label(carry, {}, cheaper=True)
        tpl = self.rng.choice(seeds.REC_MORE[split])
        fill, label = self.rec_fill(tpl)
        msg, roles = self.make_message(tpl, fill)
        if "money" in roles:  # số tiền mới thay số cũ
            carry.pop("budget_text", None)
        return history, msg, self._rec_label({**carry, **label}, roles)

    def random_history(self, split, n, groups=None):
        """groups=NON_DISH_GROUPS → lịch sử KHÔNG được nhắc món nào, kể cả câu khách gõ
        (vd "dị ứng sữa uống bạc xỉu được không" → bỏ, không thì câu hỏi lại hết mơ hồ)."""
        no_dish = groups is NON_DISH_GROUPS
        groups = groups or MENU_GROUPS + NON_DISH_GROUPS
        out = []
        while len(out) < n:
            msg, intent, tpl, _ = self.single_turn(self.rng.choice(groups), split)
            if no_dish and "{dish" in tpl:
                continue
            out.append(self.pair(msg, intent))
        return out

    def dish_turn(self, split, single=True):
        """Lượt hỏi về 1 món thật (khớp đúng 1 món) → (pair, intent, tên chuẩn, group)."""
        group = self.rng.choice(MENU_GROUPS)
        for _ in range(50):
            msg, intent, _, real = self.single_turn(group, split)
            if real and (not single or [p["name"] for p in match(intent.query, self.products)]
                         == [real]):
                pair = self.pair(msg, intent)
                assert real in pair["assistant"], pair
                return pair, intent, real, group
        raise RuntimeError("không chọn được món")

    # ---- hội thoại nhiều lượt -------------------------------------------------------
    def followup(self, split, prev: Intent, official: str):
        group = self.rng.choice(list(seeds.FOLLOWUP))
        tpl = self.rng.choice(seeds.FOLLOWUP[group][split])
        fill, size, temp = {}, None, None
        if "{size}" in tpl:
            fill["size"], size = self.size_phrase()
        if "{temp}" in tpl:
            fill["temp"], temp = self.temp_phrase()
        msg, _ = self.make_message(tpl, fill)
        field = "price" if group in ("price_size", "price") else group
        return msg, Intent(action="search_menu", query=official, field=field, size=size,
                           temp=temp)

    def multi_turn(self, group, split):
        if group in ("mt_same", "mt_long"):
            history = self.random_history(split, self.rng.randint(2, 5)) if group == "mt_long" else []
            pair, prev, official, _ = self.dish_turn(split)
            msg, intent = self.followup(split, prev, official)
            return history + [pair], msg, intent

        if group == "mt_switch":
            pair, prev, _, _ = self.dish_turn(split)
            tpl = self.rng.choice(seeds.SWITCH[split])
            dish, real, generic = self.pick_dish(split)
            msg, roles = self.make_message(tpl, {"dish": dish}, real, generic)
            intent = Intent(action="search_menu", query=roles["dish"], field=prev.field,
                            size=prev.size, temp=prev.temp)
            return [pair], msg, intent

        if group == "mt_pick":
            gname = self.rng.choice(self.generic)
            mgroup = self.rng.choice(MENU_GROUPS)
            tpl = self.rng.choice(seeds.TEMPLATES[mgroup][split])
            fill = {"dish": gname}
            if "{size}" in tpl:
                fill["size"], _ = self.size_phrase()
            if "{temp}" in tpl:
                fill["temp"], temp = self.temp_phrase()
            msg1, roles1 = self.make_message(tpl, fill, None, True)
            label = dict(seeds.GROUP_LABEL[mgroup], query=roles1["dish"])
            if "{size}" in tpl and mgroup in ("price_size", "sizes"):
                label["size"] = [k for k, v in seeds.SIZE_PHRASES.items() if fill["size"] in v][0]
            if tpl in seeds.SIZES_WITH_SIZE:
                label["size"] = seeds.SIZES_WITH_SIZE[tpl]
            if "{temp}" in tpl and mgroup in TEMP_GROUPS:
                label["temp"] = temp
            prev = checked(Intent(**label))
            status, text = answers.answer(prev, self.menu)
            assert status == "clarify", text
            listed = [p["name"] for p in match(prev.query, self.products)][:answers.MAX_LISTED]
            typed = [n for n in listed if n in self.single]
            if self.rng.random() < 0.5 or not typed:  # chọn theo thứ tự
                k = self.rng.choice([0, 1])
                msg, _ = self.make_message(self.rng.choice(seeds.PICK_ORDINAL[k][split]), {},
                                           fillers=False)
                query = listed[k]
            else:  # gõ tên món muốn chọn
                name = self.rng.choice(typed)
                msg, roles = self.make_message("{dish}", {"dish": self.rng.choice(
                    self.single[name])}, name, fillers=False)
                query = roles["dish"]
            intent = Intent(action="search_menu", query=query, field=prev.field, size=prev.size,
                            temp=prev.temp)
            return [{"user": msg1, "assistant": text}], msg, intent

        if group == "mt_dangling":  # lịch sử không nhắc món nào → phải hỏi lại
            history = self.random_history(split, self.rng.randint(1, 3), NON_DISH_GROUPS)
            msg, _ = self.make_message(self.rng.choice(seeds.DANGLING[split]), {})
            return history, msg, Intent(action="ask_clarify")

        if group == "mt_ignore":  # câu mới tự đủ nghĩa → bỏ qua món trong lịch sử
            pair, _, _, _ = self.dish_turn(split)
            msg, intent, _, _ = self.single_turn(self.rng.choice(MENU_GROUPS), split)
            return [pair], msg, intent
        raise ValueError(group)

    # ---- ráp ------------------------------------------------------------------------
    def sample(self, group, split):
        if group.startswith("mt_"):
            history, msg, intent = self.multi_turn(group, split)
            tpl = group
        elif group in REC_MULTI:
            history, msg, intent = self.rec_multi(group, split)
            tpl = group
        else:
            if group in REC_SINGLE:
                msg, intent, tpl = self.rec_single(group, split)
            else:
                msg, intent, tpl, _ = self.single_turn(group, split)
            history = []
            if self.rng.random() < P_HISTORY:
                # clarify chỉ được kèm lịch sử KHÔNG nhắc món (không thì câu hết mơ hồ)
                groups = NON_DISH_GROUPS if group == "clarify" else None
                history = self.random_history(split, self.rng.randint(1, 3), groups)
        history = history[-6:]
        return {
            "prompt": [{"role": "system", "content": SYSTEM_PROMPT},
                       {"role": "user", "content": user_prompt(history, msg)}],
            "completion": [{"role": "assistant",
                            "content": intent.model_dump_json(exclude_none=True)}],
            "meta": {"group": group, "template": tpl, "turns": len(history) + 1},
        }

    def build(self):
        splits, seen = {"train": [], "val": []}, set()
        for split, idx in (("val", 1), ("train", 0)):  # val trước để train không trùng val
            for group, counts in TARGETS.items():
                want, tries = counts[idx], 0
                budget = want * 40
                while want and tries < budget:
                    tries += 1
                    row = self.sample(group, split)
                    key = row["prompt"][1]["content"]
                    if key in seen:
                        continue
                    seen.add(key)
                    splits[split].append(row)
                    want -= 1
                assert want == 0, f"thiếu mẫu {split}/{group}"
            self.rng.shuffle(splits[split])
        return splits


def _sha(path_or_text) -> str:
    data = (path_or_text.read_bytes() if isinstance(path_or_text, Path)
            else path_or_text.encode("utf-8"))
    return hashlib.sha256(data).hexdigest()[:16]


def write(splits, builder: Builder):
    OUT.mkdir(exist_ok=True)
    for split, rows in splits.items():
        with (OUT / f"{split}.jsonl").open("w", encoding="utf-8", newline="\n") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    # Bảng duyệt câu gốc (mỗi câu gốc 1 ví dụ không lỗi gõ) + 200 mẫu train ngẫu nhiên.
    rng = random.Random(SEED + 1)
    with (OUT / "review_seeds.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["tập", "nhóm", "câu gốc", "ví dụ", "nhãn"])
        for group, t in seeds.TEMPLATES.items():
            for split in ("train", "val"):
                for tpl in t[split]:
                    fill = {"dish": "trà đào cam sả", "dish2": "bạc xỉu", "size": "size M",
                            "temp": "nóng"}
                    if group == "not_menu":
                        fill["dish"] = "bánh mì"
                    lab = dict(seeds.GROUP_LABEL[group] or {"action": "search_menu",
                               "field": seeds.NOT_MENU_FIELD.get(tpl)})
                    if lab["action"] == "search_menu":
                        lab["query"] = fill["dish"]
                        if "{size}" in tpl and group in ("price_size", "sizes"):
                            lab["size"] = "M"
                        if tpl in seeds.SIZES_WITH_SIZE:
                            lab["size"] = seeds.SIZES_WITH_SIZE[tpl]
                        if "{temp}" in tpl:
                            lab["temp"] = "hot"
                    ex = tpl.format(**fill)
                    w.writerow([split, group, tpl, ex, json.dumps(lab, ensure_ascii=False)])
        demo = {"want": "mát", "want_cold": "mát", "want_hot": "ấm", "money": "30k",
                "money_le": "30k", "nocf": "không cà phê", "like": "trà", "size": "size L"}
        for group, pool in (("rec_basic", seeds.REC_TEMPLATES), ("rec_popular", seeds.REC_POPULAR),
                            ("rec_cheaper", seeds.REC_CHEAPER), ("rec_more", seeds.REC_MORE)):
            for split in ("train", "val"):
                for tpl in pool[split]:
                    lab = {"action": "recommend"}
                    if "{want_hot}" in tpl:
                        lab["temp"] = "hot"
                    elif "{want" in tpl:
                        lab["temp"] = "cold"
                    if "{money}" in tpl:
                        lab.update(budget_text="30k", budget_op="lt")
                    if "{money_le}" in tpl:
                        lab.update(budget_text="30k", budget_op="lte")
                    if "{nocf}" in tpl:
                        lab["no_coffee"] = True
                    if "{like}" in tpl:
                        lab["like"] = "trà"
                    if "{size}" in tpl:
                        lab["size"] = "L"
                    if group == "rec_popular":
                        lab["popular"] = True
                    if group == "rec_cheaper":
                        lab["cheaper"] = True
                    note = " (+ điều kiện lượt trước)" if group in ("rec_cheaper", "rec_more") else ""
                    w.writerow([split, group, tpl, tpl.format(**demo),
                                json.dumps(lab, ensure_ascii=False) + note])
    with (OUT / "review_sample.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["nhóm", "lịch sử (lượt cuối)", "khách hỏi", "nhãn"])
        for r in rng.sample(splits["train"], 200):
            user = r["prompt"][1]["content"]
            hist = json.loads(user.split("\n", 1)[0].removeprefix("Lịch sử gần nhất: "))
            last = f"KH: {hist[-1]['user']} | QUÁN: {hist[-1]['assistant']}" if hist else ""
            w.writerow([r["meta"]["group"], last, user.split("Khách hỏi: ", 1)[1],
                        r["completion"][0]["content"]])

    counts = {s: {} for s in splits}
    for s, rows in splits.items():
        for r in rows:
            g = r["meta"]["group"]
            counts[s][g] = counts[s].get(g, 0) + 1
    manifest = {
        "created": date.today().isoformat(), "seed": SEED,
        "sizes": {s: len(r) for s, r in splits.items()}, "groups": counts,
        "system_prompt_sha": _sha(SYSTEM_PROMPT), "menu_snapshot_sha": _sha(SNAPSHOT),
        "generator_sha": {p.name: _sha(p) for p in sorted((ROOT / "datagen").glob("*.py"))},
        "aliases_dropped": builder.dropped,
        "note": "train/val sinh tự động từ datagen/; test viết tay riêng (test.jsonl).",
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                       encoding="utf-8")
    return manifest


def main():
    b = Builder()
    manifest = write(b.build(), b)
    print(json.dumps({k: manifest[k] for k in ("sizes", "aliases_dropped")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
