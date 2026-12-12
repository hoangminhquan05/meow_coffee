"""Khuôn chat của dataset v5 khớp lúc chạy: prompt kết thúc đúng chỗ model sinh, completion đọc lại được bằng
backend, công cụ theo thứ tự Ollama, notebook Colab + Modelfile.tools dùng đúng khuôn / dữ liệu.
(So từng ký tự với Ollama thật: scripts/check_template_v5.py — cần Ollama đang chạy nên không nằm trong pytest.)"""

import ast
import importlib.util
import json
import re
from pathlib import Path

from app import tools, writer
from app.llm import decision_from
from datagen import render_v5

ROOT = Path(__file__).resolve().parents[1]


def _row(answer, history=()):
    return [{"role": "system", "content": tools.SYSTEM_PROMPT}, *history,
            {"role": "user", "content": "bạc xỉu với trà vải giá sao"}, answer]


def test_prompt_ends_at_generation_point_without_think():
    calls = [{"function": {"name": "tra_mon", "arguments": {"ten": "bạc xỉu", "hoi": "gia"}}},
             {"function": {"name": "tra_mon", "arguments": {"ten": "trà vải", "hoi": "gia"}}}]
    prompt, completion = render_v5.split(_row({"role": "assistant", "content": "", "tool_calls": calls}),
                                         tools.TOOLS)
    assert prompt.startswith("<|im_start|>system\n" + tools.SYSTEM_PROMPT + "\n\n# Tools")
    assert prompt.endswith("<|im_start|>user\nbạc xỉu với trà vải giá sao<|im_end|>\n<|im_start|>assistant\n")
    assert "<think>" not in prompt + completion
    assert completion == ('<tool_call>\n{"name": "tra_mon", "arguments": {"ten": "bạc xỉu", "hoi": "gia"}}\n'
                          '</tool_call>\n<tool_call>\n{"name": "tra_mon", "arguments": {"ten": "trà vải", "hoi": "gia"}}'
                          '\n</tool_call><|im_end|>\n')
    got = decision_from({"content": completion.removesuffix("<|im_end|>\n")})
    assert [(c.name, c.args.ten) for c in got.calls] == [("tra_mon", "bạc xỉu"), ("tra_mon", "trà vải")]


def test_reply_completion_is_plain_text():
    _, completion = render_v5.split(_row({"role": "assistant", "content": "Dạ, chào bạn ạ!"}), tools.TOOLS)
    assert completion == "Dạ, chào bạn ạ!<|im_end|>\n"


def test_history_tool_turn_rendered_like_qwen3():
    history = [{"role": "user", "content": "bạc xỉu bao nhiêu"},
               {"role": "assistant", "content": "", "tool_calls": [
                   {"function": {"name": "tra_mon", "arguments": {"ten": "bạc xỉu", "hoi": "gia"}}}]},
               {"role": "tool", "content": "Dạ, Bạc Xỉu giá 25.000đ ạ."},
               {"role": "assistant", "content": "Dạ, Bạc Xỉu giá 25.000đ ạ."}]
    prompt, _ = render_v5.split(_row({"role": "assistant", "content": "Dạ!"}, history), tools.TOOLS)
    assert ("<|im_start|>user\n<tool_response>\nDạ, Bạc Xỉu giá 25.000đ ạ.\n</tool_response><|im_end|>\n"
            "<|im_start|>assistant\nDạ, Bạc Xỉu giá 25.000đ ạ.<|im_end|>\n") in prompt


def test_write_prompt_has_no_tools_block():
    msgs = [{"role": "system", "content": writer.WRITE_PROMPT}, {"role": "user", "content": "Khách hỏi: x"},
            {"role": "assistant", "content": "Dạ, ok ạ."}]
    prompt, completion = render_v5.split(msgs, None)
    assert prompt == (f"<|im_start|>system\n{writer.WRITE_PROMPT}<|im_end|>\n<|im_start|>user\nKhách hỏi: x"
                      "<|im_end|>\n<|im_start|>assistant\n")
    assert completion == "Dạ, ok ạ.<|im_end|>\n"


