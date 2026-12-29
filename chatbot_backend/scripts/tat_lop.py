"""Phát lại nhật ký thử nghiệm (CHAT_DEBUG_LOG=1), tắt từng lớp luật: câu trả lời nào đổi. KHÔNG gọi model.

    .venv\\Scripts\\python.exe scripts\\tat_lop.py [logs\\chat_debug.jsonl] [--menu file.json]

Mỗi lượt được thử riêng: các lượt trước giữ như lúc bật đủ luật, chỉ lượt đang xét tắt một lớp (dòng "tất cả" = tắt hết).
Lớp đổi thứ đưa vào model thì phải hỏi model thật: script đếm vào "cần model thật", không đoán.
Ghi <nhật ký>.tat_lop.csv: câu trả lời khi bật / khi tắt; người chấm điền cột "dung_hon" (bat | tat | nhu_nhau) → cứu / phá.
Câu viết lần 2 của model không phát lại (dùng câu mẫu). Menu nên là menu lúc thu, nếu không sẽ thấy nhiều lượt "lệch nhật ký".
"""

import argparse
import copy
import csv
import json
import logging
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from app import tools  # noqa: E402
from app.debug_log import DEFAULT_PATH, _calls  # noqa: E402
from app.history import MemoryHistory  # noqa: E402
from app.llm import Decision  # noqa: E402
from app.main import LAYERS, Deps, create_app  # noqa: E402
from app.menu import Menu  # noqa: E402

ALL = "tất cả"


class Recorded:
    """Model giả. Lượt gốc: trả lần lượt lời gọi đã ghi. Lượt tắt lớp: chỉ trả khi đầu vào giống hệt lượt gốc."""

    def __init__(self):
        self.left: list[dict] = []
        self.known: dict = {}
        self.missing = False

    def decide(self, past, message):
        key = json.dumps([past, message], ensure_ascii=False, default=str)
        if key not in self.known:
            if not self.left:
                self.missing = True
                raise TimeoutError("chưa ghi lời gọi này")
            self.known[key] = self.left.pop(0)
        got = self.known[key]
        if "loi" in got:
            raise tools.BadCall(got["loi"]) if got["loi"].startswith("BadCall") else TimeoutError(got["loi"])
        return Decision(calls=tuple(tools.parse_call(c["ten"], c["tham_so"]) for c in got["cong_cu"]), reply=got.get("tra_loi"))


class LastCalls:
    calls: list = []

    def write(self, *, calls, **_):
        self.calls = _calls(calls)


def _copy(store: MemoryHistory) -> MemoryHistory:
    new = MemoryHistory()
    new.meta, new.msgs = copy.deepcopy(store.meta), copy.deepcopy(store.msgs)
    return new


def replay(rows: list[dict], menu: Menu) -> tuple[dict, list[dict], int]:
    """({lớp: {"co_tac_dung", "doi", "can_model"}}, các lượt đổi câu trả lời, số lượt phát lại lệch nhật ký)."""
    offs = {**{name: frozenset({name}) for name in sorted(LAYERS)}, ALL: frozenset(LAYERS)}
    model, seen = Recorded(), LastCalls()
    deps = {name: Deps(menu=menu, llm=model, verify_uid=lambda t: t, history=None, off=off, debug_log=seen)
            for name, off in {"": frozenset(), **offs}.items()}
    clients = {name: TestClient(create_app(d)) for name, d in deps.items()}

    def ask(name: str, store: MemoryHistory, message: str) -> dict:
        deps[name].history, model.missing = store, False
        r = clients[name].post("/assistant/chat", headers={"Authorization": "Bearer u"},
                               json={"message": message, "request_id": uuid.uuid4().hex, "location_skipped": True})
        r.raise_for_status()
        body = r.json()
        cards = [f"{i['name']} {i['size']}" for tab in (body.get("tabs") or {}).values() for i in tab]
        return {"trang_thai": body["status"], "cau": body["text"], "the": ", ".join(cards)}

    stats = {name: {"co_tac_dung": 0, "doi": 0, "can_model": 0} for name in offs}
    changed, off_log = [], 0
    talks: dict[str, MemoryHistory] = {}
    waiting: dict[str, list] = {}  # lượt hỏi vị trí: lời gọi model nằm ở dòng này, câu trả lời ở dòng sau
    for row in rows:
        if any("api" in g for g in row["goi_model"]):  # lượt của LLM_MODE=api: khuôn khác, các lớp luật vốn đã tắt
            continue
        who = row["khach"]
        if row["trang_thai"] == "ask_location":
            waiting[who] = [row["goi_model"], row["cac_lop"]]
            continue
        got, fired = waiting.pop(who, [[], []]) if row["dung_lai_cong_cu"] else (row["goi_model"], row["cac_lop"])
        store = talks.setdefault(who, MemoryHistory())
        if row["luot_truoc"] == 0:
            store = talks[who] = MemoryHistory()
        before = _copy(store)
        model.left, model.known = list(got), {}
        on = ask("", store, row["cau_khach"])
        if model.missing or model.left or seen.calls != row["cong_cu"]:  # không dựng lại được lượt này → không đếm
            off_log += 1
            continue
        names = {x["lop"] for x in fired}
        model.left = []
        for name in offs:
            stats[name]["co_tac_dung"] += bool(names & offs[name])
            now = ask(name, _copy(before), row["cau_khach"])
            if model.missing:
                stats[name]["can_model"] += 1
            elif now != on:
                stats[name]["doi"] += 1
                changed.append({"khach": who, "gio": row["gio"], "cau_khach": row["cau_khach"], "lop": name,
                                **{f"bat_{k}": v for k, v in on.items()}, **{f"tat_{k}": v for k, v in now.items()}, "dung_hon": ""})
    return stats, changed, off_log


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    logging.disable(logging.CRITICAL)
    p = argparse.ArgumentParser()
    p.add_argument("log", nargs="?", type=Path, default=DEFAULT_PATH)
    p.add_argument("--menu", type=Path, default=ROOT / "fixtures" / "menu_snapshot.json")
    a = p.parse_args()
    rows = [json.loads(line) for line in a.log.read_text(encoding="utf-8").splitlines() if line.strip()]
    products = json.loads(a.menu.read_text(encoding="utf-8"))
    stats, changed, off_log = replay(rows, Menu(products["products"] if isinstance(products, dict) else products, {}))
    print(f"{len(rows)} dòng nhật ký, {off_log} lượt phát lại lệch nhật ký nên không đếm (menu / món bán chạy khác lúc thu, hoặc code đã đổi)")
    print(f"{'lớp':18}{'có tác dụng':>12}{'tắt thì đổi':>13}{'cần model thật':>16}")
    for name, s in stats.items():
        print(f"{name:18}{s['co_tac_dung']:>12}{s['doi']:>13}{s['can_model']:>16}")
    if changed:
        out = a.log.with_suffix(".tat_lop.csv")
        with out.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(changed[0]))
            w.writeheader()
            w.writerows(changed)
        print(f"Các lượt đổi câu trả lời: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
