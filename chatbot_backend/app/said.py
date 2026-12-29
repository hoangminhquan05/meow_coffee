"""Bù vào lời gọi goi_y những điều khách nói rõ trong câu mà model bỏ sót, và đọc câu nói tiếp "món khác" / "bỏ điều kiện nóng".

Đo 27/12/2026 (buổi khách giả + câu AI viết, tests/bo_cau_goi_y.json): model giữ đúng giá, size, nóng/đá nhưng hay bỏ vị thứ hai ("vừa chua vừa ngọt"
→ chỉ "chua"), "không cà phê" và nguyên liệu khách tránh. Dữ liệu train không có câu hai vị, và dạy "món khác" luôn là "rẻ hơn".
Sửa ở đây thì không phải train lại, cũng không gọi model thêm.

Nguyên tắc: chỉ THÊM điều khách nói chắc chắn. Chữ mơ hồ ("chua" không dấu có thể là "chưa") thì để nguyên theo model.
Ngoại lệ duy nhất đi ngược model: khách nói rõ là tránh ("đừng có matcha") mà model lại tìm đúng thứ đó.
"""

import re
import unicodedata
from dataclasses import replace

from . import recommend, tastes
from .catalog import SYNONYMS, expand, normalize
from .compare import _REPEAT
from .llm import Decision
from .tools import parse_call

_NO = re.compile(r"(?<!\w)(?:ko|k|kh|kg|hk|hok|khum|khom|hông|hổng|hong|hem|nỏ|khong|đừng|dung|trừ|tru|ngoài|ngoai|ghét|ghet|ngán|sợ|né|chán|kiêng|chừa)(?!\w)")
# giữa chữ phủ định và thứ khách tránh: "không thích mùi sả", "đừng có bỏ sữa đặc"
_BETWEEN = frozenset("""co chua uong lay dung bo them phai thich ua khoai ham ghien me muon chon dinh do vo duoc la vi mui
                     mon loai cai goi y an kem toi""".split())
_WANT_X = r"(?:thich|ua|khoai|ham|me|muon|uong|an|lay|chon)"
_THING = r"(?:(?:duoc|vi|mon|do|loai|cai|gi|ly|nao) )*"
_TASTE = "(?P<t>chua|ngot|dang|beo|thanh)"
# Chữ chỉ vị nhưng không phải điều khách muốn: "chua cũng được", "không cần ngọt", "thanh hơn là chua", "ngọt quá", "sợ béo"
_NOT_WISH = [re.compile(p) for p in (
    rf"(?:khong )?{_TASTE}(?: (?P=t))? cung (?:duoc|dc|ok|on|khong sao)", rf"(?:khong can|khoi)(?: phai)? {_THING}{_TASTE}", rf"hon la {_THING}{_TASTE}",
    rf"(?<!them )(?<!muon )(?<!thich )(?<!khong ){_TASTE} (?:qua|lam|gat)", r"(?:giam|bi|len) beo|beo (?:phi|len)", r"thanh (?:toan|vien|nien|pho|cong)")]
_AVOID_TASTE = re.compile(rf"khong (?:{_WANT_X} {_THING}|(?:co|bi) (?:vi )?)(?={_TASTE})")
_CANNOT = re.compile(rf"(?:uong |an )?{_TASTE} khong (?:duoc|dc|noi)(?= *(?:$|[^\w\s]))")  # "cô uống chua không được."
_TOO_MUCH = re.compile(rf"khong (?:co |bi )?{_TASTE} (?:qua|gat|lam)")
# chữ riêng lẻ có trong thành phần nhưng không phải nguyên liệu ("1 ít cốt cà phê", "Vải ngâm")
_NOT_ITEM = frozenset("""1 it tuoi bot cot ngam dam rang nguyen chat nhat ban nhiet doi min nuoc duong huong siro mut do hong
                      xanh trai cay beo ngot dang chua thanh dac la""".split())
