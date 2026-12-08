"""Đọc file URL + token của model trên Kaggle."""

import json
import os

import pytest

from app.llm_endpoint import EndpointError, EndpointFile, parse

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
