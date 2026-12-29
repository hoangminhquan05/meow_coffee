"""Vị khách nói trong `loai` ("ngọt", "chua chua", "trà ít ngọt", "không đắng") → vị admin chọn cho món.

Món lưu vị ở `products/{id}.tastes` (xem ProductTaste của app). Món chưa chọn vị không bao giờ khớp: không suy đoán.
Phần còn lại sau khi bỏ chữ chỉ vị ("trà" trong "trà ít ngọt") vẫn so với tên / danh mục / thành phần như cũ.
"""

import re
import unicodedata
from dataclasses import dataclass

from app.catalog import normalize

WORDS = {"chua": "sour", "ngot": "sweet", "dang": "bitter", "beo": "creamy", "thanh": "light"}
# Có chữ giống vị nhưng là tên món / nguyên liệu → không hiểu là vị
NOT_TASTE = re.compile(r"(?<!\w)(sua chua|thanh long|nuoc ngot|banh ngot)(?!\w)")
# Viết có dấu thì rõ ràng không phải vị, nhưng bỏ dấu sẽ trùng ("đang bán chạy" ≠ "đắng", "chưa"/"chứa" ≠ "chua")
_LOOKALIKE = re.compile(r"(?<!\w)(đang|dạng|dáng|chưa|chứa|thành|thánh|bèo)(?!\w)", re.I)
_TASTE = "|".join(WORDS)
_LESS_SWEET = re.compile(r"(?<!\w)((it|bot|giam|khong qua|dung qua)\s+(ngot|duong)|khong\s+duong|ngot it)(?!\w)")
_AVOID = re.compile(rf"(?<!\w)(khong qua|khong|it|bot|dung qua)\s+({_TASTE})(?!\w)")
_WANT = re.compile(rf"(?<!\w)({_TASTE})(?!\w)")
# Chữ đi kèm vị, không mang nghĩa lọc
_FILLER = re.compile(r"(?<!\w)(mon|do uong|do|thuc uong|loai|co|vi|hoi|nhe|diu|ngay|mat|va|ma|nhung|chut|mot|uong)(?!\w)")


# Vị admin chọn → chữ trong câu trả lời, theo thứ tự này
LABELS = {"sweet": "ngọt", "less_sweet": "ít ngọt", "sour": "chua", "bitter": "đắng", "creamy": "béo", "light": "thanh"}


def labels(product: dict) -> list[str]:
    """["chua", "ngọt"…] của món; [] = admin chưa chọn vị."""
    raw = product.get("tastes")
    if not isinstance(raw, list):
        return []
    both = {"sweet", "less_sweet"} <= {t for t in raw if isinstance(t, str)}  # không biết cái nào đúng → bỏ cả hai, như app
    return [word for key, word in LABELS.items() if key in raw and not (both and key in ("sweet", "less_sweet"))]


@dataclass(frozen=True)
class Tastes:
    want: frozenset[str]
    avoid: frozenset[str]
    rest: str  # loại món nói kèm, đã bỏ dấu ("tra"); "" = chỉ nói vị

    def match(self, product: dict) -> bool:
        raw = product.get("tastes")
        have = {t for t in raw if isinstance(t, str)} if isinstance(raw, list) else set()
        return bool(have) and self.want <= have and not self.avoid & have


def parse(like: str | None) -> Tastes | None:
    """None = không nói vị nào → so chữ như cũ."""
    text = normalize(_LOOKALIKE.sub(" ", unicodedata.normalize("NFC", like or "")))
    if NOT_TASTE.search(text):
        return None
    want, avoid = set(), set()
    text, n = _LESS_SWEET.subn(" ", text)
    if n:
        want.add("less_sweet")
    avoid.update(WORDS[m.group(2)] for m in _AVOID.finditer(text))
    text = _AVOID.sub(" ", text)
    want.update(WORDS[m.group(1)] for m in _WANT.finditer(text))
    if not want and not avoid:
        return None
    rest = " ".join(_FILLER.sub(" ", _WANT.sub(" ", text)).split())
    return Tastes(frozenset(want), frozenset(avoid), rest)
