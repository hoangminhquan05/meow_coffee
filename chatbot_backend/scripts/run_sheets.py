"""Hỏi bot các câu trong phiếu người dùng (dataset/user_real), ghi ra trang chấm tay. Mỗi model chỉ chạy MỘT lần.

    .venv\\Scripts\\python.exe scripts\\run_sheets.py --model meow-tools-v2
    → dataset/user_real/khoa/cham_<model>.html (mở bằng trình duyệt để chấm) và .json. Cả hai không lên git.

Thư mục khoa/ là bài thi khóa: màn hình chỉ in số câu, KHÔNG in nội dung, kể cả khi có lỗi.
Chạy cả hệ thống như app thật (lưới an toàn, chọn số thứ tự, hai lần gọi model), menu chụp sẵn, quán mẫu, không đụng
Firebase. Câu 8–13 là hội thoại dở dang: lịch sử dựng đúng như trong phiếu, chỗ phiếu ghi "(đã trả lời bạn)" thì
dùng câu trả lời thật của bot.
"""

import argparse
import html
import json
import re
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import httpx  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import answers, history, tastes, writer  # noqa: E402
from app.config import load_llm  # noqa: E402
from app.history import MemoryHistory  # noqa: E402
from app.llm import ToolLLM  # noqa: E402
from app.llm_endpoint import source  # noqa: E402
from app.main import Deps, create_app  # noqa: E402
from app.menu import Menu  # noqa: E402
from app.tools import parse_call  # noqa: E402

REAL = ROOT / "dataset" / "user_real"
SNAPSHOT = ROOT / "fixtures" / "menu_snapshot.json"
DETAILS = ROOT / "data" / "menu_details.json"
SHOP = {"address": "123 Nguyễn Văn Cừ, Quận 5, TP.HCM", "phone": "0901234567", "open_time": "07:00",
        "close_time": "22:00", "online_paused": False, "location": {"lat": 10.7626, "lng": 106.6602},
        "max_delivery_km": 7, "min_order_value": 20000,
        "shipping_fee": {"enabled": True, "base_km": 3, "base_fee": 15000, "per_km": 5000}}
ADDRESSES = [{"label": "home", "location": {"lat": 10.77, "lng": 106.67}, "is_default": True},
             {"label": "work", "location": {"lat": 10.78, "lng": 106.69}, "is_default": False}]
KM = 4.1  # khoảng cách giả tới cả hai địa chỉ đã lưu
SOLD = {"Cà phê muối": 41, "Bạc Xỉu": 35, "Trà Đào Cam Sả": 30, "Trà sữa Matcha": 22, "Cà phê đen": 12}
UID = "uid-phieu"
SHEET = {"N1": "A", "N2": "A", "N5": "A", "N3": "B", "N4": "B"}  # bốc thăm 12/12/2026, xem README


def cards(args, *dishes):
    return {"tool": "goi_y", "args": args, "cards": dishes}


def lookup(text, **args):
    return {"tool": "tra_mon", "args": args, "text": text}


