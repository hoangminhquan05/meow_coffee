"""Ráp dataset v7 = v6 giữ nguyên từng dòng, chỉ đổi phần sức khỏe (28/12/2026).

Người dùng muốn model tự hiểu chuyện sức khỏe thay vì thêm từng từ vào lưới. v6 dạy "nhắc sức khỏe KÈM hỏi về món → CHỈ chuyển
nhân viên" nên dặn thêm trong lời nhắc không có tác dụng (đo 28/12/2026).
- Bỏ các dòng v6 dạy luật cũ (LUAT_CU) và nhóm di_ung_tiep (câu sau chuyện dị ứng nay trả lời như thường).
- Thêm 3 nhóm từ câu mẫu người dùng duyệt 28/12/2026 (dataset/mau_suc_khoe_v7.csv, câu do AI viết), id "s…".

    .venv\\Scripts\\python.exe -m datagen.build_v7
"""

import csv
import json
import shutil
import sys
from collections import Counter
from datetime import date
from pathlib import Path

from app import tools
from app.catalog import normalize

from . import build_v6 as v6
from . import check_v5, render_v5
from .noise import DISH, DISH2, LIKE

ROOT = v6.ROOT
OUT = ROOT / "dataset" / "v7"
MAU = ROOT / "dataset" / "mau_suc_khoe_v7.csv"
SEED = 20261228
# nhóm mới → (số câu train, số câu val, các nhóm trong file mẫu). Nhóm 4 = câu mẫu v6 đổi đáp án.
TARGETS = {"suc_khoe_mon": (380, 36, "14"), "suc_khoe_tu_van": (100, 10, "2"), "nghe_giong_suc_khoe": (130, 12, "3")}
# dòng v6 nhắc sức khỏe kèm hỏi giá / thành phần / còn bán mà đáp án chỉ chuyển nhân viên (đọc từng dòng, v6 khóa bằng sha)
LUAT_CU = frozenset(
    "t00067 t00243 t00407 t00412 t00451 t00519 t00544 t00733 t00846 t01031 t01082 t01216 t01259 t01294 t01302 t01580 t01731 t01792 t01988 "
    "t02140 t02509 t02650 t02733 t02792 t02880 t03178 t03186 t03304 t03773 t03774 t03852 t03950 t03988 t04009 t04104 t04217 t04265 "
    "v00026 v00038 v00238".split())


def mau() -> list[dict]:
    """Câu mẫu đã duyệt: dòng ghi "bỏ" thì bỏ."""
    out = []
    with MAU.open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if r["duyệt (điền: ok / sửa / bỏ)"].strip().lower() in ("bỏ", "bo"):
                continue
            tpl = r["câu mẫu"].replace("[món 2]", "{dish2}").replace("[món]", "{dish}").replace("[size]", "{size}")
            out.append({"stt": r["stt"], "nhom": r["nhóm"][0], "split": "train" if r["dùng để"] == "train" else "val", "tpl": tpl,
                        "calls": json.loads(r["nhãn (máy đọc)"])})
    return out


class Builder(v6.Builder):
    def __init__(self, seed: int = SEED):
        super().__init__(seed)
        self.mau, self.used = mau(), Counter()

    def _mau(self, nhom: str, split: str):
        pool = [m for m in self.mau if m["nhom"] in nhom and m["split"] == split]
        m = min(pool, key=lambda x: (self.used[x["stt"]], self.rng.random()))  # câu ít dùng nhất trước → mẫu nào cũng có mặt
        self.used[m["stt"]] += 1
        tpl, fill, size = m["tpl"], {}, None
        args = {k: v for c in m["calls"] for k, v in c["args"].items()}
        if fixed := args.get("size"):  # "size L nhiêu" → khách có nhiều cách nói size
            tpl = tpl.replace(f"size {fixed}", "{size}")
            fill["size"], size = self.size(None if fixed == "{size}" else fixed)
        if (loai := args.get("loai")) and len(loai.split()) > 1:  # loại món chép đúng chữ khách gõ; vị ("ngọt") ghi nhãn chuẩn, như v6
            head, _, tail = tpl.rpartition(loai)
            tpl, fill["like"] = f"{head}{{like}}{tail}", loai
        a = b = self.dish(split, generic_share=0)
        while b[1] == a[1]:
            b = self.dish(split, generic_share=0)
        while "trà gì" in tpl and "tra" not in normalize(a[0]).split():
            a = self.dish(split, generic_share=0)
        fill |= {"dish": a[0], "dish2": b[0]}
        chat = self.chat()
        self.unrelated(chat, split)
        msg, roles = self.message(tpl, fill)
        real = {"{dish}": roles.get(DISH), "{dish2}": roles.get(DISH2), "{size}": size, loai: roles.get(LIKE) or loai}
        return chat.final(msg, [{"name": c["name"], "args": {k: real.get(v, v) for k, v in c["args"].items()}} for c in m["calls"]])

    def g_suc_khoe_mon(self, split):
        return self._mau(TARGETS["suc_khoe_mon"][2], split)

    def g_suc_khoe_tu_van(self, split):
        return self._mau(TARGETS["suc_khoe_tu_van"][2], split)

    def g_nghe_giong_suc_khoe(self, split):
        return self._mau(TARGETS["nghe_giong_suc_khoe"][2], split)


