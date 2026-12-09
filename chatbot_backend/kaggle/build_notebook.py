"""Sinh notebook Kaggle `serve_model_kaggle.ipynb` từ các ô bên dưới + `proxy.py`.

Chạy lại script này mỗi khi sửa ô hoặc sửa proxy.py:
    .venv\\Scripts\\python.exe kaggle\\build_notebook.py
"""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "serve_model_kaggle.ipynb"
WORK = "/kaggle/working/meow"

INTRO = """# Meow Coffee — phục vụ model chatbot trên Kaggle (Ollama + Cloudflare quick tunnel)

**Trước khi chạy:** cột phải → *Session options*:
- **Accelerator:** GPU T4 x2 (hoặc GPU bất kỳ);
- **Internet:** On (tài khoản phải xác minh số điện thoại).

**Cách dùng:** *Run All*. Khi xong, ô **5** in ra một dòng JSON có `url` + `token` + `model`
→ chép **nguyên dòng** vào file `D:\\mq\\DACN2\\secrets\\kaggle_llm.json` trên máy Windows.

- Mỗi lần chạy: **URL và token đều mới** → phải chép lại.
- **Không chia sẻ / public** notebook khi output còn hiện token.
- Dùng xong bấm **Stop session** (góc phải) để giữ quota GPU (~30 giờ/tuần).
- Đường đi: FastAPI (máy bạn) → `https://*.trycloudflare.com` → proxy kiểm tra token (cổng 8080) → Ollama (cổng 11434, chỉ nội bộ).
"""

CELL_CONFIG = f'''# 1) Cấu hình + hàm tiện ích
import glob, json, os, re, secrets, subprocess, sys, time, urllib.error, urllib.request

# Tự chọn model: có gắn dataset chứa meow-intent-q4_k_m.gguf (Add Input) → dùng bản fine-tune;
# không có → bản GỐC (chỉ để đo tốc độ / làm mốc baseline).
_gguf = sorted(glob.glob("/kaggle/input/**/meow-intent-q4_k_m.gguf", recursive=True))
FINETUNED_GGUF = _gguf[0] if _gguf else None
MODEL = "meow-intent" if FINETUNED_GGUF else "qwen3:4b-instruct-2507-q4_K_M"
print("Model:", MODEL, "|", FINETUNED_GGUF or "tải bản gốc từ ollama.com")

WORK = "{WORK}"
OLLAMA = "http://127.0.0.1:11434"
PROXY_PORT = 8080
os.makedirs(WORK, exist_ok=True)
procs = globals().get("procs", {{}})  # các tiến trình nền: ollama, proxy, tunnel


def http(method, url, token=None, body=None, timeout=30):
    """Trả (status, json) — status None nếu không kết nối được."""
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={{
        "Content-Type": "application/json", "User-Agent": "meow-chatbot-notebook"}})
    if token:
        req.add_header("Authorization", f"Bearer {{token}}")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            # Chỉ parse khi là JSON (trang HTML như ollama.com không phải lỗi kết nối).
            return r.status, (json.loads(raw) if raw[:1] in (b"{{", b"[") else None)
    except urllib.error.HTTPError as e:
        return e.code, None
    except (urllib.error.URLError, OSError, ValueError):
        return None, None


def wait_until(check, timeout, step=1.0):
    end = time.time() + timeout
    while time.time() < end:
        if check():
            return True
        time.sleep(step)
    return False


def start(name, cmd, env=None):
    """Chạy nền, ghi log vào WORK/<name>.log; tắt bản cũ nếu đang chạy."""
    old = procs.get(name)
    if old is not None and old.poll() is None:
        old.terminate()
        old.wait(timeout=10)
    log = open(f"{{WORK}}/{{name}}.log", "w")
    procs[name] = subprocess.Popen(cmd, env={{**os.environ, **(env or {{}})}}, stdout=log,
                                   stderr=subprocess.STDOUT, start_new_session=True)
    return procs[name]


def tail(name, n=15):
    try:
        print("".join(open(f"{{WORK}}/{{name}}.log").readlines()[-n:]))
    except FileNotFoundError:
        print("(chưa có log)")
'''