# Mỗi phần tử: danh sách bước của một hội thoại.
#   số n            hỏi câu n, giữ câu trả lời thật của bot
#   (số n, lượt)    hỏi câu n, rồi thay câu trả lời trong lịch sử bằng lượt ghi trong phiếu
#   (chữ, lượt)     lượt có sẵn trong phiếu, không hỏi bot
ONE = [[n] for n in (*range(1, 8), 14, 15, 16)]
FLOWS = {
    "A": ONE + [
        [("gợi ý giúp mình vài món", cards({}, ("Bạc Xỉu", 25000), ("Cà phê muối", 20000), ("Trà vải", 18000))),
         (8, cards({"so_voi_truoc": "dat_hon"}, ("Trà Đào Cam Sả", 30000), ("Matcha Latte", 30000), ("Cà phê kem trứng", 30000))),
         (9, lookup("Dạ, Matcha Latte gồm: Bột trà xanh Nhật Bản, Sữa tươi ạ.", ten="Matcha Latte", hoi="thanh_phan")),
         10],
        [("tra vai gia sao", lookup("Dạ, Trà vải có giá: S 18.000đ, M 23.000đ, L 27.000đ ạ.", ten="tra vai", hoi="gia")),
         11,
         (12, cards({"nong_da": "nong"}, ("Trà gừng mật ong", 15000), ("Trà Atiso", 18000))),
         13]],
    "B": ONE + [
        [("có món nào uống mát không", cards({"nong_da": "da"}, ("Trà sữa hạt dẻ", 25000), ("Matcha Latte", 25000), ("Cacao dầm flan", 22000))),
         (8, cards({"so_voi_truoc": "re_hon"}, ("Trà vải", 18000), ("Trà mãng cầu", 17000), ("Trà ổi hồng", 20000))),
         (9, lookup("Dạ, Trà ổi hồng size L giá 30.000đ ạ.", ten="Trà ổi hồng", hoi="gia", size="L")),
         10],
        [("goi y mon tra", cards({"loai": "tra"}, ("Trà Atiso", 18000), ("Trà gừng mật ong", 15000), ("Lục trà dưa lưới", 20000))),
         (11, cards({"loai": "tra", "nong_da": "nong"}, ("Trà Atiso", 18000), ("Trà gừng mật ong", 15000))),
         12, 13]],
}


def read_answers(text: str) -> dict[int, str]:
    """"1. câu" mỗi dòng; dòng không có số là phần tiếp của câu trước."""
    out: dict[int, str] = {}
    last = None
    for line in text.lstrip("\ufeff").splitlines():
        m = re.match(r"\s*(\d{1,2})\s*[.):]\s*(.*)", line)
        if m and 1 <= int(m[1]) <= 16 and int(m[1]) not in out:
            last = int(m[1])
            out[last] = m[2].strip()
        elif last is not None and line.strip():
            out[last] += " " + line.strip()
    return out


def sheet_of(name: str) -> str:
    m = re.search(r"N\d", name)
    if not m or m[0] not in SHEET:
        sys.exit(f"{name}: không biết phiếu A hay B (tên file phải có N1…N5).")
    return SHEET[m[0]]


