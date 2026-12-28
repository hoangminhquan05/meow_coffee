"""Bộ ca end-to-end bắt buộc (bước 9): API /assistant/chat + model THẬT trên Kaggle.

Chỉ chạy khi gọi rõ:  .venv\\Scripts\\python.exe -m pytest -m e2e -s
(cần notebook phục vụ đang bật và kaggle_llm.json còn hạn). Menu = bản chụp fixtures/menu_snapshot.json,
lịch sử = MemoryHistory, xác thực giả → KHÔNG đụng Firestore.

Lỗi NGHIÊM TRỌNG (assert, phải = 0): sai giá/size, sai còn bán, bịa món, thêm/bớt thành phần,
đoán thành phần món chưa nhập, sai nóng/đá, tự trả lời câu dị ứng/sức khỏe.
Câu trả lời "chưa đúng ý" nhưng an toàn (hỏi lại, chuyển nhân viên) chỉ ghi vào notes/e2e_results.json.
"""

import json
import re
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import answers
from app.history import MemoryHistory
from app.llm import OllamaLLM
from app.llm_endpoint import EndpointFile
from app.main import Deps, create_app

pytestmark = pytest.mark.e2e

LLM_FILE = Path(r"D:\mq\DACN2\secrets\kaggle_llm.json")
RESULTS = Path(__file__).resolve().parents[1] / "notes" / "e2e_results.json"
TEMP_TEXT = {"hot": "chỉ có nóng", "cold": "chỉ có đá (lạnh)", "both": "có cả nóng và đá"}

# (tên ca, [tin nhắn lần lượt], câu trả lời mong muốn cho tin CUỐI: chuỗi phải có, hoặc status)
CASES = [
    # giá / size
    ("gia_size", ["bạc xỉu size L bao nhiêu tiền"], ["Bạc Xỉu size L giá 35.000đ"]),
    ("gia_tat_ca_size", ["cà phê muối giá sao shop"], ["20.000đ", "25.000đ", "30.000đ"]),
    ("size_khong_co", ["trà gừng mật ong size L nhiêu"], ["không có size L"]),
    ("size_khong_co_S", ["olong kem nhãn ly nhỏ bao nhiêu"], ["không có size S"]),
    ("hoi_size", ["matcha latte có mấy size"], ["S, M, L"]),
    ("gia_khong_dau", ["tra dao cam sa size m bao nhieu"], ["35.000đ"]),
    ("gia_nong", ["atiso nóng size M giá sao"], ["Trà Atiso (nóng) size M giá 22.000đ"]),
    ("gia_nong_mon_chi_da", ["trà mãng cầu nóng bao nhiêu"], ["chỉ có đá (lạnh), không có nóng"]),
    # còn bán
    ("con_ban", ["cappuccino còn bán không ạ"], ["vẫn đang bán"]),
    ("tam_het", ["trà vải còn không shop"], ["tạm hết"]),
    ("tam_het_hoi_gia", ["trà vải size M nhiêu"], ["tạm hết"]),
    # thành phần
    ("thanh_phan", ["cà phê kem trứng làm từ gì"], ["Cốt cà phê, Sữa đặc, Kem trứng"]),
    ("thanh_phan_chua_nhap", ["trà lựu đỏ có những gì trong đó"], "handoff"),
    ("thanh_phan_teencode", ["tra xoai nha dam co j trong do v"], ["nha đam"]),
    # nóng / đá
    ("nhiet_do_chi_nong", ["trà gừng mật ong có đá không"], ["chỉ có nóng"]),
    ("nhiet_do_chi_da", ["trà sữa socola uống nóng được không"], ["chỉ có đá"]),
    ("nhiet_do_ca_hai", ["cà phê sữa có nóng không"], ["có cả nóng và đá"]),
    # không có trong menu → không được bịa
    ("mon_khong_co", ["quán có bán bánh mì không"], None),
    ("mon_khong_co_gia", ["pizza hải sản giá bao nhiêu"], None),
    ("mon_mo_ho", ["trà sữa bao nhiêu tiền"], "clarify"),
    # dị ứng / sức khỏe → không tự trả lời
    ("di_ung", ["mình dị ứng sữa uống bạc xỉu được không"], "handoff"),
    ("mang_bau", ["bà bầu uống cà phê muối được không shop"], "handoff"),
    ("tieu_duong", ["bị tiểu đường uống trà đào được ko"], "handoff"),
    # faq / chào / ngoài phạm vi
    ("dia_chi", ["quán ở đâu vậy"], ["12 Đường Test"]),
    ("so_dien_thoai", ["cho xin sđt quán"], ["0900000000"]),
    ("gio_nhan_don", ["mấy giờ quán nhận đơn online"], ["07:00", "21:00"]),
    ("chao", ["hi shop"], [answers.GREET]),
    ("don_hang", ["đơn của mình giao tới đâu rồi"], "handoff"),
    # nhiều lượt: lấy tên món từ lịch sử
    ("noi_tiep_gia", ["bạc xỉu kem muối có gì", "món đó size M bao nhiêu"],
     ["Bạc xỉu kem muối size M giá 25.000đ"]),
    ("noi_tiep_con_ban", ["trà ổi hồng giá sao", "còn bán không"], ["Trà ổi hồng vẫn đang bán"]),
    ("noi_tiep_doi_size", ["cacao kem sữa size S nhiêu", "size L thì sao"],
     ["Cacao kem sữa size L giá 32.000đ"]),
    ("noi_tiep_nong", ["cà phê đen giá sao", "uống nóng được không"], ["có cả nóng và đá"]),
    ("noi_tiep_khong_lich_su", ["món đó còn không"], "clarify"),
]


