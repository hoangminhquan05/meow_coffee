"""Dựng chuỗi train cho dataset v5 bằng ĐÚNG khuôn chat Ollama dùng lúc chạy.

Ollama 0.40 dựng prompt bằng khuôn Jinja nhúng trong GGUF (log: selected=gguf_chat_template), không dùng Go TEMPLATE.
Khuôn của Qwen3-4B-Instruct-2507 chép ở local/qwen3_instruct_2507.jinja (`ollama show <model> --template`); notebook
train nhúng lại ĐÚNG khuôn này vào GGUF fine-tune → lúc chạy Ollama dựng prompt y như lúc train.

prompt     = khuôn(system + công cụ + lịch sử + câu khách, add_generation_prompt) → kết thúc "<|im_start|>assistant\\n"
completion = phần model phải sinh: "<tool_call>…</tool_call><|im_end|>\\n" hoặc "câu ngắn<|im_end|>\\n"
(completion dựng bằng khuôn ở nhánh lượt cũ → không có <think></think> rỗng; model instruct 2507 cũng không sinh think.)
Cách cài Jinja giống transformers.apply_chat_template / llama.cpp: trim_blocks, lstrip_blocks, tojson không escape Unicode.
scripts/check_template_v5.py so chuỗi này với Ollama thật (số token prompt + logprob token đầu).
"""

import json
from functools import lru_cache
from pathlib import Path

from jinja2.ext import loopcontrols
from jinja2.sandbox import ImmutableSandboxedEnvironment

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_FILE = ROOT / "local" / "qwen3_instruct_2507.jinja"


def _tojson(x, ensure_ascii=False, indent=None, separators=None, sort_keys=False):
    return json.dumps(x, ensure_ascii=ensure_ascii, indent=indent, separators=separators, sort_keys=sort_keys)


def _raise(message):
    raise ValueError(message)


@lru_cache(maxsize=1)
def template():
    env = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True, extensions=[loopcontrols])
    env.filters["tojson"] = _tojson
    env.globals["raise_exception"] = _raise
    return env.from_string(TEMPLATE_FILE.read_text(encoding="utf-8"))


def ollama_tools(tools: list[dict] | None) -> list[dict] | None:
    """Công cụ như Ollama gửi vào khuôn: Ollama đọc vào struct Go rồi tuần tự hóa lại → parameters theo thứ tự
    type, required (bỏ khi rỗng), properties; mỗi tham số: type, items, description, enum (đo 11/12/2026, Ollama 0.40)."""
    if not tools:
        return tools
    out = []
    for t in tools:
        fn, params = t["function"], t["function"].get("parameters") or {}
        props = {name: {k: prop[k] for k in ("type", "items", "description", "enum") if k in prop}
                 for name, prop in (params.get("properties") or {}).items()}
        new_params = {"type": params.get("type", "object")}
        if params.get("required"):
            new_params["required"] = params["required"]
        new_params["properties"] = props
        out.append({"type": t.get("type", "function"),
                    "function": {"name": fn["name"], "description": fn.get("description", ""), "parameters": new_params}})
    return out


def render(messages: list[dict], tools: list[dict] | None = None, add_generation_prompt: bool = False) -> str:
    return template().render(messages=messages, tools=ollama_tools(tools), add_generation_prompt=add_generation_prompt)


def split(messages: list[dict], tools: list[dict] | None) -> tuple[str, str]:
    """Mẫu (messages kết thúc bằng assistant đáp án) → (prompt, completion)."""
    *context, answer = messages
    assert answer["role"] == "assistant" and context[-1]["role"] == "user"
    prompt = render(context, tools, add_generation_prompt=True)
    # Thêm 1 câu user giả sau đáp án → đáp án thành "lượt cũ" → khuôn không chèn <think></think>.
    full = render(context + [answer, {"role": "user", "content": "§"}], tools)
    assert full.startswith(prompt), "khuôn đổi phần đầu khi thêm lượt → không tách được"
    completion = full[len(prompt):full.rindex("<|im_start|>user\n§")]
    assert completion.endswith("<|im_end|>\n") and "<think>" not in completion
    return prompt, completion