CELL_CHECK = '''# 2) Kiểm tra GPU + Internet
gpu = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
                     capture_output=True, text=True)
if gpu.returncode != 0 or not gpu.stdout.strip():
    raise RuntimeError("Không thấy GPU → Session options → Accelerator: GPU T4 x2, rồi chạy lại")
print("GPU:", gpu.stdout.strip().replace("\\n", " | "))
if http("GET", "https://ollama.com", timeout=15)[0] is None:
    raise RuntimeError("Không có Internet → Session options → Internet: On")
print("Internet: OK")
'''

CELL_INSTALL = '''%%bash
# 3) Cài Ollama + cloudflared (bỏ qua nếu đã có) + aiohttp cho proxy
set -e
if ! command -v ollama >/dev/null 2>&1; then
  apt-get update -qq && apt-get install -y -qq zstd pciutils >/dev/null
  curl -fsSL https://ollama.com/install.sh | sh
fi
if [ ! -x /usr/local/bin/cloudflared ]; then
  curl -fsSL -o /usr/local/bin/cloudflared \\
    https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64
  chmod +x /usr/local/bin/cloudflared
fi
pip install -q "aiohttp>=3.9"
ollama --version 2>/dev/null || true
cloudflared --version
'''

CELL_OLLAMA = '''# 4) Bật Ollama (chỉ nội bộ 127.0.0.1), tải/nạp model, làm nóng
if http("GET", f"{OLLAMA}/api/version")[0] != 200:
    start("ollama", ["ollama", "serve"], env={
        "OLLAMA_HOST": "127.0.0.1:11434",
        "OLLAMA_KEEP_ALIVE": "-1",      # giữ model trong VRAM suốt phiên
        "OLLAMA_NUM_PARALLEL": "1",
        "CUDA_VISIBLE_DEVICES": "0",    # model 4B vừa 1 GPU
    })
    if not wait_until(lambda: http("GET", f"{OLLAMA}/api/version")[0] == 200, 60):
        tail("ollama")
        raise RuntimeError("Ollama không lên — xem log phía trên")
print("Ollama:", http("GET", f"{OLLAMA}/api/version")[1])

if FINETUNED_GGUF:
    # Khuôn ChatML KHÔNG có <think> — đúng khuôn lúc train (notebook train_meow_kaggle, ô 5).
    TEMPLATE = ("{{- range .Messages }}<|im_start|>{{ .Role }}\\n{{ .Content }}<|im_end|>\\n"
                "{{ end }}<|im_start|>assistant\\n")
    mf = f"{WORK}/Modelfile"
    open(mf, "w").write(f'FROM {FINETUNED_GGUF}\\nTEMPLATE """{TEMPLATE}"""\\n'
                        'PARAMETER stop "<|im_end|>"\\nPARAMETER temperature 0\\n')
    print(open(mf).read())
    r = subprocess.run(["ollama", "create", MODEL, "-f", mf], capture_output=True, text=True)
else:
    r = subprocess.run(["ollama", "pull", MODEL], capture_output=True, text=True)
print((r.stdout + r.stderr)[-500:])
if r.returncode != 0:
    raise RuntimeError(f"Không nạp được model {MODEL}")

t = time.time()
status, out = http("POST", f"{OLLAMA}/api/generate", body={
    "model": MODEL, "prompt": "Xin chào", "stream": False, "keep_alive": -1,
    "options": {"num_predict": 1}}, timeout=300)
if status != 200:
    raise RuntimeError(f"Làm nóng model lỗi (HTTP {status})")
print(f"Làm nóng xong sau {time.time() - t:.1f}s")
print(subprocess.run(["ollama", "ps"], capture_output=True, text=True).stdout)
print("↑ Cột PROCESSOR phải là '100% GPU'. Nếu là CPU: kiểm tra lại Accelerator.")
'''

CELL_PROXY_FILE = f"%%writefile {WORK}/proxy.py\n" + (HERE / "proxy.py").read_text(encoding="utf-8")

