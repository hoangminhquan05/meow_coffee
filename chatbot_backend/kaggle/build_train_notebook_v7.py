"""Sinh notebook Colab `train_meow_tools_v3_colab.ipynb` (dataset v7, model meow-tools-v3) = notebook v2, đổi tên và dữ liệu, bỏ lần chạy thử.

Cách train giữ y nguyên để so v3 với v2 chỉ khác nhau ở dữ liệu. Chạy lại mỗi khi sinh lại dataset v7:
    .venv\\Scripts\\python.exe kaggle\\build_train_notebook_v7.py
"""

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import build_train_notebook_v6 as v6  # noqa: E402

OUT = HERE / "train_meow_tools_v3_colab.ipynb"
MANIFEST = HERE.parent / "dataset" / "v7" / "manifest.json"


def notebook() -> dict:
    old, new = (json.loads(p.read_text(encoding="utf-8"))["sha"] for p in (v6.MANIFEST, MANIFEST))
    text = json.dumps(v6.notebook(), ensure_ascii=False)
    for a, b in [("meow-tools-v2", "meow-tools-v3"), ("dataset/v6", "dataset/v7"), ("dataset v6", "dataset v7"),
                 ("2,5–3 giờ", "3–3,5 giờ"), *((old[n], new[n]) for n in ("train_sft.jsonl", "val_sft.jsonl"))]:
        assert a in text, f"notebook v2 đã đổi, không còn chỗ để thay: {a}"
        text = text.replace(a, b)
    nb = json.loads(text)
    for i, pattern, new_text in [  # người dùng 28/12/2026: train đủ luôn, không chạy thử
            (0, r"(?s)3\. Chọn chế độ.*?\n4\. \*Runtime → Run all\*\.", "3. *Runtime → Run all*: train đủ 2 epoch, ước chừng 3–3,5 giờ, chấm cả val, xuất GGUF."),
            (0, r"(?s)5\. \*\*Chạy thử xong.*?\n\n", "\n"),
            (1, r"# Đổi từ SMOKE.*\nSMOKE = True.*\n", "SMOKE = False   # luôn train đủ\n")]:
        source, n = re.subn(pattern, lambda _m, t=new_text: t, "".join(nb["cells"][i]["source"]))
        assert n == 1, f"notebook v2 đã đổi, không còn chỗ để bỏ phần chạy thử: {pattern}"
        nb["cells"][i]["source"] = source.splitlines(keepends=True)
    return nb


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    OUT.write_text(json.dumps(notebook(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"→ {OUT}")


if __name__ == "__main__":
    main()