def test_tools_serialized_in_ollama_order():
    """Ollama 0.40 tuần tự hóa lại công cụ: required trước properties (bỏ khi rỗng); tham số: type, description, enum."""
    out = render_v5.ollama_tools(tools.TOOLS)
    tra = out[0]["function"]["parameters"]
    assert list(tra) == ["type", "required", "properties"]
    assert list(tra["properties"]["hoi"]) == ["type", "description", "enum"]
    goi = out[1]["function"]["parameters"]
    assert list(goi) == ["type", "properties"]  # goi_y không có tham số bắt buộc
    assert list(goi["properties"]) == list(tools.TOOLS[1]["function"]["parameters"]["properties"])


def test_template_file_is_lf_and_base_model_template():
    raw = render_v5.TEMPLATE_FILE.read_bytes()
    assert b"\r" not in raw and raw.startswith(b"{%- if tools %}")
    assert "local/qwen3_instruct_2507.jinja text eol=lf" in (ROOT / ".gitattributes").read_text(encoding="utf-8")


# ---- notebook Colab + Modelfile.tools ---------------------------------------------------------------

def _builder():
    spec = importlib.util.spec_from_file_location("nb5", ROOT / "kaggle" / "build_train_notebook_v5.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_notebook_embeds_exact_template_and_data_sha():
    nb = _builder()
    cell = nb.config_cell()
    tpl = ast.literal_eval(re.search(r"^CHAT_TEMPLATE = (.*)$", cell, re.M).group(1))
    assert tpl == render_v5.TEMPLATE_FILE.read_text(encoding="utf-8")
    sha = json.loads(re.search(r"^EXPECTED_SHA = (\{.*?\})", cell, re.M).group(1))
    assert sha == {n: nb.sha12(ROOT / "dataset" / "v5" / n) for n in ("train_sft.jsonl", "val_sft.jsonl")}


def test_committed_notebook_is_up_to_date():
    """Sửa build_train_notebook_v5.py / sinh lại dataset mà quên chạy lại script → notebook cũ."""
    nb = _builder()
    saved = json.loads((ROOT / "kaggle" / "train_meow_tools_colab.ipynb").read_text(encoding="utf-8"))
    assert saved == nb.notebook()


def test_notebook_trains_on_base_model_and_writes_template_into_gguf():
    nb = _builder()
    assert 'BASE = "unsloth/Qwen3-4B-Instruct-2507-unsloth-bnb-4bit"' in nb.CELL_CONFIG
    assert '"labels": [-100] * len(p) + c' in nb.CELL_DATA  # chỉ học completion
    assert "tokenizer.chat_template = CHAT_TEMPLATE" in nb.CELL_GGUF
    assert "chat_template_of(src) == CHAT_TEMPLATE" in nb.CELL_GGUF
    assert "/content/**" not in nb.CELL_GGUF and "/content/drive" not in nb.CELL_GGUF  # không quét Drive
    assert "assert len(found) == 1" in nb.CELL_GGUF
    assert "Restart session" in nb.INTRO and "Restart session" in nb.CELL_CONFIG
    assert 'assert shutil.which("nvidia-smi")' in nb.CELL_GPU  # máy CPU (hết lượt GPU) thì dừng ngay
    assert nb.GGUF_NAME == "meow-tools-q4_k_m.gguf"


def test_modelfile_tools_uses_gguf_template():
    text = (ROOT / "local" / "Modelfile.tools").read_bytes().decode("utf-8")
    assert "\r" not in text and "TEMPLATE" not in text.replace("# ", "").split("FROM")[1]
    lines = text.splitlines()
    assert [line for line in lines if line.startswith("FROM ")] == ["FROM ./meow-tools-q4_k_m.gguf"]
    for line in ('PARAMETER stop "<|im_end|>"', "PARAMETER temperature 0"):
        assert line in lines
    assert "local/Modelfile.tools text eol=lf" in (ROOT / ".gitattributes").read_text(encoding="utf-8")