_CF = "ca phe"
# Đứng sau chữ phủ định trong cùng một vế mà không đọc được rõ ("nay nghỉ cà phê", "không dám đụng cà phê") → không chắc khách muốn
_NEGATED = re.compile(r"(?<!\w)(?:khong|ne|chan|kieng|khoi|bo|het|nghi)(?: (?!(?:ma|nhung|cho|kiem|lay|thi|co|goi|con|chi)(?!\w))\w+){0,4} $")
_MOST = re.compile(r"(?<!\w)(?:(?P<re>re|it tien|thap)|dat|mac|cao(?: tien)?) ?nh[au]t(?!\w)")
# "đừng quá 30 ngàn" mà model chép thiếu chữ "đừng" → thành "trên 30 ngàn"
_NOT_OVER = re.compile(r"(?<!\w)khong (?:co |duoc )?(?:qua|hon|vuot(?: qua)?) (?P<n>\d[\d.,]*(?: ?(?:k|nghin|ngan|ngin|canh|d))?)(?!\w)")
# câu chỉ chỉnh lại lần hỏi trước: "tăng lên 30k cũng được", "quên nói, uống nóng nha", "còn lại cứ như cũ"
_SAME = re.compile(r"(?<!\w)(?:(?:tang|nang|noi|ha|giam)(?: gia)?(?: len| xuong)? ?\d|(?<!an )len \d+k|(?<!tu )van (?:lay|la|uong|trong|muon|ca phe|tra)|nhu cu|quen noi|giu (?:nguyen|v|vay))")


def _clean(message: str) -> str:
    """Chữ thường, gộp chữ kéo dài ("béoo"), mọi cách viết "không" / "cà phê" về một kiểu. Còn nguyên dấu."""
    text = re.sub(r"[^\W\d_]+", lambda m: _REPEAT.sub(r"\1", m[0]), unicodedata.normalize("NFC", message).lower())
    text = re.sub(r"(?<=\d) k(?!\w)", "k", text)  # "20 k" = nghìn
    text = re.sub(r"cà phê|cà fê|caphe|ca phe|" + "|".join(w for w, full in SYNONYMS.items() if full == _CF), "cà phê",
                  re.sub(r"(?<!\w)(chua|ngọt|béo|thanh)\1(?!\w)", r"\1", text))
    return _NO.sub("không", text)


def _sure(text: str, words: str) -> bool:
    """Có ít nhất một lần nhắc tới `words` không nằm sau chữ phủ định. text: đã qua _clean + bỏ dấu."""
    return any(not _NEGATED.search(text[:m.start()]) for m in re.finditer(rf"(?<!\w){words}(?!\w)", text))


def _marked(text: str) -> bool:
    return normalize(text) != " ".join(text.lower().split())


def _taste_words(message: str) -> str:
    """Câu khách, chỉ giữ chữ vị là điều khách muốn / tránh thật."""
    text = _clean(message)
    text = tastes._LOOKALIKE.sub(" ", text)
    text = re.sub(r"(?<!\w)chua (?:toi|tới|den|đến|co|có|biet|biết|qua|quá)(?= \w)", " ", text)  # "chua tới 30k" gõ thiếu dấu "chưa"
    text = re.sub(r"(?<!\w)(?:(?<!vi )(?<!vua )dang|dang(?= ky)|đáng|đảng|đăng)(?!\w)", " ", text)  # "dang" hầu như luôn là "đang"; "đáng thử"
    if not _marked(message):  # không dấu: "chua" có thể là "chưa", "thanh" có thể là "thành" → chỉ nhận khi nói rõ là vị
        text = re.sub(r"(?<!chua )(?<!vi )(?<!vua )(?<!mon )(?<!\w)chua(?! chua)(?!\w)", " ", text)
        text = re.sub(r"(?<!thanh )(?<!vi )(?<!\w)thanh(?! thanh)(?! mat)(?!\w)", " ", text)
    text = _TOO_MUCH.sub(lambda m: ("it " if m["t"] == "ngot" else "khong ") + m["t"], normalize(text))  # "không ngọt quá" = ít ngọt
    text = _AVOID_TASTE.sub("khong ", _CANNOT.sub(lambda m: "khong " + m["t"], text))
    for p in _NOT_WISH:
        text = p.sub(" , ", text)
    return text


