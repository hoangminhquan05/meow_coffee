# Demo runbook — trợ lý AI Meow Coffee

Thứ tự bật cho một buổi demo. Cập nhật 14/12/2026: chạy **local** với model `meow-tools-v2`. Mọi lệnh chạy trong PowerShell, tại `D:\mq\DACN2\meow_coffee`.

## 0. Trước buổi demo (làm một lần)

- [ ] File khóa service account: `D:\mq\DACN2\secrets\meowcoffee-chatbot-sa.json` (ngoài repo).
- [ ] Môi trường Python của backend: `chatbot_backend\.venv` đã cài đủ (`pip install -r requirements.txt`).
- [ ] Model `meow-tools-v2` đã có trong Ollama (bước 1b, làm một lần). Kiểm tra: `ollama list`.
- [ ] `chatbot_backend\.env`: `LLM_MODE=local`, `LOCAL_LLM_MODEL=meow-tools-v2`, `LLM_TIMEOUT=15`, `CHAT_DEBUG_LOG` tắt.
- [ ] `.env` của app (thư mục gốc): `ASSISTANT_TIMEOUT_SECONDS=40` và `ASSISTANT_API` đúng thiết bị (bước 3).
- [ ] `pytest` xanh: `cd chatbot_backend; .venv\Scripts\python.exe -m pytest -q`.

**Chỉ khi demo trên iPhone**, thêm:

- [ ] Firewall: rule "Meow chatbot 8000" (TCP 8000, Private) đã có; Wi-Fi của máy Windows ở chế độ **Private**.
- [ ] iPhone đã cài `.ipa` bản demo (profile `demo-chatbot` trong `builder.json`) và đã cho phép "mạng cục bộ".
- [ ] IP máy Windows **trùng** với `ASSISTANT_API` trong profile `demo-chatbot` (hiện là `192.168.2.104`):

  ```powershell
  (Get-NetIPAddress -AddressFamily IPv4 -InterfaceAlias 'Wi-Fi').IPAddress
  ```

  Khác IP → sửa `builder.json` rồi build lại: `builder ios build --profile demo-chatbot --unsigned`.
  Profile `demo-chatbot` chưa có `ASSISTANT_TIMEOUT_SECONDS`; không khai báo thì app chỉ chờ **7 giây**, ngắn hơn nhiều lượt của model local.
  Trước khi build cho iPhone, thêm `"ASSISTANT_TIMEOUT_SECONDS": "40"` vào `env` của profile đó.
  (`builder` luôn chạy workflow trên nhánh `main`; mã nguồn lấy từ thư mục làm việc.)

## 1. Bật model (máy local)

Dùng `LLM_MODE=local` trong `chatbot_backend\.env` (mẫu ở `.env.example`), đổi xong khởi động lại backend. Làm theo **bước 1b**.

| `LLM_MODE` | Model chạy ở đâu | Làm gì trước |
|---|---|---|
| `kaggle` (mặc định trong code) | GPU T4 trên Kaggle, qua Cloudflare tunnel + token | **Tạm gác, chưa dùng được** (bước 1a) |
| `local` | Ollama trên chính máy chạy backend | Bước 1b |

Nơi đã chọn không trả lời → chatbot báo lỗi AI + nút nhân viên, **không** tự chuyển sang nơi kia.
Lưu ý: biến môi trường đặt trong cửa sổ PowerShell (`$env:LLM_MODE = …`) được ưu tiên hơn `.env`.

### 1a. Bật model trên Kaggle: TẠM GÁC

> **Chưa dùng được với bản này (13/12/2026).** Notebook Kaggle còn phục vụ `meow-intent` (cách A), không hợp với cách gọi công cụ của
> backend. Hiện chỉ dùng `LLM_MODE=local` (bước 1b). Công tắc `LLM_MODE` vẫn giữ; cập nhật notebook để phục vụ `meow-tools-v2` là việc làm sau.
> Các bước dưới đây chỉ đúng khi quay về cách A.

1. Mở notebook phục vụ trên Kaggle (`notebook3b2003d568`, tiêu đề "Meow Coffee — phục vụ model chatbot…").
2. **Settings** → Accelerator = **GPU T4 x2**, Internet **On**.
3. **Run All**. Có thể phải xếp hàng chờ GPU vài phút.
4. Ô 5 in dòng JSON `{"url": "https://….trycloudflare.com", "token": "…", "model": "meow-intent"}`.
   Chép **nguyên dòng** vào `D:\mq\DACN2\secrets\kaggle_llm.json` (ghi đè).
5. Giữ tab Kaggle mở suốt buổi.

Kiểm tra:

```powershell
. chatbot_backend\scripts\env.ps1; chatbot_backend\.venv\Scripts\python.exe chatbot_backend\scripts\llm_ping.py
```

Mong đợi: `[OK] Không token → 401; có token → 200`.

### 1b. Chạy model trên máy local (Ollama)

Làm một lần cho mỗi máy / mỗi bản model:

