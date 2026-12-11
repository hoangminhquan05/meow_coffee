"""Model giả cho pytest — KHÔNG thuộc app (backend chạy thật luôn gọi model fine-tune)."""

import re

from app.answers import CLARIFY, GREET
from app.catalog import normalize
from app.llm import Decision
from app.schemas import Intent
from app.tools import parse_call

_HOI = {"price": "gia", "sizes": "size", "ingredients": "thanh_phan", "temperature": "nong_da",
        "availability": "con_ban"}
_FAQ = {"address": "dia_chi", "phone": "so_dien_thoai", "online_order_hours": "gio_mo_cua"}
_TEMP = {"hot": "nong", "cold": "da"}


def decision_from_intent(intent: Intent) -> Decision:
    """Nhãn cách A (Intent) → Decision cách D. Dùng cho model giả trong test (và đổi nhãn cũ để so sánh)."""
    a = intent.action
    if a == "greet":
        return Decision(reply=GREET)
    if a == "ask_clarify":
        return Decision(reply=CLARIFY)
    if a == "handoff":
        return Decision(calls=(parse_call("chuyen_nhan_vien", {"ly_do": "ngoai_pham_vi"}),))
    if a == "faq":
        return Decision(calls=(parse_call("thong_tin_quan", {"chu_de": _FAQ[intent.faq_topic]}),))
    if a == "search_menu":
        args = {"ten": intent.query, "hoi": _HOI[intent.field], "size": intent.size,
                "nong_da": _TEMP.get(intent.temp)}
        return Decision(calls=(parse_call("tra_mon", args),))
    gia = None
    if intent.budget_text:
        gia = ("tối đa " if intent.budget_op == "lte" else "dưới ") + intent.budget_text
    args = {"gia": gia, "nong_da": _TEMP.get(intent.temp), "khong_ca_phe": bool(intent.no_coffee),
            "loai": intent.like, "size": intent.size, "ban_chay": bool(intent.popular),
            "so_voi_truoc": "re_hon" if intent.cheaper else None}
    return Decision(calls=(parse_call("goi_y", args),))


class FakeLLM:
    """Model GIẢ chỉ dùng trong pytest (luật từ khóa) để test pipeline mà không gọi Kaggle.
    Backend khi chạy LUÔN dùng model thật (app/llm.py: OllamaLLM) — không có công tắc bật model giả.

    Không có trí nhớ hội thoại — câu hỏi nối tiếp ("size nhỏ nhất thì sao") cần model thật.
    """

    STOP = set(
        "gia bao nhieu bn tien co khong ko k da nong lanh uong duoc dc gom nhung gi "
        "thanh phan con het ban mon ly cho minh hoi a vay the nao hay size nhe oi shop "
        "quan loai nay la may ko vui long xin trong chao hi hello alo".split()
    )

    def decide(self, history: list, message: str):
        """Cách D: ý định (luật từ khóa) → lời gọi công cụ như model thật sẽ trả."""
        return decision_from_intent(self.intent(history, message))

    def intent(self, history: list, message: str) -> Intent:
        m = re.sub(r"[^\w\s]", " ", normalize(message))  # bỏ dấu câu: "khong?" → "khong"
        has = lambda *keys: any(re.search(rf"\b{k}\b", m) for k in keys)  # noqa: E731
        if has("di ung", "nhan vien", "khieu nai", r"caf+ei?ne?", r"cafein", "decaf"):
            return Intent(action="handoff")
        greeting = ("xin chao", "chao", "hi", "hello", "alo", "cam on", "thanks", "tam biet",
                    "bye")
        rest = re.sub(r"\b(" + "|".join(greeting) + r"|shop|ban|quan|ad|nha|nhe|nhieu|a)\b",
                      " ", m)
        if has(*greeting) and not rest.strip():
            return Intent(action="greet")
        if has("dia chi", "o dau"):
            return Intent(action="faq", faq_topic="address")
        if has("sdt", "so dien thoai", "hotline"):
            return Intent(action="faq", faq_topic="phone")
        if has("may gio", "gio mo cua", "mo cua", "dong cua"):
            return Intent(action="faq", faq_topic="online_order_hours")
        if (rec := self._recommend(m, has)) is not None:
            return rec

        size = None
        if found := re.search(r"\bsize\s*([sml])\b", m):
            size = found.group(1).upper()
            m = m[: found.start()] + " " + m[found.end():]
        if has("thanh phan", "gom", "co gi"):
            field = "ingredients"
        elif has("size gi", "nhung size", "may size", "co size nao"):
            field = "sizes"
        elif has("nong", "da", "lanh"):
            field = "temperature"
        elif has("con", "het", "con ban"):
            field = "availability"
        else:
            field = "price"
        query = " ".join(w for w in m.split() if w not in self.STOP)
        if not query:
            return Intent(action="ask_clarify")
        return Intent(action="search_menu", query=query, field=field, size=size)

    # Giai đoạn 2 — chỉ để chạy thử API trước khi có model v3. Luật caffeine ở trên đứng TRƯỚC.
    _BUDGET = re.compile(r"\b(duoi|it hon|re hon|toi da|khong qua|do lai|trong khoang)\s+"
                         r"(\d[\d.,]*\s*(?:k|nghin|ngan|chuc|d|dong)?)")
    _LTE = ("toi da", "khong qua", "do lai", "trong khoang")
    _NO_COFFEE = re.compile(r"\b(khong (co )?|khoi |ko |k )(ca phe|cafe|cf|coffee)\b")
    _LIKE = re.compile(r"\b(?:mon|loai|thich|uong) (tra sua|tra|cacao|matcha|tran chau)\b")

    def _recommend(self, m: str, has) -> Intent | None:
        budget = self._BUDGET.search(m)
        no_coffee = bool(self._NO_COFFEE.search(m))
        popular = has("ban chay", "best seller", "bestseller")
        cheaper = has("re hon") and not budget
        asks = has("goi y", "nen uong", "uong gi", "mon nao", "co mon", "tu van")
        if not (asks or budget or popular or cheaper):
            return None
        fields = {}
        if budget:
            fields["budget_text"] = budget.group(2).strip()
            fields["budget_op"] = "lte" if budget.group(1) in self._LTE else "lt"
        # bỏ cụm ngân sách trước: "tối đa" bỏ dấu thành "toi da" → chữ "da" không phải "đá"
        rest = re.sub(r"\btoi da\b", " ", self._BUDGET.sub(" ", m))
        word = lambda *keys: any(re.search(rf"\b{k}\b", rest) for k in keys)  # noqa: E731
        if word("mat", "da", "lanh", "giai nhiet"):
            fields["temp"] = "cold"
        elif word("nong", "am", "am bung"):
            fields["temp"] = "hot"
        if no_coffee:
            fields["no_coffee"] = True
        elif like := self._LIKE.search(m):
            fields["like"] = like.group(1)
        if popular:
            fields["popular"] = True
        if cheaper:
            fields["cheaper"] = True
        return Intent(action="recommend", **fields)
