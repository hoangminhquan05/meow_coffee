"""Đọc file URL + token của model trên Kaggle."""

import json
import os

import pytest

from app.config import LLMConfig
from app.llm_endpoint import (EndpointError, EndpointFile, LocalEndpoint, describe, local,
                              parse, source)

TOKEN = "t" * 43


def _line(url="https://abc-def.trycloudflare.com", token=TOKEN, model="qwen3:4b"):
    return json.dumps({"url": url, "token": token, "model": model})


def test_parse_ok_strips_trailing_slash():
    ep = parse(_line(url="https://abc-def.trycloudflare.com/"))
    assert ep.url == "https://abc-def.trycloudflare.com"
    assert ep.headers() == {"Authorization": f"Bearer {TOKEN}"}


def test_token_not_in_repr():
    assert TOKEN not in repr(parse(_line()))


@pytest.mark.parametrize(
    "text, match",
    [
        ("not json", "JSON"),
        ("[1, 2]", "object"),
        (_line(url="http://abc.trycloudflare.com"), "https"),
        (_line(url=""), "https"),
        (_line(token="short"), "token"),
        (_line(model=""), "model"),
    ],
)
def test_parse_rejects(text, match):
    with pytest.raises(EndpointError, match=match):
        parse(text)


def test_missing_file(tmp_path):
    with pytest.raises(EndpointError, match="Chưa có file"):
        EndpointFile(tmp_path / "kaggle_llm.json").get()


def test_reads_bom_and_reloads_on_change(tmp_path):
    path = tmp_path / "kaggle_llm.json"
    path.write_text(_line(), encoding="utf-8-sig")  # kiểu Notepad lưu kèm BOM
    f = EndpointFile(path)
    assert f.get().url == "https://abc-def.trycloudflare.com"

    # Dán URL mới (lần chạy notebook sau) → đọc lại, không cần khởi động lại.
    path.write_text(_line(url="https://new-one.trycloudflare.com"), encoding="utf-8")
    st = path.stat()
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000_000))
    assert f.get().url == "https://new-one.trycloudflare.com"


def test_cached_when_unchanged(tmp_path):
    path = tmp_path / "kaggle_llm.json"
    path.write_text(_line(), encoding="utf-8")
    f = EndpointFile(path)
    assert f.get() is f.get()


# ---- LLM_MODE=local: Ollama trên máy này ---------------------------------------------------

@pytest.mark.parametrize("url, expected", [
    ("http://127.0.0.1:11434/", "http://127.0.0.1:11434"),
    ("http://localhost:11434", "http://localhost:11434"),
    ("http://[::1]:11434", "http://[::1]:11434"),
])
def test_local_loopback_no_token(url, expected):
    ep = local(url, "meow-intent")
    assert (ep.url, ep.model) == (expected, "meow-intent")
    assert ep.headers() == {}  # không gửi header Authorization rỗng


@pytest.mark.parametrize("url", ["http://192.168.1.20:11434", "http://example.com",
                                 "https://abc.trycloudflare.com", "ftp://127.0.0.1", "",
                                 "http://127.0.0.1.evil.com:11434"])
def test_local_rejects_non_loopback(url):
    with pytest.raises(EndpointError, match="localhost"):
        local(url, "meow-intent")


def test_local_requires_model():
    with pytest.raises(EndpointError, match="LOCAL_LLM_MODEL"):
        local("http://127.0.0.1:11434", " ")


def test_source_by_mode(tmp_path):
    kaggle = LLMConfig(mode="kaggle", file=tmp_path / "kaggle_llm.json")
    assert isinstance(source(kaggle), EndpointFile)
    loc = source(LLMConfig(mode="local"))
    assert isinstance(loc, LocalEndpoint)
    assert loc.get().url == "http://127.0.0.1:11434"


def test_local_mode_never_reads_kaggle_file(tmp_path):
    """Chế độ local không cần kaggle_llm.json (file có thể không tồn tại)."""
    loc = source(LLMConfig(mode="local", file=tmp_path / "missing.json"))
    assert loc.get().model == "meow-tools-v2"


def test_describe_has_no_token(tmp_path):
    path = tmp_path / "kaggle_llm.json"
    path.write_text(_line(), encoding="utf-8")
    text = describe(LLMConfig(mode="kaggle", file=path))
    assert "KAGGLE" in text and TOKEN not in text
    assert describe(LLMConfig(mode="local")).startswith("LOCAL Ollama http://127.0.0.1:11434")


def test_api_mode_has_no_ollama_address():
    """Script chấm model Ollama chạy nhầm lúc LLM_MODE=api → báo rõ, không lặng lẽ dùng Kaggle."""
    cfg = LLMConfig(mode="api")
    with pytest.raises(EndpointError, match="LLM_MODE=api"):
        source(cfg)
    assert describe(cfg).startswith("API https://") and "gemini-3.5-flash-lite" in describe(cfg)