1. Cài Ollama: <https://ollama.com/download>. Ollama chỉ nghe `127.0.0.1` — **không** đặt `OLLAMA_HOST=0.0.0.0`.
2. File model `meow-tools-v2-q4_k_m.gguf` để ở `D:\mq\DACN2\models\` (**ngoài repo**). Chưa có thì tải từ Google Drive
   `MyDrive/meow-tools-v2/out/`.
3. Tạo model `meow-tools-v2`; script tự so khuôn chat với lúc train, báo lệch thì **không** dùng:

   ```powershell
   chatbot_backend\scripts\setup_tools_model.ps1
   ```

4. Trong `chatbot_backend\.env` ghi `LLM_MODE=local`, `LOCAL_LLM_MODEL=meow-tools-v2`, `LLM_TIMEOUT=15`. Máy không có GPU NVIDIA sẽ chậm hơn
   nhiều (khoảng 20 s mỗi câu); phải đặt `LLM_TIMEOUT=60` và `ASSISTANT_TIMEOUT_SECONDS=120`.

`ollama ps` báo khoảng 34% CPU / 66% GPU trên RTX 3050 4 GB là bình thường. Quay về cách A cần model khác (`meow-intent`):
xem "Các bước merge" trong `ban-giao-phien-chatbot.md`.

Kiểm tra (mỗi buổi): biểu tượng Ollama đang chạy ở khay hệ thống, rồi

```powershell
chatbot_backend\.venv\Scripts\python.exe chatbot_backend\scripts\llm_ping.py
```

Mong đợi: `[OK] Ollama … trên máy này, có model meow-tools-v2`. Lệnh này cũng nạp sẵn model, nên câu hỏi đầu tiên không phải chờ nạp.
`scripts\eval.py` và `scripts\latency.py` là của cách A, không dùng với `meow-tools-v2`. Chấm `meow-tools-v2`: `scripts\eval_val_v5.py`.

## 2. Bật backend

```powershell
. chatbot_backend\scripts\env.ps1; cd chatbot_backend; .venv\Scripts\uvicorn.exe app.main:create_app --factory --host 0.0.0.0 --port 8000
```

Chỉ demo trên Chrome thì đổi `0.0.0.0` thành `127.0.0.1` để máy khác trong mạng không vào được.

Log phải có `chatbot Model: LOCAL Ollama http://127.0.0.1:11434 (meow-tools-v2), timeout 15s` và `products cập nhật: … món`.
**Không** được có dòng "Nhật ký thử nghiệm ĐANG BẬT".
Backend luôn dùng model thật (từ 11/12/2026 đã bỏ `USE_MOCK_LLM` / MockLLM). Nơi đã chọn chưa chạy → chatbot báo lỗi AI.

Kiểm tra từ iPhone (cùng Wi-Fi): Safari mở `http://192.168.2.104:8000/health` → `{"ok":true,"menu_ready":true}`.

## 3. Mở app

Địa chỉ backend và thời gian chờ lấy từ `.env` của app (thư mục gốc). `.env` được **ưu tiên hơn** `--dart-define`, nên đổi thiết bị thì sửa
`.env` rồi chạy / build lại:

```text
ASSISTANT_API=http://localhost:8000
ASSISTANT_TIMEOUT_SECONDS=40
```

- **Chrome** (máy Windows): `ASSISTANT_API=http://localhost:8000`.

  ```powershell
  flutter build web
  ```

  ```powershell
  chatbot_backend\.venv\Scripts\python.exe -m http.server 5051 --bind 127.0.0.1 --directory build\web
  ```

  Mở <http://localhost:5051>. Hoặc chạy thẳng: `flutter run -d chrome`.
- **Android Emulator**: `ASSISTANT_API=http://10.0.2.2:8000` (địa chỉ máy Windows nhìn từ Emulator), rồi `flutter run -d <id>`
  (`<id>` xem bằng `flutter devices`, thường là `emulator-5554`).
- **iPhone**: dùng bản `.ipa` đã cài (xem mục 0).

Đăng nhập tài khoản **khách** → nút **Trợ lý AI** góc phải Trang chủ.

### Xóa lịch sử chat trợ lý trước khi demo

Trong màn Hỏi trợ lý AI, bấm biểu tượng **thùng rác** ở góc trên bên phải → **Xóa**. Model đọc 6 lượt gần nhất, nên câu hỏi thử cũ có thể
làm lệch câu trả lời. Xóa rồi không khôi phục được; chỉ xóa lịch sử với trợ lý AI của tài khoản đang đăng nhập.

## 4. Kịch bản demo gợi ý