def _menu_phrases(products: list[dict]) -> set[tuple[str, ...]]:
    """Mọi cụm 1–3 chữ (còn dấu) trong tên, danh mục, thành phần mà khách có thể nói là không muốn."""
    out = set()
    for p in products:
        for text in (p.get("name"), p.get("category"), *(p.get("ingredients") or [])):
            words = re.findall(r"\w+", unicodedata.normalize("NFC", str(text or "")).lower())
            out |= {tuple(words[i:i + n]) for n in (1, 2, 3) for i in range(len(words) - n + 1) if normalize(words[i]) not in _NOT_ITEM}
    return out - {("nha",)}  # "có chi uống không nha": từ đệm, không phải nha đam


def avoided(message: str, products: list[dict]) -> list[str]:
    """Nguyên liệu / loại món khách nói rõ là không muốn, chữ như trong menu: ["cà phê", "trân châu"]."""
    words = re.findall(r"\w+|[^\w\s]", _clean(message))
    phrases, out, i = _menu_phrases(products), [], 0

    def item(at: int) -> tuple[str, ...] | None:
        """Cụm dài nhất có trong menu bắt đầu ở chữ thứ `at`. Khách gõ có dấu thì phải đúng dấu ("cảm" không phải "cam")."""
        for n in (3, 2, 1):
            typed = words[at:at + n]
            for phrase in phrases if len(typed) == n else ():
                if len(phrase) == n and all(t == w or not _marked(t) and t == normalize(w) for t, w in zip(typed, phrase)):
                    return phrase
        return None

    while i < len(words):
        i += 1
        if words[i - 1] != "không" or words[i:i + 2] == ["phải", "mình"] or "không" in words[max(0, i - 4):i - 1]:
            continue  # "không phải mình không thích cà phê"
        at = i
        while at < len(words) and at < i + 4 and normalize(words[at]) in _BETWEEN and (
                not item(at) or item(at) == ("kem",) and item(at + 1)):  # "khong kem banh flan" = "không kèm bánh flan"
            at += 1
        found = item(at)
        while found:
            end = at + len(found)
            after = [normalize(w) for w in words[end:end + 2]]
            if after[:1] == ["thi"] or after in (["cung", "duoc"], ["cung", "dc"], ["cung", "ok"], ["cung", "khong"]):
                break  # "không có trà sữa thì cho cà phê", "không cà phê cũng được": không phải điều khách tránh
            out.append(" ".join(found))
            found = item(end + 1) if after[:1] and after[0] in ("va", "hay", "hoac", "voi") else None
            at = end + 1
    return list(dict.fromkeys(out))


# ---- câu nói tiếp ---------------------------------------------------------------------------

_PRICE_WORDS = re.compile(r"(?<!\w)(?:re|dat|mac|mem|cao|thap|gia|tien|bot|giam|tang|\d{2,}k?|\dk)(?!\w)")
_MORE = re.compile(r"(?<!\w)(?:"
                   r"(?:mon|cai|ly|loai|thu|vi|gi|j|chi|mo|nao|tra|sua|phe|lua chon) khac(?! (?:nhau|voi|gi))"
                   r"|con (?:(?:mon|cai|ly|loai|vi|thu) )?(?:gi|chi|nao|mo)(?: \w+){0,2} nuak?|con (?:(?:mon|cai|ly|loai|vi|thu) )?(?:gi|chi|nao|mo) (?:khong|k)"
                   r"|con nua (?:khong|k)|con gi(?= ?[?.!,]| ?$)"
                   r"|(?:xem|coi|ke|gui|cho|goi y) them|them (?:vai|may|\d) (?:mon|ly|cai|loai|lua chon)|xem tiep|coi tiep|gui not"
                   r"|doi (?:mon|ly)|ngoai (?:may|hai|ba|\d) (?:mon|ly|cai)|next)(?!\w)")


def wants_more(message: str) -> bool:
    """"còn món nào khác không", "cho xem thêm vài món". "món khác rẻ hơn" thuộc về so_voi_truoc, không tính ở đây."""
    text = re.sub(r"(?<!\w)(?:nào|nao)(?!\w)", "nao", _clean(message))
    if _marked(message):  # "thèm trà", "con", "khắc" ≠ "thêm", "còn", "khác"
        text = re.sub(r"(?<!\w)(?:thèm|con|khắc|đời)(?!\w)", " ", text)
    return _MORE.search(normalize(text).replace("khong khac", " ")) is not None


