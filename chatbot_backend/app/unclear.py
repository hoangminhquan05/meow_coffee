"""Câu không rõ nghĩa → hỏi lại MỘT câu ngắn có lựa chọn cụ thể, không đoán. Code quyết định khi nào hỏi, không phải model.

1. Chữ không dấu có hai nghĩa khác hẳn ("chi nghen", "moi mo")      → two_meanings(), hỏi TRƯỚC khi gọi model.
   Riêng "tra dao co chua" (có vị chua / đã có chưa): trả lời luôn cả hai ý → co_chua().
2. Tên món khớp nhiều món ("ca phe gia sao")                        → which(), câu hỏi do answers._find viết.
3. Model không chọn công cụ nào mà câu không phải chào / cảm ơn     → after().

Câu hỏi lưu cùng lượt trong lịch sử (`question`). Lượt sau resolve() ghép câu trả lời với câu cũ; vẫn chưa rõ → give_up(): đưa thẻ
món, chuyện sức khỏe thì chuyển nhân viên. Không hỏi lần hai.
"""

import re
import unicodedata
from dataclasses import dataclass

from . import answers, catalog, ordinals, said
from .catalog import expand, normalize, same_word
from .llm import Decision
from .tools import parse_call

GIVE_UP = "Dạ, mình vẫn chưa rõ ý bạn. Bạn xem thử các món này nhé, cần thêm gì thì bấm \"Chat với nhân viên\" giúp mình ạ:"
NEED = "Dạ, bạn cần gì ạ: xem gợi ý món, hỏi giá món, hay hỏi giờ mở cửa và địa chỉ quán?"
LOOKUPS = {"tra_mon", "thong_tin_quan", "phi_giao_hang"}


@dataclass(frozen=True)
class Question:
    text: str
    data: dict  # lưu trong lịch sử: {"kind", …}


# ---- 1. chữ không dấu có hai nghĩa ------------------------------------------------------------

_YES_NO = "Bạn trả lời \"có\" hoặc \"không\" giúp mình nhé."
# chữ hai nghĩa → (câu hỏi, chữ thay vào câu cũ khi khách trả lời "không"). "Có" hoặc vẫn chưa rõ → chuyển nhân viên.
_HEALTH = {
    "nghen": (f"Dạ, có phải bạn đang nói tới ốm nghén không ạ? {_YES_NO}", "nhé"),
    "moi mo": (f"Dạ, có phải bạn nói mới mổ (phẫu thuật) không ạ? {_YES_NO}", "mới mở"),
    "vua mo": (f"Dạ, có phải bạn nói vừa mổ (phẫu thuật) không ạ? {_YES_NO}", "vừa mở"),
    "gia yeu": (f"Dạ, có phải bạn hỏi cho người già yếu không ạ? {_YES_NO}", "giá rẻ"),
    "noi do": (f"Dạ, có phải bạn bị nổi đỏ sau khi uống không ạ? {_YES_NO}", "nơi đó"),
}
# "nghen" cuối vế là "nhé", trừ khi đứng sau chị / bị / đang / ốm / vợ hoặc đứng trước chữ nói về ăn uống, thời gian mang thai.
# chỉ hỏi khi đứng cuối vế hoặc trước chữ nói về ăn uống, thời gian; "quán mới mở hả", "vừa mở app" đã rõ
_MO = re.compile(r"(?<!quan )(?<!shop )(?<!tiem )(?<!nhanh )(?<!hang )(?<!\w)(?:moi|vua) mo"
                 r"(?= (?:xong|uong|an|nen|thi|co|duoc|dc|r|roi|hom|\d+ (?:ngay|tuan|thang)|may (?:ngay|tuan|thang))(?!\w)| ?[,.;?!]| ?$)")