| Hỏi | Thấy |
|---|---|
| Trà gừng mật ong có size L không? | Có các size: S, M |
| Bạc xỉu bao nhiêu tiền? | S 25.000 / M 30.000 / L 35.000 |
| Matcha latte có những gì? | Bột trà xanh Nhật Bản, sữa tươi |
| Size M giá bao nhiêu? | Matcha Latte size M 30.000 (nhớ ngữ cảnh) |
| Có bán trà sữa trân châu đường đen không? | Quán chưa có món này |
| Gợi ý món mát dưới 30k | Thẻ 5 món đá dưới 30.000đ (có thể hỏi vị trí trước; bỏ qua cũng được) |
| Số 2 | Giá của đúng món thứ hai trong thẻ |
| Rẻ hơn | Món đá rẻ hơn, hoặc nói rõ món vừa gợi ý đã là rẻ nhất |
| Mình dị ứng sữa thì uống món nào được? | Nút **Chat với nhân viên** (không tư vấn dị ứng) |
| Quán ở đâu? | Địa chỉ quán |

Đã chạy thử với `meow-tools-v2` ngày 14/12/2026 (menu chụp sẵn), 9 câu đúng; câu thứ tư đã đổi cách hỏi (mới thử riêng câu này, model chọn đúng giá size M). Đừng hỏi trống "Còn size M thì sao?": ngay sau câu hỏi
thành phần, model mới chỉ liệt kê các size, không nói giá.

**Tránh khi demo** (lỗi đã biết): "trà đá size M" (bot hỏi lại món nào), "có món nào rẻ không" ngay sau chuỗi
"rẻ hơn" (có thể bị kẹt). Danh sách đủ: mục 6 của `ban-giao-phien-chatbot.md`.

Mỗi lượt có gọi model trên app thường mất khoảng 3–6,5 giây; lượt phải gọi lại model hoặc Firestore chậm có thể tới khoảng 11 giây.

Thêm: đổi giá một món trên trang quản lý → hỏi lại → thấy giá mới; đăng nhập tài khoản khác → không thấy lịch sử cũ.

## 5. Xử lý sự cố

| Triệu chứng | Nguyên nhân / cách xử lý |
|---|---|
| Ô 5 Kaggle: `quick tunnel provisioning failed with status 429` | Cloudflare giới hạn tạo tunnel. Đợi 2–3 phút rồi **chạy lại riêng ô 5** (ô 5 tự tắt proxy/tunnel cũ). |
| `llm_ping.py` báo `ConnectError` (kaggle) | Notebook đã tắt hoặc chưa chép JSON mới. Làm lại bước 1a. |
| `llm_ping.py` báo `ConnectError` (local) | Ollama chưa chạy: mở ứng dụng Ollama (hoặc `ollama serve`). |
| `llm_ping.py`: Ollama chưa có model `meow-tools-v2` | Chạy `scripts\setup_tools_model.ps1` (bước 1b). |
| Log ghi `(meow-intent)` thay vì `(meow-tools-v2)` | `LOCAL_LLM_MODEL` trong `chatbot_backend\.env` còn để model cũ. Sửa rồi khởi động lại backend. |
| App báo lỗi sau đúng 7 giây | App chưa có `ASSISTANT_TIMEOUT_SECONDS=40` → thêm vào `.env` của app, build lại. |
| Trợ lý trả lời lệch, cứ nhắc món cũ | Lịch sử thử còn lại → xóa lịch sử chat trợ lý (mục 3). |
| Backend dừng ngay: `LLM_MODE='…' không hợp lệ` | Gõ sai trong `.env` — chỉ nhận `kaggle` hoặc `local`. |
| Chế độ local: câu nào cũng "trợ lý đang tạm nghỉ" | Máy chạy CPU chậm hơn `LLM_TIMEOUT` → tăng, ví dụ `LLM_TIMEOUT=60` (và `ASSISTANT_TIMEOUT_SECONDS=120` của app), khởi động lại backend. |
| Mọi câu trả lời là "trợ lý đang tạm nghỉ" + nút nhân viên | Local: Ollama chưa chạy. Chỉ khi dùng Kaggle (cách A): tunnel rớt / hết session. Kiểm tra tab Kaggle, chạy lại ô 5, chép JSON mới — **không cần** khởi động lại backend (backend đọc lại file). |
| iPhone báo không kết nối được trợ lý | Khác Wi-Fi hoặc đang dùng 4G/5G (IP nội bộ không tới được); Wi-Fi đang ở chế độ Public; backend chưa chạy với `--host 0.0.0.0`; IP máy đổi. Thử Safari mở `/health`. |
| Không thấy mục "Hỏi trợ lý AI" | Bản build không có `ASSISTANT_API` (build không qua profile `demo-chatbot`), hoặc đang đăng nhập tài khoản nhân viên/quản lý. |
| uvicorn báo `Attribute "app" not found` | Thiếu `create_app --factory` trong lệnh. |

## 6. Kết thúc buổi

1. Có thể thoát Ollama ở khay hệ thống. (Chỉ khi dùng Kaggle: **Stop session**.)
2. Tắt backend và app web (Ctrl+C trong từng cửa sổ).
3. Tùy chọn: chuyển Wi-Fi về Public / xóa rule firewall:

   ```powershell
   Remove-NetFirewallRule -DisplayName "Meow chatbot 8000"
   ```