_UNSET = r"(?:khong can|khoi|khong nhat thiet|bo)(?: (?:phai|dieu kien|yeu cau|tieu chi|cai|vu|phan|vi|muc|uong|loai|mon))*"
_ANY = r"(?: nao| gi| may| bao nhieu)? (?:cung ?|deu ?)+(?:duoc|dc|ok|on|uong duoc|khong sao|chiu)"
_DROP = {
    # "bỏ đá", "bỏ đường", "không cần đá" là dặn pha chế, không phải bỏ điều kiện
    "nong_da": re.compile(rf"{_UNSET} (?:nong|lanh)(?!\w)|bo (?:dieu kien|yeu cau|tieu chi) (?:mon )?da(?!\w)|nong (?:hay|hoac)? ?(?:lanh|da)(?: \w+)?{_ANY}"),
    "size": re.compile(rf"(?:size|kich co|co nao){_ANY}|{_UNSET} size"),
    "gia": re.compile(rf"(?:gia|bao nhieu(?: tien)?){_ANY}|{_UNSET} (?:gia|re|duoi|tam|toi da)(?!\w)|tien (?:nong )?khoi tinh|gia khong quan trong|(?:dat|mac)(?: hon)?(?: mot)?(?: xiu| chut| ti)? cung (?:duoc|dc|dc|ok)"),
    "khong_ca_phe": re.compile(rf"ca phe{_ANY}"),
    **{key: re.compile(rf"(?:khong can|khoi|bo (?:dieu kien|yeu cau|tieu chi|vi|cai|vu))(?: (?:phai|dieu kien|yeu cau|vi|mon))* {word}(?!\w)|(?<!\w){word}(?: {word})? cung (?:duoc|dc) (?:ma )?khong|(?<!\w)vi{_ANY}")
       for word, key in tastes.WORDS.items()},
}


def dropped(message: str) -> set[str]:
    """Điều kiện khách nói là thôi không cần nữa: tên tham số goi_y, hoặc vị ("sour")."""
    text = normalize(_clean(message))
    if re.search(r"(?<!\w)khong (?:uong )?ca phe cung", text):
        text = text.replace("ca phe cung", " ")
    return {key for key, p in _DROP.items() if p.search(text)}


# ---- ghép vào lời gọi goi_y -----------------------------------------------------------------

def _kind(message: str, products: list[dict], no: list[str]) -> list[str] | None:
    """Danh mục khách nhắc trong câu ("cà phê nào không đắng vậy" → ["ca phe"]; "cà phê cũng được mà trà cũng được" → cả hai);
    None nếu không nhắc hoặc nhắc nhiều loại."""
    text = normalize(_clean(message) if _marked(message) else re.sub(r"(?<!\w)tra(?= tien| loi| lai)", " ", _clean(message)))
    kinds = {normalize(str(p.get("category") or "")) for p in products} - {""}
    dishes = {" ".join(normalize(str(p.get("name") or "")).split()[:n]) for p in products for n in (2, 3, None)}
    dishes = {d for d in dishes if d and not any(f"{k} ".startswith(f"{d} ") for k in kinds)}  # "trà trái cây" là danh mục, "trà trái cây nhiệt đới" là món
    for dish in sorted(dishes, key=len, reverse=True):  # "Trà gừng làm mình nhớ hồi nhỏ…": nhắc một món, không phải muốn trà
        text = re.sub(rf"(?<!\w){re.escape(dish)}(?!\w)", " , ", text)
    found, either = [], []
    for name in sorted(kinds, key=len, reverse=True):
        word = rf"(?<!\w){re.escape(name)}(?!\w)"
        found += [name] * _sure(text, rf"{re.escape(name)}(?! cung| thi)")  # "có cà phê cũng được", "trà sữa thì không chê, nhưng…"
        either += [name] * _sure(text, rf"{re.escape(name)}(?= cung (?:duoc|dc|ok)(?!\w))")
        text = re.sub(word, " , ", text)
    found = found or either * (len(either) > 1)
    return found if (len(found) == 1 or found == either) and found and not set(found) & set(no) else None


