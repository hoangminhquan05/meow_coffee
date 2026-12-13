"""Câu chỉ chọn số thứ tự ("số 2", "món thứ 2", "cái đầu tiên") ngay sau thẻ gợi ý → code lấy đúng món, không hỏi model.

Model hay hiểu "số 2" thành xin món rẻ hơn (app thật 12/12/2026). Chỉ nhận khi CẢ CÂU là số thứ tự: "2 ly", "cho 2 người",
"số 2 còn không" → None, để model xử lý như thường.
"""

import re
from dataclasses import replace

from .catalog import normalize

_WORDS = {"mot": 1, "nhat": 1, "hai": 2, "nhi": 2, "ba": 3, "bon": 4, "tu": 4, "nam": 5, "sau": 6, "bay": 7, "tam": 8,
          "chin": 9, "muoi": 10}
_NUM = r"(?P<n>\d{1,2}|" + "|".join(_WORDS) + ")"
_BEFORE = r"(?:(?:da|a|u|uh|uk|ok|oke|the|vay|con|thoi|cho|lay|chon|xem|hoi|minh|toi|em|anh|chi|ban|shop|ad|quan|oi) )*"
_AFTER = r"(?: (?:di|nhe|nha|nhen|a|oi|shop|ad|ban|em|do|ay|kia|nay|nhi|ha|the|vay|luon|thi sao|sao))*"
_THING = r"(?:mon|cai|ly|em|thang)"
_PICK = re.compile(_BEFORE + "(?:" + "|".join([
    rf"(?:{_THING} )?so {_NUM}",  # số 2, món số hai
    rf"{_THING} thu {_NUM.replace('?P<n>', '?P<m>')}",  # món thứ 2 ("thứ 2" đứng một mình có thể là ngày)
    r"mon (?P<k>\d{1,2})",  # món 2 (không nhận "món ba", "món năm": trùng tên khác khi bỏ dấu)
    rf"(?P<first>(?:{_THING} )?dau tien|{_THING} dau)",
    rf"(?P<last>(?:{_THING} )?cuoi cung|{_THING} cuoi)",
    rf"(?P<mid>{_THING} (?:(?:o|nam|chinh) )*giua)",
]) + ")" + _AFTER)

LAST, MIDDLE = -1, -2
# "cái giữa" nằm trong câu dài hơn ("cái giữa có gì vậy"). "giữa trưa nắng", "giữa A và B" không tính.
_MIDDLE = re.compile(rf"\b(?:{_THING} (?:(?:o|nam|chinh) )*|(?:o|nam|chinh) )giua\b(?! trua)")


def parse(message: str) -> int | None:
    """Số thứ tự khách chọn (1, 2, …; LAST = món cuối, MIDDLE = món giữa); None nếu câu còn nội dung khác."""
    text = " ".join(re.sub(r"[^\w\s]", " ", normalize(message)).split())
    m = _PICK.fullmatch(text)
    if m is None:
        return None
    if m["first"]:
        return 1
    if m["last"]:
        return LAST
    if m["mid"]:
        return MIDDLE
    n = m["n"] or m["m"] or m["k"]
    return _WORDS.get(n) or int(n)


def shown_dishes(recent: list[dict]) -> list[dict]:
    """Thẻ món (product_id, name) của lượt gợi ý gần nhất, đúng thứ tự khách thấy. [] nếu không có, hoặc sau đó trợ lý
    đã hỏi lại "Bạn muốn hỏi món nào: A, B?" — lúc này số thứ tự là của danh sách mới, để model đọc."""
    for turn in reversed(recent):  # recent: cũ → mới
        if turn.get("status") == "recommend" and isinstance(turn.get("constraints"), dict):
            names = {i.get("product_id"): i.get("name") for tab in (turn.get("tabs") or {}).values() for i in tab or []}
            return [{"id": pid, "name": names.get(pid)} for pid in turn["constraints"].get("shown") or []]
        if turn.get("status") == "clarify" and any(t.get("name") == "tra_mon" for t in turn.get("tools") or []):
            return []
    return []


def _middle(shown: list[dict]) -> int | None:
    """Số thứ tự của món giữa; số thẻ chẵn thì không có món giữa."""
    return len(shown) // 2 + 1 if len(shown) >= 3 and len(shown) % 2 else None


def fix_middle(decision, message: str, recent: list[dict], products: list[dict]):
    """"cái giữa có gì trong đó" ngay sau thẻ gợi ý: model hay lấy món đầu (đo 13/12/2026) → thay bằng đúng món giữa.
    Chỉ khi model tra đúng MỘT món; điều khách hỏi (giá, thành phần…) giữ nguyên như model hiểu."""
    if len(decision.calls) != 1 or decision.calls[0].name != "tra_mon":
        return decision
    if not _MIDDLE.search(" ".join(re.sub(r"[^\w\s]", " ", normalize(message)).split())):
        return decision
    shown = shown_dishes(recent)
    n = _middle(shown)
    if n is None:
        return decision
    dish, call = shown[n - 1], decision.calls[0]
    name = next((p["name"] for p in products if p.get("id") == dish["id"] and p.get("name")), dish["name"])
    if not name:
        return decision
    return replace(decision, calls=(replace(call, args=call.args.model_copy(update={"ten": name})),))


def pick(message: str, recent: list[dict], products: list[dict]) -> tuple[str | None, str | None]:
    """(tên món được chọn, None) | (None, câu hỏi lại khi số vượt danh sách) | (None, None) = không phải câu chọn số."""
    n = parse(message)
    shown = shown_dishes(recent) if n is not None else []
    if n == MIDDLE:
        n = _middle(shown)
    if not shown or n is None:
        return None, None
    if n != LAST and not 1 <= n <= len(shown):
        if len(shown) == 1:
            return None, f"Dạ, mình vừa gợi ý 1 món là {shown[0]['name']} thôi ạ. Bạn muốn hỏi món này phải không ạ?"
        return None, f"Dạ, mình vừa gợi ý {len(shown)} món thôi ạ. Bạn muốn hỏi món số mấy (1–{len(shown)}) ạ?"
    dish = shown[n if n == LAST else n - 1]
    name = next((p["name"] for p in products if p.get("id") == dish["id"] and p.get("name")), dish["name"])
    return (name, None) if name else (None, None)