CELL_SERVE = '''# 5) Bật proxy (token MỚI) + Cloudflare quick tunnel (URL MỚI), tự kiểm tra, in JSON
TOKEN = secrets.token_urlsafe(32)
start("proxy", [sys.executable, f"{WORK}/proxy.py"],
      env={"PROXY_TOKEN": TOKEN, "PROXY_PORT": str(PROXY_PORT)})
local = f"http://127.0.0.1:{PROXY_PORT}"
if not wait_until(lambda: http("GET", f"{local}/api/version")[0] == 401, 30):
    tail("proxy")
    raise RuntimeError("Proxy không lên — xem log phía trên")

start("tunnel", ["cloudflared", "tunnel", "--no-autoupdate", "--url", local])
URL = None
def _find_url():
    global URL
    m = re.search(r"https://[a-z0-9-]+\\.trycloudflare\\.com", open(f"{WORK}/tunnel.log").read())
    URL = m.group(0) if m else None
    return URL is not None
if not wait_until(_find_url, 60):
    tail("tunnel")
    raise RuntimeError("cloudflared không cấp URL — chạy lại ô này")

# Tên miền mới cần vài giây để có DNS → thử lại tới 2 phút.
ok = wait_until(lambda: http("GET", f"{URL}/api/version")[0] == 401
                and http("GET", f"{URL}/api/version", token=TOKEN)[0] == 200, 120, step=3)
if not ok:
    tail("tunnel")
    raise RuntimeError("Tunnel chưa thông — đợi 1 phút rồi chạy lại ô này")

print("Tự kiểm tra qua Internet: không token → 401, có token → 200  ✔")
print()
print(r"Chép NGUYÊN dòng dưới đây vào D:\\mq\\DACN2\\secrets\\kaggle_llm.json :")
print()
print(json.dumps({"url": URL, "token": TOKEN, "model": MODEL}))
'''

CELL_MONITOR = '''# 6) (Tuỳ chọn) Theo dõi khi demo: mỗi 60 giây kiểm tra và in request mới. Dừng: nút ■ (Interrupt).
seen = 0
try:
    while True:
        alive = {n: (p.poll() is None) for n, p in procs.items()}
        up = http("GET", f"{URL}/api/version", token=TOKEN)[0] == 200
        lines = open(f"{WORK}/proxy.log").readlines()
        new, seen = lines[seen:], len(lines)
        print(time.strftime("%H:%M:%S"), "tiến trình:", alive, "| tunnel:", "OK" if up else "LỖI",
              "| request mới:", len(new))
        for line in new[-5:]:
            print("   ", line.rstrip())
        time.sleep(60)
except KeyboardInterrupt:
    print("Đã dừng theo dõi (dịch vụ vẫn chạy).")
'''

CELL_STOP = '''# 7) Tắt hết — chỉ khi STOP = True (Run All / dừng ô 6 sẽ KHÔNG tắt). Hoặc bấm Stop session.
STOP = False
[p.terminate() for p in procs.values() if STOP and p.poll() is None]
print("Đã tắt hết" if STOP else "Chưa tắt: đổi STOP = True rồi chạy lại ô này")
'''


def _md(text):
    return {"cell_type": "markdown", "metadata": {}, "source": text.splitlines(keepends=True)}


def _code(text):
    return {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": text.splitlines(keepends=True),
    }


CODE_CELLS = [CELL_CONFIG, CELL_CHECK, CELL_INSTALL, CELL_OLLAMA, CELL_PROXY_FILE, CELL_SERVE,
              CELL_MONITOR, CELL_STOP]


def build() -> dict:
    return {
        "cells": [_md(INTRO)] + [_code(c) for c in CODE_CELLS],
        "metadata": {
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python"},
            "kaggle": {"accelerator": "nvidiaTeslaT4", "isInternetEnabled": True,
                       "isGpuEnabled": True, "language": "python", "sourceType": "notebook"},
        },
        "nbformat": 4,
        "nbformat_minor": 4,
    }


if __name__ == "__main__":
    OUT.write_text(json.dumps(build(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Wrote {OUT}")
