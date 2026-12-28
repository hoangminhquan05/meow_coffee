"""Bộ câu kiểm tra cố định cho gợi ý món: phát lại câu khách + lời gọi công cụ THẬT của meow-tools-v2 đã ghi 27/12/2026 qua app,
không cần model. Chạy sau mỗi lần sửa code gợi ý.

bo_cau_goi_y.json: menu lúc ghi; mỗi phiên có các lượt (khách, lời gọi công cụ thô) và đáp án viết tay trước khi sửa code.
Nguồn (nhom): "0." buổi khách giả · "1."–"11." 110 câu AI viết · "lạ đợt 1 / 2" 90 câu AI viết, mở ra sau khi khóa code · còn lại 44 câu
tự viết để thử chỗ dễ nhầm. KHÔNG có câu của người thật.
Đáp án là điều kiện khách muốn, ví dụ "loai:trà,nong,<25,-co:sả"; "moi" = không lặp món vừa gợi ý; "|" = một trong hai.
Món được phép tính từ menu bằng bộ lọc riêng dưới đây, không dùng recommend.py.
"loi" = câu biết là còn sai (model hiểu sai). Câu nào hết sai thì xóa "loi" của câu đó.
"""
import json
import re
import unicodedata
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import history, tools
from app.llm import Decision
from app.main import Deps, create_app
from app.menu import Menu, with_fruit_tea

DATA = json.loads((Path(__file__).parent / "bo_cau_goi_y.json").read_text("utf-8"))
MENU, SOLD = DATA["menu"], DATA["ban_30_ngay"]
# Menu trước khi admin tách danh mục "Trà trái cây", đúng như backend đọc từ Firestore lúc đó: đáp án phải giống hệt.
OLD_MENU = with_fruit_tea([{**p, "category": "Trà"} if p["category"] == "Trà trái cây" else p for p in MENU])
VI = {"chua": "sour", "ngọt": "sweet", "ít ngọt": "less_sweet", "đắng": "bitter", "béo": "creamy", "thanh": "light"}
OPS = {"<": lambda a, b: a < b, "<=": lambda a, b: a <= b, ">": lambda a, b: a > b, ">=": lambda a, b: a >= b}


def _low(text) -> str:
    return unicodedata.normalize("NFC", str(text)).lower()


def _meets(p: dict, size: str, price: int, rule: str, shown: set) -> bool:
    """Món + size + giá này có đúng một điều kiện của đáp án không."""
    no = rule.startswith("-")
    rule = rule.removeprefix("-")
    if rule in ("nong", "da"):
        return p["temperature"] in ("both", {"nong": "hot", "da": "cold"}[rule])
    if rule in ("S", "M", "L"):
        return size == rule
    if limit := re.fullmatch(r"([<>]=?)(\d+)", rule):
        return OPS[limit[1]](price, int(limit[2]) * 1000)
    kind, _, value = rule.partition(":")
    coffee = any(w in _low(p["ingredients"]) for w in ("cà phê", "espresso"))
    has = {"cf": lambda: coffee,
           "vi": lambda: VI[value] in p["tastes"],
           "co": lambda: any(re.search(rf"(?<!\w){value}(?!\w)", _low(t)) for t in (p["name"], *p["ingredients"])),
           "mon": lambda: p["name"] == value,
           "mon?": lambda: p["name"] == value and value in shown,
           # muốn uống cà phê thì phải có cà phê: món cacao cũng nằm ở danh mục "Cà phê"
           "loai": lambda: coffee if value == "cà phê" else _low(p["category"]) in ({"trà", "trà trái cây"} if value == "trà" else {value})}[kind]()
    return has != no


def allowed(want: str, last: set, before: set) -> dict:
    out = {}
    for option in want.split("|"):
        rules = [r for r in option.split(",") if r and r not in ("re_nhat", "dat_nhat", "tuy")]
        hide = before if "moi_het" in rules else last if "moi" in rules else set()
        rules = [r for r in rules if not r.startswith("moi")]
        out |= {(p["name"], s): v for p in MENU if p["is_available"] and p["name"] not in hide
                for s, v in p["price"].items() if all(_meets(p, s, v, r, before) for r in rules)}
    return out


def grade(want: str, bot: dict, last: set, before: set) -> str | None:
    """None = đúng; còn lại là lý do sai. Đúng món nhưng ít hơn mức có thể không tính là sai."""
    cards = [i for tab in (bot.get("tabs") or {}).values() for i in tab]
    status = bot.get("status")
    if status != "recommend" and want.startswith("tuy"):  # dặn pha chế: hỏi lại, chuyển nhân viên đều được
        return None
    ok = allowed(want, last, before)
    if not ok:
        return None if status in ("clarify", "reply") else f"đáng lẽ báo không có món, lại {status}"
    if status != "recommend":
        return f"đáng lẽ gợi ý, lại {status}: {bot.get('text')}"
    if wrong := [i["name"] for i in cards if ok.get((i["name"], i["size"])) != i["price"]]:
        return f"món sai: {', '.join(wrong)}"
    for word, pick in (("re_nhat", min), ("dat_nhat", max)):
        if word in want and cards[0]["price"] != pick(ok.values()):
            return f"món đầu {cards[0]['price']}, cần {pick(ok.values())}"
    return None


class Replay:
    """Model giả: trả đúng các lời gọi công cụ đã ghi của lượt này."""
    turn: list = []

    def decide(self, _history, _message):
        got = self.turn.pop(0) if len(self.turn) > 1 else self.turn[0]
        if "loi" in got:
            raise tools.BadCall(got["loi"]) if got["loi"].startswith("BadCall") else TimeoutError(got["loi"])
        return Decision(calls=tuple(tools.parse_call(c["name"], c["args"]) for c in got["calls"]), reply=got.get("reply"))


class Sold:
    def counts(self):
        return SOLD


def play(session: dict, menu: list[dict] = MENU) -> list[tuple[dict, str | None, dict]]:
    """[(lượt có đáp án, lý do sai | None, câu trả lời)]"""
    model = Replay()
    client = TestClient(create_app(Deps(menu=Menu(menu, {}), llm=model, verify_uid=lambda t: t, history=history.MemoryHistory(), popular=Sold())))
    last, before, out = set(), set(), []
    for turn in session["luot"]:
        model.turn = list(turn["goi"])
        bot = client.post("/assistant/chat", headers={"Authorization": "Bearer u"},
                          json={"message": turn["khach"], "request_id": uuid.uuid4().hex, "location_skipped": True}).json()
        if turn.get("mong") is not None:
            out.append((turn, grade(turn["mong"], bot, last, before), bot))
        if bot.get("status") == "recommend":
            last = {i["name"] for tab in bot["tabs"].values() for i in tab}
            before |= last
    return out


@pytest.mark.parametrize("session", DATA["phien"], ids=lambda s: s["id"])
@pytest.mark.parametrize("menu", [MENU, OLD_MENU], ids=["tach", "chua_tach"])
def test_recorded_answers(session, menu):
    for turn, wrong, _bot in play(session, menu):
        if turn.get("loi"):
            assert wrong, f"hết sai rồi, xóa \"loi\" của câu này trong bo_cau_goi_y.json: {turn['khach']!r}"
        else:
            assert wrong is None, f"{turn['khach']!r} (cần {turn['mong']}): {wrong}"