_ASK_IF = {
    # "địa chỉ nghen", "là chi (= gì) nghen", "món đắng nghen", "gồm những gì vô nghen"
    "nghen": re.compile(r"(?<!\w)(?:(?:(?<!dia )(?<!la )(?<!chon )(?<!theo )chi|bi|(?<!dang )(?<!mon )(?<!vi )dang|om|(?<!gi )vo|vk) nghen(?!\w)"
                        r"|nghen (?:uong|an|qua|lam|nang|nen|thi|co|duoc|dc|(?:may|\d+) (?:thang|tuan))(?!\w))"),
    "moi mo": _MO, "vua mo": _MO,
    "gia yeu": re.compile(r"(?<!cai )(?<!cho )(?<!lay )(?<!co )(?<!\w)gia yeu(?! (?:thuong|qua|nhat)(?!\w))(?!\w)"),  # "cho cái giá yêu đi"
    "noi do": re.compile(r"(?<!\w)(?:uong|an)(?!\w).*(?<!\w)noi do(?!\w)|(?<!\w)noi do (?:uong|an|nguoi|mat|tay|khap)(?!\w)|(?<!\w)bi noi do(?!\w)"),
}
_NHE = re.compile(r"(?<!\w)(?:cho|giup|gium|dum|voi|cua|di|chao|on|nha|nhe) (?:chi|vo|vk) nghen(?!\w)")  # "lấy cho chị nghen"
_BYE = re.compile(r"(?<!\w)(?:cam on|cam un|thanks?|tks|chao|hello|hi|alo|bye|tam biet|hen gap|hen hom|thoi .*(?:di|ve))(?!\w).*nghen(?: \w+)?\W*$")
_ACCENTED = {"chi": "chị", "bi": "bị", "dang": "đang", "om": "ốm", "vo": "vợ"}  # "món đắng nghen", "trà bí nghen" đã rõ là "nhé"
_CO_CHUA = re.compile(r"(?<!da )(?<!\w)co chua(?=(?: (?:a|vay|v|shop|ban|nhi|ha))?\W*$)")


def _lower(message: str) -> str:
    return " ".join(unicodedata.normalize("NFC", message).lower().split())


def _plain(message: str) -> str:
    """Bỏ dấu, trừ chữ có dấu mà bỏ đi thì thành chữ khác hẳn: "đắng" không thành "dang"."""
    def word(m):
        bare = normalize(m[0])
        return "_" if bare in _ACCENTED and m[0] not in (bare, _ACCENTED[bare]) else bare
    return re.sub(r"\w+", word, _lower(message))


def two_meanings(message: str, products: list[dict]) -> Question | None:
    typed, text = _lower(message), _NHE.sub(" ", _plain(message))
    for kind, (ask, _no) in _HEALTH.items():  # gõ đủ dấu ("nghén", "giá yêu") thì đã rõ
        if re.search(rf"(?<!\w){kind}(?!\w)", typed) and _ASK_IF[kind].search(text) and not (kind == "nghen" and _BYE.search(text)):
            return Question(ask, {"kind": kind, "message": message})
    return None


def co_chua(message: str, products: list[dict]) -> str | None:
    """"tra dao co chua" gõ không dấu → tên món; None = câu khác. "co chua khong" thì đã rõ là hỏi vị."""
    text = normalize(message)
    if re.search(r"(?<!\w)co chua(?!\w)", _lower(message)) and _CO_CHUA.search(text):
        found = catalog.match(_CO_CHUA.sub("", text), products)
        return found[0]["name"] if len(found) == 1 else None
    return None


# ---- 2. tên món chưa rõ -----------------------------------------------------------------------

_DETAIL = (("gia", "giá", r"gia|bao nhieu|nhieu|nhiu|bn|bao tien|may tien"), ("size", "size", r"size|sz|sai|ly (?:lon|nho|bu)"),
           ("thanh_phan", "thành phần", r"co gi|gom|thanh phan|nguyen lieu|topping"), ("nong_da", "nóng hay đá", r"nong|co da|lanh"),
           ("con_ban", "tình trạng còn bán", r"con (?:khong|ban)|het chua"))
_SIZE = re.compile(r"(?<!\w)(?:(?:size|sz|saiz?) ?(?P<size>[sml])|ly (?P<L>lon|bu)|ly (?P<S>nho))(?!\w)")
# Chữ đi kèm trong câu ngắn ("cái cà phê muối đi shop"), không cho biết là món nào
_FILLER = frozenset("""cai mon ly coc loai cho minh em toi tui anh chi ban shop quan oi a u uh uhm ok da vang nha nhe di do ay kia thoi lay chon hoi
                       xem coi la y muon vay v luon the thi giup gium voi duoc dc nay ne nhi ha size gia sao bao nhieu""".split())


def _dish(text: str, args: list[dict], found: list[str]) -> Question:
    return Question(text, {"kind": "dish", "options": found[:answers.MAX_LISTED], "calls": args})


_THAT = re.compile(r"(?<!\w)(?:cai|mon|ly|loai) (?:do|nay|ay|kia)(?!\w)")
_WHICH_ONE = re.compile(r"(?<!\w)(?:may|ca|cac|nhung|thu|so|dau|cuoi|giua|\d+) ")


