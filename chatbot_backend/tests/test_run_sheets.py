"""scripts/run_sheets.py: đọc phiếu, dựng lại hội thoại trong phiếu, trang chấm không lẫn HTML của khách."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import run_sheets as rs  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.history import MemoryHistory  # noqa: E402
from app.main import Deps, create_app  # noqa: E402

from test_main_tools import call  # noqa: E402


def test_read_answers():
    got = rs.read_answers("\ufeff1. bạc xỉu 30.000 hả\n2) câu hai\ncòn tiếp\n\n16: cuối")
    assert got == {1: "bạc xỉu 30.000 hả", 2: "câu hai còn tiếp", 16: "cuối"}


def test_every_question_is_asked_once_with_the_sheet_history(menu):
    class LLM:
        def __init__(self):
            self.seen = {}

        def decide(self, history, message):
            self.seen[message] = [(t["user"], t["assistant"]) for t in history]
            return call("thong_tin_quan", chu_de="dia_chi")

    questions = {n: f"câu hỏi thử {n}" for n in range(1, 17)}
    for sheet in ("A", "B"):
        llm, memory = LLM(), MemoryHistory()
        deps = Deps(menu=menu, llm=llm, verify_uid=lambda _t: rs.UID, history=memory)
        with TestClient(create_app(deps)) as client:
            rows = rs.ask_all(client, memory, menu.products(), questions, sheet, lambda: None)
        assert [r["n"] for r in rows] == list(range(1, 17))
        assert [len(llm.seen[questions[n]]) for n in (1, 7, 8, 9, 10, 11, 12, 13, 16)] == [0, 0, 1, 2, 3, 1, 2, 3, 0]
        assert llm.seen[questions[10]][1][0] == questions[8]  # lời khách giữ nguyên, câu trả lời theo phiếu
        assert "Dạ, Matcha Latte gồm" in llm.seen[questions[10]][2][1] or sheet == "B"


def test_grading_page_escapes_customer_text(menu):
    row = {"n": 1, "question": "<script>x</script>", "status": "handoff", "text": "__BODY__", "cards": [], "before": []}
    page = rs.render("m", "t", {"N1": [row]}, menu.products())
    assert "<script>x" not in page and "&lt;script&gt;x" in page
    assert page.count('class="q"') == 1