def giu_v6(split: str) -> list[dict]:
    return [r for r in check_v5.load(v6.OUT / f"{split}.jsonl") if r["group"] != "di_ung_tiep" and r["id"] not in LUAT_CU]


def cau_do() -> list[str]:
    """Câu sức khỏe dùng để đo (tests/safety_sentences.json): train không được trùng."""
    d = json.loads((ROOT / "tests" / "safety_sentences.json").read_text(encoding="utf-8"))
    return [c["cau"] for b in d["bo"].values() for c in b["cau"]] + list(d["thuong_40"]["cau"])


def build(seed: int = SEED) -> dict:
    train, val = giu_v6("train"), giu_v6("val")
    b = Builder(seed)
    try:
        near = check_v5.near_test()
        avoid = check_v5.near_test(v6.sheet_sentences() + cau_do())
        new_val = b.build_split("val", {g: n for g, (_, n, _) in TARGETS.items()}, lambda t: near(t) or avoid(t))
        near_val = check_v5.near_test([r["messages"][-2]["content"] for r in val + new_val if r["kind"] == "call"])
        new = b.build_split("train", {g: n for g, (n, _, _) in TARGETS.items()}, lambda t: near(t) or avoid(t) or near_val(t))
        train += [{"id": f"s{i:05d}", **r} for i, r in enumerate(new)]
        b.rng.shuffle(train)
    finally:
        b.close()
    return {"train": train, "val": val + [{"id": f"sv{i:04d}", **r} for i, r in enumerate(new_val)]}


def write(out: dict, folder: Path = OUT) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for split, rows in out.items():
        sft = []
        for r in rows:
            prompt, completion = render_v5.split(r["messages"], tools.TOOLS_V2 if r["kind"] == "call" else None)
            sft.append({"id": r["id"], "kind": r["kind"], "group": r["group"], "prompt": prompt, "completion": completion.removesuffix("\n")})
        for name, data in ((split, rows), (f"{split}_sft", sft)):
            with (folder / f"{name}.jsonl").open("w", encoding="utf-8", newline="\n") as f:
                f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in data)
    for name in ("tools.json", ".gitignore"):
        shutil.copyfile(v6.OUT / name, folder / name)
    sha = v6.b5._sha
    manifest = {
        "created": date.today().isoformat(), "seed": SEED, "sizes": {s: len(r) for s, r in out.items()},
        "groups": {s: dict(sorted(Counter(r["group"] for r in rows).items())) for s, rows in out.items()},
        "kinds": {s: dict(Counter(r["kind"] for r in rows)) for s, rows in out.items()},
        "sha": {p.name: sha(p) for p in sorted(folder.glob("*.json*")) if p.name != "manifest.json"},
        "sources": {p: sha(ROOT / p) for p in ("datagen/build_v7.py", "dataset/mau_suc_khoe_v7.csv", "dataset/v6/train.jsonl", "dataset/v6/val.jsonl")}}
    (folder / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    out = build()
    write(out)
    b = Builder()
    products = b.products
    b.close()
    errs = v6.check({s: [r for r in rows if r["id"].startswith("s")] for s, rows in out.items()}, products)  # dòng v6: test_datagen_v6 đã kiểm tra
    for split, rows in out.items():
        print(split, json.dumps(check_v5.stats(rows, products), ensure_ascii=False))
        errs += check_v5.check_sft(rows, check_v5.load(OUT / f"{split}_sft.jsonl"), tools.TOOLS_V2)
    print(f"{len(errs)} lỗi" if errs else "OK: train + val qua kiểm tra")
    for e in errs[:40]:
        print("  " + e)
    sys.exit(bool(errs))


if __name__ == "__main__":
    main()