def that_one(calls, message: str, recent: list[dict]) -> Question | None:
    """"cai do bao nhieu" ngay sau NHIỀU thẻ món: model lấy đại thẻ đầu → hỏi món nào. Vừa nói về một món thì model hiểu đúng."""
    shown = [d["name"] for d in ordinals.shown_dishes(recent[-1:]) if d.get("name")]
    text = normalize(said._clean(message))
    if len(shown) < 2 or len(calls) != 1 or calls[0].name != "tra_mon" or not _THAT.search(text) or _WHICH_ONE.search(text):
        return None
    if set(normalize(calls[0].args.ten).split()) & set(_words(message)):  # "cái matcha đó"
        return None
    return _dish(f"Bạn muốn hỏi món nào: {', '.join(shown[:answers.MAX_LISTED])}?", [calls[0].args.model_dump(exclude_defaults=True)], shown)


def which(calls, products: list[dict]) -> Question | None:
    """Tên món model tra khớp nhiều món → nhớ các món vừa kể và điều khách đang hỏi (giá, vị…) để ghép câu trả lời."""
    for c in calls:
        found = catalog.match(c.args.ten, products) if c.name == "tra_mon" else []
        if len(found) > 1:
            return _dish("", [x.args.model_dump(exclude_defaults=True) for x in calls if x.name == "tra_mon" and x.args.ten == c.args.ten],
                         [p["name"] for p in found])
    return None


def _words(message: str) -> list[str]:
    return [w for w in re.findall(r"\w+", expand(normalize(said._clean(message)))) if w not in _FILLER]


def _named(words: list[str], names: list[str], same=str.__eq__) -> list[str]:
    """Các tên có đủ mọi chữ khách gõ; đúng nguyên tên thì chỉ tên đó."""
    exact = [n for n in names if normalize(n).split() == words]
    return exact or [n for n in names if words and all(any(same(w, t) for t in normalize(n).split()) for w in words)]


# ---- 3. không nhận ra nhu cầu nào ---------------------------------------------------------------

_SOCIAL = re.compile(r"(?<!\w)(?:chao|hel+o|hi|alo|cam on|cam un|thanks?|tks|bye|tam biet|gap lai|hen|ok|oke|okie|okay|da|vang|u|uh|um|duoc roi|"
                     r"the thoi|khong can|khong co gi|thoi .*(?:di|ve)|haha+|hihi+|tot|gioi|ngon qua|tuyet)(?!\w)|^khong$")
_SOCIAL_REPLY = re.compile(r"(?<!\w)(?:chao|cam on|khong co gi|hen gap|chuc ban)(?!\w)")  # "good morning", "cma on": model hiểu, code không đọc được


def social(message: str, reply: str | None) -> bool:
    """Chào, cảm ơn, tạm biệt, "ok": không có gì để hỏi lại."""
    return _SOCIAL.search(normalize(said._clean(message))) is not None or _SOCIAL_REPLY.search(normalize(reply or "")) is not None


def after(decision: Decision, bad_call: bool, message: str, shown: list[dict], products: list[dict]) -> Question | Decision | None:
    """Model đã chọn xong. Question = chưa rõ, phải hỏi; Decision = code đọc ra được; None = theo model."""
    if decision.calls or not bad_call and social(message, decision.reply):
        return None
    text = normalize(said._clean(message))
    ask = next(((key, label) for key, label, words in _DETAIL if re.search(rf"(?<!\w)(?:{words})(?!\w)", text)), None)
    words, names = _words(message), [p["name"] for p in products if p.get("name") and p.get("is_available", True)]
    kinds = {normalize(str(p["category"])): p["category"] for p in products if p.get("category")}
    if ask is None and " ".join(words) in kinds:  # "tra", "ca phe": xem cả loại
        return Decision(calls=(parse_call("goi_y", {"loai": kinds[" ".join(words)]}),))
    args, found = {"hoi": ask[0]} if ask else {}, _named(words, names)
    if size := _SIZE.search(text):
        args["size"] = size["size"].upper() if size["size"] else size.lastgroup
    if len(found) == 1:
        return Decision(calls=(parse_call("tra_mon", {**args, "ten": found[0]}),))
    if found:
        return _dish(f"Bạn muốn hỏi món nào: {', '.join(found[:answers.MAX_LISTED])}?", [args], found)
    if ask:  # "gia sao": biết hỏi gì, chưa biết món nào
        few = [d["name"] for d in shown if d.get("name")][:3] or names[:3]
        return _dish(f"Dạ, bạn muốn hỏi {ask[1]} của món nào ạ? Ví dụ: {', '.join(few)}.", [args], few)
    return Question(NEED, {"kind": "need"})


