"""Model local (LLM_MODE=local) phải chạy ĐÚNG khuôn như trên Kaggle và lúc train.

Lệch khuôn chat (TEMPLATE) giữa nơi chạy và lúc train làm model trả lời sai mà không báo lỗi gì,
nên local/Modelfile được so với notebook phục vụ Kaggle và khuôn ChatML của notebook train.
"""

import ast
import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODELFILE = ROOT / "local" / "Modelfile"
CHATML_TEMPLATE = ("{{- range .Messages }}<|im_start|>{{ .Role }}\n{{ .Content }}<|im_end|>\n"
                   "{{ end }}<|im_start|>assistant\n")


def _modelfile() -> str:
    return MODELFILE.read_bytes().decode("utf-8")


def _kaggle_cell() -> str:
    spec = importlib.util.spec_from_file_location("build_notebook", ROOT / "kaggle" / "build_notebook.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.CELL_OLLAMA


def test_modelfile_template_is_chatml_without_think():
    found = re.search(r'^TEMPLATE """(.*?)"""$', _modelfile(), re.S | re.M)
    assert found and found.group(1) == CHATML_TEMPLATE
    assert "<think>" not in found.group(1)


def test_modelfile_matches_kaggle_serving_notebook():
    cell = _kaggle_cell()
    found = re.search(r"TEMPLATE = \((.*?)\)\n", cell, re.S)
    assert found, "không thấy TEMPLATE trong kaggle/build_notebook.py"
    assert ast.literal_eval("(" + found.group(1) + ")") == CHATML_TEMPLATE
    for line in ('PARAMETER stop "<|im_end|>"', "PARAMETER temperature 0"):
        assert line in cell and line in _modelfile().splitlines()


def test_training_uses_same_chatml():
    train = (ROOT / "kaggle" / "build_train_notebook.py").read_text(encoding="utf-8")
    assert "<|im_start|>{m['role']}\\\\n{m['content']}<|im_end|>\\\\n" in train
    assert '"<|im_start|>assistant\\\\n"' in train


def test_modelfile_from_is_relative_gguf():
    """Script chép Modelfile cạnh file GGUF (ngoài repo) và thay dòng FROM."""
    froms = [line for line in _modelfile().splitlines() if line.startswith("FROM ")]
    assert froms == ["FROM ./meow-intent-q4_k_m.gguf"]


def test_modelfile_kept_lf():
    """TEMPLATE phân biệt xuống dòng: file trong repo phải là LF, kể cả khi core.autocrlf=true."""
    assert "\r" not in _modelfile()
    attrs = (ROOT / ".gitattributes").read_text(encoding="utf-8")
    assert "local/Modelfile text eol=lf" in attrs


def test_setup_script_safe():
    raw = (ROOT / "scripts" / "setup_local_model.ps1").read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf"), "PowerShell 5.1 cần BOM để đọc đúng tiếng Việt"
    text = raw.decode("utf-8-sig")
    assert "ollama create" in text and "local\\Modelfile" in text
    assert "trong repo" in text  # chặn GGUF nằm trong repo
    assert "OLLAMA_HOST" not in text.replace("KHÔNG đặt OLLAMA_HOST=0.0.0.0", "")
