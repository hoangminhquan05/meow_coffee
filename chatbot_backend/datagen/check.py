"""Kiểm tra dataset: định dạng, nhãn hợp lệ, quy tắc chép tên món, trùng lặp, thống kê."""

import json
import re
from collections import Counter
from pathlib import Path

from app.catalog import match, normalize
from app.llm import SYSTEM_PROMPT
from app.recommend import parse_budget
from app.schemas import Intent, checked

from .noise import strip_marks

PREFIX = "Lịch sử gần nhất: "
ASK = "\nKhách hỏi: "
MAX_MESSAGE = 300  # bằng ChatRequest.message


def parse_user(content: str) -> tuple[list, str]:
    head, message = content.split(ASK, 1)
    return json.loads(head.removeprefix(PREFIX)), message


def check_row(row: dict) -> list[str]:
    """Trả về danh sách lỗi của một dòng (rỗng = đạt)."""
    errors = []
    try:
        system, user = row["prompt"]
        (assistant,) = row["completion"]
    except (KeyError, ValueError, TypeError):
        return ["sai khung prompt/completion"]
    if system != {"role": "system", "content": SYSTEM_PROMPT}:
        errors.append("system prompt khác app/llm.py")
    if user.get("role") != "user" or not user["content"].startswith(PREFIX) \
            or ASK not in user["content"]:
        return errors + ["tin user sai khuôn user_prompt()"]
    history, message = parse_user(user["content"])
    if not isinstance(history, list) or len(history) > 6 or any(
            set(h) != {"user", "assistant"} for h in history):
        errors.append("lịch sử sai dạng hoặc > 6 cặp")
    if not message.strip() or len(message) > MAX_MESSAGE:
        errors.append("câu hỏi rỗng hoặc dài quá 300 ký tự")
    if assistant.get("role") != "assistant":
        errors.append("completion không phải assistant")
    try:
        intent = Intent.model_validate_json(assistant["content"])
    except ValueError as e:
        return errors + [f"nhãn không parse được: {e}"]
    if checked(intent) != intent:
        errors.append("nhãn thiếu trường bắt buộc (sẽ thành ask_clarify)")
    if assistant["content"] != intent.model_dump_json(exclude_none=True):
        errors.append("nhãn không ở dạng chuẩn (còn null / sai thứ tự / có khoảng trắng)")
    if intent.action == "search_menu":
        sources = [message] + [h["user"] for h in history] + [h["assistant"] for h in history]
        if not any(intent.query in s for s in sources):
            errors.append(f"query {intent.query!r} không chép từ câu hỏi/lịch sử")
    if intent.action == "recommend":
        said = [message] + [h["user"] for h in history]  # chỉ chữ KHÁCH gõ (không lấy câu của quán)
        for name in ("budget_text", "like"):
            value = getattr(intent, name)
            if value and not any(value in s for s in said):
                errors.append(f"{name} {value!r} không chép từ câu khách gõ")
        if intent.budget_text and parse_budget(intent.budget_text) is None:
            errors.append(f"budget_text {intent.budget_text!r} backend không đọc được")
        if intent.cheaper and not any("Dạ" in h["assistant"] for h in history):
            errors.append("cheaper nhưng lịch sử không có lượt trả lời nào")
    return errors


def check_file(path: Path) -> tuple[list[dict], list[str]]:
    rows, errors = [], []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        try:
            row = json.loads(line)
        except ValueError:
            errors.append(f"{path.name}:{n}: không phải JSON")
            continue
        rows.append(row)
        errors += [f"{path.name}:{n}: {e}" for e in check_row(row)]
    return rows, errors


def stats(rows: list[dict], products: list[dict]) -> dict:
    c = Counter()
    for r in rows:
        history, message = parse_user(r["prompt"][1]["content"])
        intent = json.loads(r["completion"][0]["content"])
        c["action:" + intent["action"]] += 1
        if "field" in intent:
            c["field:" + intent["field"]] += 1
        if "size" in intent:
            c["size:" + intent["size"]] += 1
        if "temp" in intent:
            c["temp:" + intent["temp"]] += 1
        for k in ("budget_op", "no_coffee", "like", "cheaper", "popular"):
            if k in intent:
                c[f"rec:{k}" + (f"={intent[k]}" if k == "budget_op" else "")] += 1
        c["có lịch sử" if history else "không lịch sử"] += 1
        letters = re.sub(r"[^\w]", "", message)
        if letters and strip_marks(message) == message:
            c["không dấu"] += 1
        if message != message.lower():
            c["có chữ hoa"] += 1
        if intent["action"] == "search_menu":
            c["query khớp món thật" if match(intent["query"], products)
              else "query món không có"] += 1
    return dict(sorted(c.items()))


def overlap(a: list[dict], b: list[dict]) -> tuple[int, int]:
    """(số prompt trùng y hệt, số câu hỏi trùng sau khi chuẩn hóa)."""
    pa = {r["prompt"][1]["content"] for r in a}
    pb = {r["prompt"][1]["content"] for r in b}
    ma = {normalize(parse_user(r["prompt"][1]["content"])[1]) for r in a}
    mb = {normalize(parse_user(r["prompt"][1]["content"])[1]) for r in b}
    return len(pa & pb), len(ma & mb)