# ---- lượt sau: ghép câu trả lời với câu đã hỏi ------------------------------------------------------

_YES = said._YES | frozenset("dung phai roi chuan chinh xac that om nghen bi dang mang thai bau mo nguoi gia yeu noi".split())
_NO = re.compile(r"(?:(?:a|da|o|u|y) )*(?:khong|nham)(?! (?:biet|chac|ro|nho|hieu))(?!\w)")
_BOTH = re.compile(r"(?:ca (?:hai|2|ba|3)|tat ca|het)(?: (?:luon|di|nha|nhe|a))*")


def asked(recent: list[dict]) -> dict | None:
    """Câu hỏi lại ở lượt NGAY trước, đang chờ khách trả lời."""
    return recent[-1].get("question") if recent else None


def only_question(turn: dict) -> bool:
    """Lượt chỉ có câu hỏi lại, không nhắc món nào: không đưa vào lịch sử cho model, model chép lại y nguyên câu hỏi (đo 27/12/2026)."""
    return "question" in turn and "options" not in turn["question"]


def is_health(question: dict | None) -> bool:
    return bool(question) and question["kind"] in _HEALTH


def _staff() -> Decision:
    return Decision(calls=(parse_call("chuyen_nhan_vien", {"ly_do": "suc_khoe"}),))


def _nth(text: str, count: int) -> int | None:
    """"2", "cái đầu", "số 2", "cái sau" → vị trí trong danh sách vừa hỏi."""
    n = int(text) if text.isdigit() else ordinals.parse(text)
    if n == ordinals.LAST or re.fullmatch(r"(?:cai|mon) sau(?: \w+)?", text):
        n = count
    return n - 1 if n is not None and 1 <= n <= count else None


def resolve(question: dict, message: str, products: list[dict]) -> Decision | str | None:
    """Decision = đã rõ, làm luôn; str = câu cũ viết lại cho rõ nghĩa, đưa model; None = chưa trả lời câu vừa hỏi."""
    kind, text = question["kind"], " ".join(re.findall(r"\w+", normalize(said._clean(message))))
    words = text.split()
    if kind in _HEALTH:
        if _NO.match(text):
            return re.sub(rf"(?<!\w){kind}(?!\w)", _HEALTH[kind][1], _lower(question["message"]))
        return _staff() if words and _YES.issuperset(words) else None
    if kind == "need":
        n = _nth(text, 3)
        return None if n is None else Decision(calls=[
            (parse_call("goi_y", {}),), (parse_call("goi_y", {"ban_chay": True}),),
            tuple(parse_call("thong_tin_quan", {"chu_de": c}) for c in ("gio_mo_cua", "dia_chi"))][n])
    options = question["options"]
    if (n := _nth(text, len(options))) is not None:
        chosen = [options[n]]
    elif len(options) <= 3 and _BOTH.fullmatch(text):
        chosen = options
    else:
        chosen = _named(_words(message), options, same_word) or _named(_words(message), [p["name"] for p in products if p.get("name")])
        if len(chosen) != 1:
            return None
    return Decision(calls=tuple(parse_call("tra_mon", {**args, "ten": name}) for name in chosen for args in question["calls"]))


def still_unclear(question: dict, decision: Decision, again: Question | None) -> bool:
    """Khách không trả lời câu vừa hỏi (resolve ra None). Chuyện sức khỏe: chỉ câu tra cứu rõ ràng mới trả lời, còn lại không đoán."""
    if is_health(question):
        return again is not None or not decision.calls or any(c.name not in LOOKUPS for c in decision.calls)
    return again is not None and not is_health(again.data)  # chuyện sức khỏe vừa nhắc tới thì vẫn phải hỏi


def give_up(question: dict, decision: Decision, products: list[dict]) -> Decision:
    """Sức khỏe → nhân viên. Còn lại → thẻ món, đúng loại khách đang hỏi ("cà phê") nếu biết."""
    if is_health(question):
        return _staff()
    kinds = {normalize(str(p.get("category") or "")) for p in products}
    kind = next((c.args.ten for c in decision.calls if c.name == "tra_mon" and expand(normalize(c.args.ten)) in kinds), None)
    return Decision(calls=(parse_call("goi_y", {"loai": kind} if kind else {"ban_chay": True}),))