def _fill(args, message: str, products: list[dict]):
    """Thêm loại món, vị, thứ cần tránh và mức giá khách nói rõ trong câu này mà model chưa ghi hoặc chép thiếu chữ."""
    want_t, avoid_t, want, avoid = before = recommend.like_parts(args.loai)
    said = tastes.parse(text := _taste_words(message))
    add_t = {k for k in set(said.want) - want_t - avoid_t 
             if k == "less_sweet" or any(key == k and _sure(text, word) for word, key in tastes.WORDS.items())} if said else set()
    add_no = set(said.avoid) - avoid_t - want_t if said else set()
    if said:  # vị khách đang phủ định thì không thêm vào điều khách muốn
        add_t -= said.avoid
    if "less_sweet" in want_t | add_t:
        add_t.discard("sweet")
        add_no.discard("sweet")
    if "sweet" in want_t:  # model hiểu là muốn ngọt: tin model
        add_t.discard("less_sweet")
    items = [normalize(x) for x in avoided(message, products)]
    coffee = _CF in items or args.khong_ca_phe
    new_no = [x for x in items if x != _CF and x not in avoid]
    kept = [g for g in ([k for k in group if k not in items] for group in want) if g]
    if not kept and (kind := _kind(message, products, items + avoid + [_CF] * coffee)):
        kept = [kind]
    after = (want_t | add_t, avoid_t | add_no, kept, avoid + new_no)
    update = {}
    if coffee and not args.khong_ca_phe and _CF not in avoid:
        update["khong_ca_phe"] = True
    if after != before:
        update["loai"] = recommend.like_text(*after, products)
    text = normalize(_clean(message))
    if most := _MOST.search(text):  # model hay hiểu thành "bán chạy" hoặc "rẻ hơn món trước"
        update |= {"gia": "rẻ nhất" if most["re"] else "đắt nhất", "so_voi_truoc": None, "ban_chay": False}
    elif limit := _NOT_OVER.search(text):
        update["gia"] = f"không quá {limit['n']}"
    return args.model_copy(update=update) if update else args


# "nóng quá trời", "món giải nhiệt", "38 độ": model được dạy hiểu là món đá, không phải tự thêm
_COLD = re.compile(r"(?<!\w)(?:đá|da|lạnh|lanh|mát|mat|ice|iced|cold|nóng|nong|hầm|ham|nắng|nang|nực|nuc|oi|oi bức|bức|buc|khát|khat|nhiệt|nhiet|độ|do)(?!\w)")


def _made_up_cold(args, message: str, previous: dict | None) -> bool:
    """Model ghi "đá" mà câu này và điều kiện cũ đều không nhắc: thời tiết sẽ bị bỏ qua (trời 19°C vẫn gợi ý món đá)."""
    return args.nong_da == "da" and not (previous and previous.get("temp") == "cold") and not _COLD.search(_clean(message))


def _carry(args, message: str, previous: dict, drop: set[str], products: list[dict]):
    """Câu nói tiếp: giữ điều kiện của lượt gợi ý trước, trừ thứ khách vừa bỏ; thứ khách nói lại thì theo câu này."""
    c = recommend.Constraints(**{k: v for k, v in previous.items() if k in recommend.Constraints.__dataclass_fields__})
    old = {"gia": "đắt nhất" if c.priciest else recommend.price_text(c) or ("rẻ" if c.cheap else None),
           "nong_da": {"hot": "nong", "cold": "da"}.get(c.temp or ""), "size": c.size, "khong_ca_phe": c.no_coffee}
    update = {k: None if k in drop else getattr(args, k) or v for k, v in old.items()}
    want_t, avoid_t, want, avoid = recommend.like_parts(args.loai)
    if drop & {"sweet", "less_sweet"}:
        drop = drop | {"sweet", "less_sweet"}
    old_want_t, old_avoid_t, old_want, old_avoid = recommend.like_parts(c.like)
    if not (want_t | avoid_t) - drop:
        want_t, avoid_t = old_want_t, old_avoid_t
    no = {normalize(x) for x in avoided(message, products)} | ({_CF} if args.khong_ca_phe else set())
    want = want or [g for g in old_want if not no & set(g)]  # đang xem cà phê mà "không uống được cà phê, có gì khác không"
    avoid = avoid + [k for k in old_avoid if k not in avoid and [k] not in want]
    update["loai"] = recommend.like_text(want_t - drop, avoid_t - drop, want, avoid, products)
    update["khong_ca_phe"] = bool(update["khong_ca_phe"]) and [_CF] not in want
    if not _PRICE_WORDS.search(normalize(message)):  # "đừng gợi ý cacao nữa, món khác đi": model ghi nhầm thành rẻ hơn
        update["so_voi_truoc"] = None
    if previous.get("tab") == "popular" and not any(update.values()):
        update["ban_chay"] = True
    return args.model_copy(update=update)