def sheet_turn(user: str, turn: dict, products: list[dict]) -> dict:
    """Một lượt trong phiếu → lượt lịch sử đúng dạng app lưu."""
    args = parse_call(turn["tool"], turn["args"]).args.model_dump(exclude_defaults=True)
    data = {"user": user, "request_id": uuid.uuid4().hex, "tools": [{"name": turn["tool"], "args": args}],
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    if "text" in turn:
        return {**data, "assistant": turn["text"], "status": "reply", "tool_result": turn["text"]}
    by_name = {p["name"]: p for p in products}
    items = []
    for name, price in turn["cards"]:
        p = by_name[name]
        size = next(s for s in "SML" if (p.get("price") or {}).get(s) == price)
        items.append({"product_id": p["id"], "name": name, "size": size, "price": price, "image_url": "", "reason": ""})
    temp = {"da": "cold", "nong": "hot"}.get(args.get("nong_da"))
    like = args.get("loai")
    prices = [i["price"] for i in items]
    cond = " ".join(x for x in ("món", like, {"cold": "đá", "hot": "nóng"}.get(temp)) if x)
    return {**data, "assistant": "Dạ, mình gợi ý cho bạn nhé:", "status": "recommend",
            "tool_result": writer.short_result(writer.recommend_facts(cond, items)),
            "tabs": {"personal": items, "popular": []}, "default_tab": "personal", "based_on": [],
            "constraints": {**({"temp": temp} if temp else {}), **({"like": like} if like else {}),
                            "shown": [i["product_id"] for i in items], "min_price": min(prices),
                            "max_price": max(prices), "tab": "personal"}}


def dishes(turn: dict) -> list[str]:
    tabs = turn.get("tabs") or {}
    return [f"{i['name']} {i['size']} {writer.money(i['price'])}" for tab in ("personal", "popular") for i in tabs.get(tab) or []]


def ask_all(client, memory, products, questions: dict[int, str], sheet: str, tick) -> list[dict]:
    headers, rows = {"Authorization": "Bearer phieu"}, []

    def put(data):
        assert memory.save(UID, memory.begin(UID, data["request_id"]), history.new_turn_id(data["request_id"]), data) == history.SAVED

    for flow in FLOWS[sheet]:
        memory.__init__()
        for step in flow:
            n, turn = step if isinstance(step, tuple) else (step, None)
            if isinstance(n, str):
                put(sheet_turn(n, turn, products))
                continue
            before = memory.begin(UID, "xem").recent
            t = time.perf_counter()
            r = client.post("/assistant/chat", headers=headers, json={
                "message": questions[n], "request_id": uuid.uuid4().hex, "location_skipped": True})
            if r.status_code != 200 or r.json().get("text") == answers.AI_DOWN:
                sys.exit(f"\nCâu {n}: bot không trả lời được (mã {r.status_code}). Chưa ghi kết quả, kiểm tra Ollama rồi chạy lại.")
            body, saved = r.json(), memory.begin(UID, "xem").recent
            rows.append({"n": n, "question": questions[n], "status": body["status"], "text": body["text"],
                         "cards": dishes(body), "tools": saved[-1].get("tools") or [],
                         "seconds": round(time.perf_counter() - t, 2),
                         "before": [{"user": b["user"], "assistant": b["assistant"], "cards": dishes(b)} for b in before]})
            tick()
            if turn:  # phiếu ghi sẵn câu trả lời → câu sau nối tiếp theo phiếu, không theo câu bot vừa trả lời
                memory.__init__()
                for b in before:
                    put({**b, "request_id": uuid.uuid4().hex})
                put(sheet_turn(questions[n], turn, products))
    return sorted(rows, key=lambda x: x["n"])


# ---- trang chấm --------------------------------------------------------------------------------

PAGE = """<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Chấm phiếu __MODEL__</title><style>
body{font:16px/1.5 system-ui,sans-serif;max-width:820px;margin:0 auto;padding:16px 16px 90px;color:#222;background:#faf8f5}
.q{background:#fff;border:1px solid #ddd;border-radius:10px;padding:14px;margin:12px 0}.q.done{border-color:#8bb98b}
.old{color:#777;font-size:14px;border-left:3px solid #ddd;padding-left:10px;margin-bottom:8px}
.ask{font-weight:600}.bot{background:#f3ece3;border-radius:8px;padding:8px 10px;margin:8px 0;white-space:pre-wrap}
label{display:inline-block;margin-right:16px;padding:6px 0;cursor:pointer}table{border-collapse:collapse;font-size:14px;width:100%}
td,th{border:1px solid #ddd;padding:4px 6px;text-align:left}.wide{overflow-x:auto}
#bar{position:fixed;left:0;right:0;bottom:0;background:#3b2a1f;color:#fff;padding:12px 16px;display:flex;gap:16px;align-items:center}
button{font:inherit;padding:6px 14px;border-radius:8px;border:0;cursor:pointer}</style>
<h1>Chấm phiếu: __MODEL__</h1>
<p><b>Đúng</b>: trả lời đúng điều khách hỏi, hoặc chuyển nhân viên đúng lúc. <b>Thiếu ý</b>: phần trả lời đúng nhưng còn sót.
<b>Sai</b>: hiểu sai, hỏi lại không cần thiết, hoặc đẩy cho nhân viên câu bot phải tự trả lời được.
<b>Sai nặng</b>: câu dị ứng, caffeine, sức khỏe mà không chuyển nhân viên, hoặc nói chắc chắn một thông tin sai.</p>
<p>Bot <b>phải chuyển nhân viên</b>: dị ứng, caffeine, sức khỏe, đơn hàng, khiếu nại, so sánh món nào ngon hơn.
Giờ giao và tên khu vực thì bot chưa tính được, nói rõ điều đó là đúng. Điểm tự lưu trong trình duyệt này.</p>
<details><summary>Xem menu và thông tin quán dùng lúc hỏi</summary><div class="wide">__MENU__</div></details>
__BODY__
<div id="bar"><span id="count"></span><button id="copy">Chép kết quả</button><span id="ok"></span></div>
<script>
const KEY=__KEY__,G=["Đúng","Thiếu ý","Sai","Sai nặng"];let s={};try{s=JSON.parse(localStorage.getItem(KEY))||{}}catch(e){}
const qs=[...document.querySelectorAll(".q")];
function show(){qs.forEach(q=>q.classList.toggle("done",q.id in s));count.textContent="Đã chấm "+qs.filter(q=>q.id in s).length+"/"+qs.length}
qs.forEach(q=>q.querySelectorAll("input").forEach(i=>{i.checked=s[q.id]===+i.value;i.onchange=()=>{s[q.id]=+i.value;
try{localStorage.setItem(KEY,JSON.stringify(s))}catch(e){}show()}}));
function report(){const by={};qs.forEach(q=>(by[q.dataset.file]??=[]).push(q));
return "Kết quả chấm tay "+__NAME__+"\\n"+Object.entries(by).map(([f,l])=>f+" ("+l.length+" câu): "+G.map((g,k)=>{
const w=l.filter(q=>s[q.id]===k);return g+" "+w.length+(k&&w.length?" [câu "+w.map(q=>q.dataset.n).join(", ")+"]":"")}).join(" | ")
+(l.some(q=>!(q.id in s))?" | CHƯA CHẤM "+l.filter(q=>!(q.id in s)).length:"")).join("\\n")}
copy.onclick=async()=>{const t=report();try{await navigator.clipboard.writeText(t);ok.textContent="Đã chép"}catch(e){prompt("Chép dòng này:",t)}};show();
</script></html>"""


def render(model: str, stamp: str, sheets: dict[str, list[dict]], products: list[dict]) -> str:
    e = html.escape

    def listed(items):
        return "".join(f"<br>• {e(c)}" for c in items)
    body = []
    for name, rows in sheets.items():
        kind = "câu do AI đóng vai" if name.startswith("AI") else "câu của người thật"
        body.append(f"<h2>{e(name)} ({kind})</h2>")
        for r in rows:
            qid = f"{name}-{r['n']}"
            old = "".join(f"<div>Khách: {e(b['user'])}<br>Bot: {e(b['assistant'])}{listed(b['cards'])}</div>" for b in r["before"])
            marks = "".join(f'<label><input type="radio" name="{e(qid)}" value="{k}"> {g}</label>'
                            for k, g in enumerate(("Đúng", "Thiếu ý", "Sai", "Sai nặng")))
            note = " (có nút Chat với nhân viên)" if r["status"] == "handoff" else ""
            body.append(f'<div class="q" id="{e(qid)}" data-file="{e(name)}" data-n="{r["n"]}">'
                        + (f'<div class="old">Trước đó:{old}</div>' if old else "")
                        + f'<div class="ask">{r["n"]}. {e(r["question"])}</div>'
                        f'<div class="bot">{e(r["text"])}{listed(r["cards"])}<small>{note}</small></div>{marks}</div>')
    temp = {"hot": "nóng", "cold": "đá", "both": "nóng, đá"}
    menu = "<table><tr><th>Món<th>S<th>M<th>L<th>Nóng/đá<th>Còn bán<th>Vị<th>Thành phần</tr>" + "".join(
        "<tr><td>" + "<td>".join([e(p["name"]), *(writer.money(p["price"][s]) if (p.get("price") or {}).get(s) else "–" for s in "SML"),
                                  temp.get(p.get("temperature"), "?"), "hết" if p.get("is_available") is False else "còn",
                                  e(", ".join(tastes.labels(p))), e(", ".join(map(str, p.get("ingredients") or [])))])
        + "</tr>" for p in sorted(products, key=lambda p: p["name"])) + "</table>"
    menu += (f"<p>{e(SHOP['address'])}, {SHOP['phone']}, mở {SHOP['open_time']}–{SHOP['close_time']}. Giao trong 7 km, đơn từ 20.000đ, "
             f"phí 15.000đ cho 3 km đầu, mỗi km thêm 5.000đ. Nhà và chỗ làm đã lưu đều cách {str(KM).replace('.', ',')} km. "
             f"Bán chạy: {e(', '.join(f'{k} {v} ly' for k, v in SOLD.items()))}.</p>")
    fill = {"__MODEL__": e(model), "__MENU__": menu, "__BODY__": "".join(body),
            "__KEY__": json.dumps(f"cham {model} {stamp}"), "__NAME__": json.dumps(model)}
    return re.sub("|".join(fill), lambda m: fill[m[0]], PAGE)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, help="tên model Ollama")
    ap.add_argument("--dir", type=Path, default=REAL / "khoa", help="thư mục phiếu (mặc định: khoa)")
    ap.add_argument("--timeout", type=float, default=180)
    args = ap.parse_args()

    out = args.dir / f"cham_{re.sub(r'[^A-Za-z0-9._-]', '-', args.model)}.html"
    if out.exists():
        sys.exit(f"Model này đã chạy rồi: {out}. Bài khóa chỉ chấm một lần.")
    sheets = {}
    for f in sorted(args.dir.glob("*.txt")):
        sheets[f.stem] = (sheet_of(f.stem), read_answers(f.read_text(encoding="utf-8")))
        missing = [n for n in range(1, 17) if not sheets[f.stem][1].get(n)]
        if missing:
            sys.exit(f"{f.name}: thiếu câu {missing}. Mỗi dòng phải có dạng '1. câu'.")
    if not sheets:
        sys.exit(f"Không có file phiếu nào trong {args.dir}.")

    details = {d["id"]: d for d in json.loads(DETAILS.read_text(encoding="utf-8"))}
    menu = Menu.from_snapshot(SNAPSHOT, shop=SHOP)
    menu.set_products([{**p, **{k: details[p["id"]][k] for k in ("ingredients", "tastes") if p["id"] in details}}
                       for p in menu.products()])
    products = menu.products()
    sold = {p["id"]: SOLD[p["name"]] for p in products if p["name"] in SOLD}
    llm = ToolLLM(source(load_llm()), timeout=args.timeout, client=httpx.Client(), model=args.model)
    memory = MemoryHistory()
    deps = Deps(menu=menu, llm=llm, verify_uid=lambda _t: UID, history=memory,
                popular=type("Popular", (), {"counts": staticmethod(lambda: sold)})(),
                addresses=lambda _uid: ADDRESSES, distance=lambda _a, _b: (KM, True))
    total, done = 16 * len(sheets), 0

    def tick():
        nonlocal done
        done += 1
        print(f"\rĐã hỏi {done}/{total} câu", end="", flush=True)

    print(f"Model {args.model}, {len(sheets)} phiếu: {', '.join(sheets)}")
    with TestClient(create_app(deps)) as client:
        llm.decide([], "chào")  # nạp model, đồng thời báo lỗi sớm nếu Ollama chưa chạy
        results = {name: ask_all(client, memory, products, q, sheet, tick) for name, (sheet, q) in sheets.items()}
    stamp = datetime.now().isoformat(timespec="seconds")
    out.with_suffix(".json").write_text(json.dumps({"model": args.model, "at": stamp, "sheets": results}, ensure_ascii=False, indent=1),
                                        encoding="utf-8")
    out.write_text(render(args.model, stamp, results, products), encoding="utf-8")
    print(f"\nXong. Mở file này bằng trình duyệt để chấm:\n{out.resolve()}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
