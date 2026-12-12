"""Gọi thử model ở nơi LLM_MODE (trong .env) chọn và đo tốc độ.

    .venv\\Scripts\\python.exe scripts\\llm_ping.py

- kaggle: sau khi đã chép dòng JSON từ notebook vào KAGGLE_LLM_FILE (mặc định
  D:\\mq\\DACN2\\secrets\\kaggle_llm.json). Kiểm tra proxy: không token → 401, có token → 200.
- local : Ollama trên máy này (LOCAL_LLM_URL); kiểm tra Ollama đang chạy và đã có model.
Không in token. Chỉ gọi model, không đụng Firebase.
"""

import pathlib
import sys
import time

import httpx

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

from app.config import ConfigError, load_llm  # noqa: E402
from app.llm_endpoint import EndpointError, describe, source  # noqa: E402

PROMPTS = ROOT / "scripts" / "bench_prompts"
CASES = [
    ("Ngắn", "Bạc xỉu size M bao nhiêu tiền?"),
    ("Dài 1", (PROMPTS / "long_1.txt").read_text(encoding="utf-8")),
    ("Dài 2", (PROMPTS / "long_2.txt").read_text(encoding="utf-8")),
    ("Dài 3", (PROMPTS / "long_3.txt").read_text(encoding="utf-8")),
    ("Dài 1 lần 2", (PROMPTS / "long_1.txt").read_text(encoding="utf-8")),
]


def rate(count, ns):
    return count / (ns / 1e9) if count and ns else 0.0


def main() -> int:
    try:
        cfg = load_llm()
        ep = source(cfg).get()
    except (ConfigError, EndpointError) as e:
        print(f"[STOP] {e}")
        return 1
    print(f"[..] {describe(cfg)}")

    with httpx.Client(timeout=httpx.Timeout(10, read=180)) as client:
        if cfg.mode == "local":
            ok = check_local(client, ep)
        else:
            ok = check_kaggle(client, ep)
        if not ok:
            return 1
        if not bench(client, ep):
            return 1
    print()
    print("[OK] Xong. 'Tổng' = thời gian thật máy bạn chờ"
          + (" (Ollama trên máy này)." if cfg.mode == "local" else " (gồm mạng + Kaggle)."))
    return 0


def check_local(client, ep) -> bool:
    try:
        t = time.perf_counter()
        version = client.get(f"{ep.url}/api/version").json().get("version")
        rtt = (time.perf_counter() - t) * 1000
        tags = client.get(f"{ep.url}/api/tags").json().get("models", [])
    except httpx.HTTPError as e:
        print(f"[STOP] Không gọi được {ep.url}: {type(e).__name__} — Ollama đã chạy chưa? "
              "(mở ứng dụng Ollama hoặc chạy: ollama serve)")
        return False
    names = {m.get("name", "") for m in tags}
    if ep.model not in names and f"{ep.model}:latest" not in names:
        print(f"[STOP] Ollama chưa có model {ep.model!r} — chạy scripts\\setup_tools_model.ps1 (meow-tools) "
              f"(đang có: {', '.join(sorted(names)) or 'không có model nào'})")
        return False
    print(f"[OK] Ollama {version} trên máy này, có model {ep.model}; đi-về ≈ {rtt:.0f} ms")
    return True


def check_kaggle(client, ep) -> bool:
    try:
        no_token = client.get(f"{ep.url}/api/version").status_code
        t = time.perf_counter()
        ok = client.get(f"{ep.url}/api/version", headers=ep.headers())
        rtt = (time.perf_counter() - t) * 1000
    except httpx.HTTPError as e:
        print(f"[STOP] Không gọi được {ep.url}: {type(e).__name__} — notebook còn chạy không? "
              "URL đã chép mới chưa?")
        return False
    if no_token in (502, 503, 530):
        print(f"[STOP] HTTP {no_token}: tunnel không còn nối tới Kaggle — phiên đã tắt? "
              "Bật lại notebook và chép dòng JSON mới")
        return False
    if no_token != 401:
        print(f"[STOP] Không token mà nhận HTTP {no_token} (phải là 401) — kiểm tra proxy")
        return False
    if ok.status_code != 200:
        print(f"[STOP] Có token mà nhận HTTP {ok.status_code} — token cũ? Chép lại dòng JSON mới")
        return False
    print(f"[OK] Không token → 401; có token → 200, Ollama {ok.json().get('version')}; "
          f"đi-về mạng ≈ {rtt:.0f} ms")
    return True


def bench(client, ep) -> bool:
    print()
    print(f"{'Lượt':<12}{'Prompt tok':>11}{'Đọc tok/s':>11}{'Sinh tok':>9}{'Sinh tok/s':>11}"
          f"{'Nạp (s)':>9}{'Tổng (s)':>10}")
    for name, prompt in CASES:
        t = time.perf_counter()
        r = client.post(f"{ep.url}/api/generate", headers=ep.headers(), json={
            "model": ep.model, "prompt": prompt, "stream": False, "keep_alive": -1,
            "options": {"temperature": 0, "num_predict": 64},
        })
        wall = time.perf_counter() - t
        if r.status_code != 200:
            print(f"{name:<12} HTTP {r.status_code}: {r.text[:200]}")
            return False
        d = r.json()
        print(f"{name:<12}{d.get('prompt_eval_count', 0):>11}"
              f"{rate(d.get('prompt_eval_count'), d.get('prompt_eval_duration')):>11.1f}"
              f"{d.get('eval_count', 0):>9}"
              f"{rate(d.get('eval_count'), d.get('eval_duration')):>11.1f}"
              f"{d.get('load_duration', 0) / 1e9:>9.2f}{wall:>10.2f}")
    return True


if __name__ == "__main__":
    sys.exit(main())
