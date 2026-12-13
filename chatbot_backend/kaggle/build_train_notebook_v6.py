"""Sinh notebook Colab vòng 2 `train_meow_tools_v2_colab.ipynb` (dataset v6, model meow-tools-v2).

Các ô giống hệt vòng 1 (build_train_notebook_v5.py), chỉ đổi: dữ liệu, thư mục Drive, tên file GGUF và giới hạn độ dài.
Chạy lại mỗi khi sinh lại dataset v6 (notebook nhúng mã sha của dữ liệu, lấy từ dataset/v6/manifest.json):
    .venv\\Scripts\\python.exe kaggle\\build_train_notebook_v6.py
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import build_train_notebook_v5 as v5  # noqa: E402

OUT = HERE / "train_meow_tools_v2_colab.ipynb"
MANIFEST = HERE.parent / "dataset" / "v6" / "manifest.json"
GGUF_NAME = "meow-tools-v2-q4_k_m.gguf"
MAX_LEN = 2560  # mẫu dài nhất ~2 240 token, đo bằng Ollama 13/12/2026 (lời nhắc + 5 công cụ dài hơn vòng 1)
CHANGES = [
    (v5.GGUF_NAME, GGUF_NAME), ("meow-tools-v1", "meow-tools-v2"), ("dataset/v5", "dataset/v6"), ("dataset v5", "dataset v6"),
    ("MAX_LEN = 2048        # mẫu dài nhất ~1 600 token (system + 4 công cụ ≈ 1 000 token)",
     f"MAX_LEN = {MAX_LEN}        # mẫu dài nhất ~2 240 token (lời nhắc + 5 công cụ dài hơn vòng 1)"),
    ("~1,5–2 giờ", "ước chừng 2,5–3 giờ"),
    ("`.\\scripts\\setup_tools_model.ps1`", f"`.\\scripts\\setup_tools_model.ps1 -Gguf D:\\mq\\DACN2\\models\\{GGUF_NAME} -Name meow-tools-v2`"),
    ("--model meow-tools`", "--model meow-tools-v2`"), ("eval_val_v5.py --model meow-tools-v2`", "eval_val_v5.py --model meow-tools-v2 --dataset v6`"),
]


def notebook() -> dict:
    nb = v5.notebook()
    old = {n: v5.sha12(v5.DATA / n) for n in ("train_sft.jsonl", "val_sft.jsonl")}
    sha = json.loads(MANIFEST.read_text(encoding="utf-8"))["sha"]
    changes = CHANGES + [(old[n], sha[n]) for n in old]
    used = set()
    for cell in nb["cells"]:
        text = "".join(cell["source"])
        for a, b in changes:
            if a in text:
                used.add(a)
                text = text.replace(a, b)
        cell["source"] = text.splitlines(keepends=True)
    missing = [a for a, _ in changes if a not in used]
    assert not missing, f"notebook v5 đã đổi, không còn chỗ để thay: {missing}"
    return nb


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    OUT.write_text(json.dumps(notebook(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"→ {OUT}")


if __name__ == "__main__":
    main()