# "có", "ừ bỏ đi", "ok cho mình xem": cả câu chỉ gồm các chữ này → đồng ý với lời mời "bỏ điều kiện … Bạn muốn xem không?"
_YES = frozenset("""co u uh uhm um o ok oke okie okay da vang duoc dc dong y muon bo cho xem coi thu di nha nhe nhen nghe a voi luon cung the thi roi
                    vay do ban shop quan em minh toi tui anh chi""".split())


def _agrees(message: str, previous: dict | None) -> bool:
    words = re.findall(r"\w+", normalize(_clean(message)))
    return bool(previous and previous.get("offer") and words) and _YES.issuperset(words)


def _drops(message: str, previous: dict | None) -> set[str]:
    return {previous["offer"]} if _agrees(message, previous) else dropped(message)


def seen(message: str, args, previous: dict | None) -> tuple[str, ...]:
    """Món đã gợi ý, không đưa lại khi khách xin "món khác" (hỏi mấy lần liên tiếp cũng không lặp)."""
    if not previous or not (wants_more(message) or _agrees(message, previous)) or args.so_voi_truoc and _PRICE_WORDS.search(normalize(message)):
        return ()
    return tuple(previous.get("seen") or previous.get("shown") or ())


def continues(message: str, previous: dict | None) -> bool:
    """Câu chỉ có nghĩa khi đi cùng lần xin gợi ý trước: "còn món nào khác không", "size nào cũng được", "tăng lên 30k cũng được"."""
    return previous is not None and bool(_drops(message, previous) or wants_more(message) or _SAME.search(normalize(_clean(message))))


def _only_avoids(args, message: str, products: list[dict]) -> bool:
    """Cả câu chỉ nói thứ không muốn, không hỏi gì ("mình ko thích chua", "ko lấy cà phê đen nha, đắng lắm") → thêm vào lần hỏi trước."""
    want_t, avoid_t, want, avoid = recommend.like_parts(args.loai)
    return (bool(avoid_t or avoid or avoided(message, products)) and not (want_t or want or args.gia or args.nong_da or args.size or args.ban_chay)
            and re.search(r"(?<!\w)(?:nao|gi|j|chi|goi y|tu van|cho|co)(?!\w)|\?", normalize(_clean(message))) is None)


def complete(decision: Decision, message: str, previous: dict | None, products: list[dict]) -> Decision:
    """previous: ràng buộc của lần xin gợi ý gần nhất, kể cả lần quán không có món (main._asked)."""
    kinds = {normalize(str(p.get("category") or "")) for p in products}

    def fix(c):
        if c.name == "tra_mon" and c.args.hoi == "tat_ca" and expand(normalize(c.args.ten)) in kinds:
            # "cho mình xem trà sữa": tra cả danh mục thì chỉ hỏi ngược được "món nào" → đưa thẻ món
            c = parse_call("goi_y", {"loai": c.args.ten, "size": c.args.size, "nong_da": c.args.nong_da})
        if c.name != "goi_y":
            return c
        args, drop = c.args, _drops(message, previous) if previous else set()
        if _made_up_cold(args, message, previous):
            args = args.model_copy(update={"nong_da": None})
        if previous and (drop or seen(message, args, previous) or _SAME.search(normalize(_clean(message))) or _only_avoids(args, message, products)):
            args = _carry(args, message, previous, drop, products)
        return replace(c, args=_fill(args, message, products))
    calls = decision.calls
    if _agrees(message, previous):  # model không biết món nào đã đưa, hay lặp lại lần hỏi cũ
        calls = (parse_call("goi_y", {}),)
    elif (previous and previous.get("shown") and wants_more(message) and calls
            and all(c.name == "tra_mon" and not set(normalize(c.args.ten).split()) & set(normalize(message).split()) for c in calls)):
        calls = (parse_call("goi_y", {}),)  # "thêm 3 món nữa" mà model đi tra giá các món vừa gợi ý
    return replace(decision, calls=tuple(fix(c) for c in calls))
