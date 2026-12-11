# Demo runbook — trợ lý AI Meow Coffee

Thứ tự bật cho một buổi demo. Cập nhật 09/12/2026. Mọi lệnh chạy trong PowerShell, tại `D:\mq\DACN2\meow_coffee`.

## 0. Trước buổi demo (làm một lần)

- [ ] File khóa service account: `D:\mq\DACN2\secrets\meowcoffee-chatbot-sa.json` (ngoài repo).
- [ ] Môi trường Python của backend: `chatbot_backend\.venv` đã cài đủ (`pip install -r requirements.txt`).
- [ ] `pytest` xanh: `cd chatbot_backend; .venv\Scripts\python.exe -m pytest -q`.
- [ ] Firewall: rule "Meow chatbot 8000" (TCP 8000, Private) đã có; Wi-Fi của máy Windows ở chế độ **Private**.
- [ ] iPhone đã cài `.ipa` bản demo (profile `demo-chatbot` trong `builder.json`) và đã cho phép "mạng cục bộ".
- [ ] IP máy Windows **trùng** với `ASSISTANT_API` trong profile `demo-chatbot` (hiện là `192.168.2.104`):

  ```powershell
  (Get-NetIPAddress -AddressFamily IPv4 -InterfaceAlias 'Wi-Fi').IPAddress
  ```

  Khác IP → sửa `builder.json` rồi build lại: `builder ios build --profile demo-chatbot --unsigned`.
  (`builder` luôn chạy workflow trên nhánh `main`; mã nguồn lấy từ thư mục làm việc.)

## 1. Bật model trên Kaggle (~5–10 phút)

1. Mở notebook phục vụ trên Kaggle (`notebook3b2003d568`, tiêu đề "Meow Coffee — phục vụ model chatbot…").
2. **Settings** → Accelerator = **GPU T4 x2**, Internet **On**.
3. **Run All**. Có thể phải xếp hàng chờ GPU vài phút.
4. Ô 5 in dòng JSON `{"url": "https://….trycloudflare.com", "token": "…", "model": "meow-intent"}`.
   Chép **nguyên dòng** vào `D:\mq\DACN2\secrets\kaggle_llm.json` (ghi đè).
5. Giữ tab Kaggle mở suốt buổi.

Kiểm tra:

```powershell
. chatbot_backend\scripts\env.ps1; chatbot_backend\.venv\Scripts\python.exe chatbot_backend\scripts\kaggle_ping.py
```

Mong đợi: `[OK] Không token → 401; có token → 200`.

## 2. Bật backend

```powershell
. chatbot_backend\scripts\env.ps1; cd chatbot_backend; .venv\Scripts\uvicorn.exe app.main:create_app --factory --host 0.0.0.0 --port 8000
```

Log phải có `chatbot Model: Kaggle (OllamaLLM)` và `products cập nhật: … món`.
Backend luôn dùng model thật (từ 11/12/2026 đã bỏ `USE_MOCK_LLM` / MockLLM). Notebook phục vụ trên Kaggle chưa chạy → chatbot báo lỗi AI.

Kiểm tra từ iPhone (cùng Wi-Fi): Safari mở `http://192.168.2.104:8000/health` → `{"ok":true,"menu_ready":true}`.

## 3. Mở app

- **iPhone**: mở app → đăng nhập tài khoản khách → **Tài khoản → Hỏi trợ lý AI**.
- **Chrome** (máy Windows):

  ```powershell
  flutter run -d chrome --dart-define=ASSISTANT_API=http://localhost:8000
  ```

  Hoặc dùng bản build sẵn: `flutter build web --dart-define=ASSISTANT_API=http://localhost:8000`, rồi phục vụ `build/web` ở cổng 5051 (cấu hình `meow-web` trong `.claude/launch.json`).
- **Android Emulator**: `flutter run -d <id> --dart-define=ASSISTANT_API=http://10.0.2.2:8000` (`<id>` xem bằng `flutter devices`, thường là `emulator-5554`). `10.0.2.2` là địa chỉ máy Windows nhìn từ Emulator.

## 4. Kịch bản demo gợi ý

| Hỏi | Thấy |
|---|---|
| Bạc xỉu bao nhiêu tiền? | S 25.000 / M 30.000 / L 35.000 |
| Matcha latte có những gì? | Bột trà xanh Nhật Bản, sữa tươi |
| Còn size M thì sao? | Matcha Latte size M 30.000 (nhớ ngữ cảnh) |
| Trà gừng mật ong có size L không? | Chỉ có S, M |
| Có bán trà sữa trân châu đường đen không? | Quán không có món này |
| Mình dị ứng sữa thì uống món nào được? | Nút **Chat với nhân viên** (không tư vấn dị ứng) |
| Quán ở đâu? | Địa chỉ quán |

Thêm: đổi giá một món trên trang quản lý → hỏi lại → thấy giá mới; đăng nhập tài khoản khác → không thấy lịch sử cũ.

## 5. Xử lý sự cố

| Triệu chứng | Nguyên nhân / cách xử lý |
|---|---|
| Ô 5 Kaggle: `quick tunnel provisioning failed with status 429` | Cloudflare giới hạn tạo tunnel. Đợi 2–3 phút rồi **chạy lại riêng ô 5** (ô 5 tự tắt proxy/tunnel cũ). |
| `kaggle_ping.py` báo `ConnectError` | Notebook đã tắt hoặc chưa chép JSON mới. Làm lại bước 1. |
| Mọi câu trả lời là "trợ lý đang tạm nghỉ" + nút nhân viên | Backend không gọi được Kaggle (tunnel rớt / hết session). Kiểm tra tab Kaggle, chạy lại ô 5, chép JSON mới — **không cần** khởi động lại backend (backend đọc lại file). |
| iPhone báo không kết nối được trợ lý | Khác Wi-Fi hoặc đang dùng 4G/5G (IP nội bộ không tới được); Wi-Fi đang ở chế độ Public; backend chưa chạy với `--host 0.0.0.0`; IP máy đổi. Thử Safari mở `/health`. |
| Không thấy mục "Hỏi trợ lý AI" | Bản build không có `ASSISTANT_API` (build không qua profile `demo-chatbot`), hoặc đang đăng nhập tài khoản nhân viên/quản lý. |
| uvicorn báo `Attribute "app" not found` | Thiếu `create_app --factory` trong lệnh. |

## 6. Kết thúc buổi

1. Kaggle: **Stop session** (giữ quota GPU ~30 giờ/tuần).
2. Tắt backend (Ctrl+C trong cửa sổ uvicorn).
3. Tùy chọn: chuyển Wi-Fi về Public / xóa rule firewall:

   ```powershell
   Remove-NetFirewallRule -DisplayName "Meow chatbot 8000"
   ```