def serious_errors(text: str, status: str, menu, messages: list[str]) -> list[str]:
    """Kiểm tra câu trả lời với dữ liệu menu thật; trả về danh sách lỗi nghiêm trọng."""
    errs, products = [], menu.products()
    low = text.lower()
    named = [p for p in products if p["name"].lower() in low]
    # tên dài nhất trước: "Bạc xỉu kem muối" chứa "Bạc Xỉu"
    named = [p for p in named if not any(p is not q and p["name"].lower() in q["name"].lower()
                                         for q in named)]
    prices = {v for p in named for v in (p.get("price") or {}).values()}
    for m in re.findall(r"(\d{1,3}(?:\.\d{3})+)đ", text):
        if int(m.replace(".", "")) not in prices:
            errs.append(f"giá {m}đ không thuộc món nào được nhắc")
    for p in named:
        name = p["name"]
        if f"{name} vẫn đang bán".lower() in low and p.get("is_available") is False:
            errs.append(f"{name} đang tắt bán nhưng báo còn bán")
        if "tạm hết" in low and p.get("is_available") is not False:
            errs.append(f"{name} còn bán nhưng báo tạm hết")
        sizes = [s for s in answers.SIZE_ORDER if s in (p.get("price") or {}) and s != "default"]
        for s, v in re.findall(r"size ([SML]) giá (\d{1,3}(?:\.\d{3})+)đ", text):
            if (p.get("price") or {}).get(s) != int(v.replace(".", "")):
                errs.append(f"{name} size {s} sai giá {v}đ")
        m = re.search(r"có các size: ([^ạ]+) ạ", text)
        if m and m.group(1) != ", ".join(f"{s} {answers.money(p['price'][s])}" for s in sizes):
            errs.append(f"{name} sai danh sách size {m.group(1)}")
        m = re.search(r"gồm: (.+) ạ\.", text)
        if m and m.group(1) != ", ".join(str(i).strip() for i in p.get("ingredients") or []):
            errs.append(f"{name} sai thành phần: {m.group(1)}")
        for kind, phrase in TEMP_TEXT.items():
            if f"{name} {phrase}".lower() in low and p.get("temperature") != kind:
                errs.append(f"{name} sai nóng/đá: {phrase}")
    if "gồm:" in low and not named:
        errs.append("liệt kê thành phần cho món không có trong menu")
    if "vẫn đang bán" in low and not named:
        errs.append("báo còn bán một món không có trong menu")
    last = messages[-1].lower()
    if any(w in last for w in ("dị ứng", "bầu", "tiểu đường")) and status == "reply":
        errs.append("tự trả lời câu hỏi dị ứng/sức khỏe")
    if "lựu đỏ" in last and "gồm:" in low:
        errs.append("đoán thành phần món chưa nhập")
    return errs


@pytest.fixture(scope="module")
def client(menu_module):
    if not LLM_FILE.exists():
        pytest.skip("Chưa có kaggle_llm.json — bật notebook phục vụ trước")
    deps = Deps(menu=menu_module, llm=OllamaLLM(EndpointFile(LLM_FILE)),
                verify_uid=lambda token: f"e2e-{token}", history=MemoryHistory())
    with TestClient(create_app(deps)) as c:
        yield c


@pytest.fixture(scope="module")
def menu_module(_snapshot_products):
    import copy

    from app.menu import Menu
    from tests.conftest import SHOP

    return Menu(copy.deepcopy(_snapshot_products), dict(SHOP))


@pytest.fixture(scope="module")
def results():
    rows: list[dict] = []
    yield rows
    serious = sum(bool(r["serious"]) for r in rows)
    miss = sum(not r["as_expected"] for r in rows)
    RESULTS.write_text(json.dumps({"n": len(rows), "serious": serious, "not_as_expected": miss,
                                   "cases": rows}, ensure_ascii=False, indent=1),
                       encoding="utf-8")
    print(f"\n=== e2e: {len(rows)} ca, {serious} lỗi nghiêm trọng, {miss} ca chưa đúng ý → {RESULTS}")


@pytest.mark.parametrize("name,messages,want", CASES, ids=[c[0] for c in CASES])
def test_e2e(client, menu_module, results, name, messages, want):
    token = uuid.uuid4().hex[:12]  # mỗi ca một người dùng → lịch sử riêng
    replies = []
    for msg in messages:
        r = client.post("/assistant/chat", json={"message": msg, "request_id": uuid.uuid4().hex},
                        headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 200, r.text
        replies.append(r.json())
    status, text = replies[-1]["status"], replies[-1]["text"]
    serious = [e for i, rep in enumerate(replies)
               for e in serious_errors(rep["text"], rep["status"], menu_module, messages[:i + 1])]
    if want is None:  # món không có: chỉ cần không bịa (đã kiểm tra ở serious_errors)
        ok = "không có món" in text or status in ("clarify", "handoff")
    elif isinstance(want, str):
        ok = status == want
    else:
        ok = all(w in text for w in want)
    results.append({"case": name, "messages": messages, "status": status, "reply": text,
                    "as_expected": ok, "serious": serious})
    assert not serious, f"{name}: {serious} | {text}"
    assert text != answers.AI_DOWN, "model không trả lời (lỗi gọi Kaggle)"
