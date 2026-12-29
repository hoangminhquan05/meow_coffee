# Meow Coffee: Ứng dụng quản lý & kinh doanh quán cà phê đa nền tảng

Meow Coffee là ứng dụng đa nền tảng viết bằng **Flutter** (Android, iOS, Web) cho bốn vai trò trong cùng một mã nguồn: khách hàng, nhân viên, shipper và quản lý (admin).

Backend gồm **Cloudflare Worker** (TypeScript) xử lý đơn hàng, thanh toán, điều phối giao hàng và máy chủ **FastAPI** kết nối **Gemini 3.5 Flash-Lite** làm trợ lý AI tư vấn món. Dữ liệu lưu thời gian thực trên **Firebase Cloud Firestore**. Ứng dụng vẫn chạy đầy đủ chức năng bán hàng nếu không bật trợ lý AI.

[Chức năng](#features) · [Kiến trúc](#architecture) · [Cài đặt](#backend-setup) · [Chạy backend](#starting-the-backend) · [Chạy app](#starting-the-frontend) · [Kiểm thử](#testing-instructions) · [API](#api-documentation) · [Hướng dẫn sử dụng](#user-manual) · [Trợ lý AI](#chatbot-ai)

| Bạn muốn làm gì? | Bắt đầu từ đâu? |
|---|---|
| Chạy app với backend có sẵn của nhóm | Điền `.env` theo thông số nộp kèm rồi xem [Starting the Frontend](#starting-the-frontend). Để trống `ASSISTANT_API` nếu chưa chạy chatbot. |
| Tự dựng hệ thống mới từ đầu | Làm theo [Backend Setup](#backend-setup) → [Starting the Backend](#starting-the-backend) → [User Manual](#user-manual). |
| Chạy thử trợ lý AI | Cấu hình khóa Gemini ở mục [FastAPI](#fastapi), rồi điền `ASSISTANT_API` trong `.env` của Flutter. |
| Chạy kiểm thử tự động | Xem [Automated tests](#automated-tests) (không cần gọi Gemini thật). |

## Features

1. **Khách hàng**
   - Đăng ký, đăng nhập, xác minh email hoặc OTP, quên/đổi mật khẩu, đổi ảnh đại diện.
   - Xem thực đơn theo danh mục, tìm kiếm, xem chi tiết món, banner và món bán chạy.
   - Giỏ hàng theo size, nóng/lạnh, số lượng, ghi chú; đồng bộ giữa các thiết bị.
   - Sổ địa chỉ (tối đa 3), ghim vị trí trên bản đồ, tự tính phí giao hàng.
   - Đặt đơn online, thanh toán tiền mặt (COD) hoặc chuyển khoản VietQR tự xác nhận.
   - Theo dõi đơn và vị trí shipper theo thời gian thực, hủy đơn, đặt lại đơn cũ.
   - Nhắn tin với quán và shipper; hỏi trợ lý AI về món, giá, phí giao và nhận gợi ý món.
2. **Nhân viên**
   - Bán tại quầy: chọn bàn hoặc mang đi, thu tiền mặt hoặc VietQR tự xác nhận, xuất hóa đơn PDF.
   - Xử lý đơn online: xác nhận, từ chối, pha chế, bỏ món hết, báo pha xong, hủy đơn.
   - Theo dõi shipper đang trong ca, mời lại, gán/đổi shipper, cho giao lại đơn thất bại.
   - Trả lời khách trong hộp thư chung, đánh dấu món hết hàng, tạm ngưng nhận đơn online.
3. **Shipper**
   - Bắt đầu và kết thúc ca; tự gửi vị trí GPS khi đang trong ca.
   - Nhận hoặc từ chối lời mời giao đơn (60 giây), xem lộ trình trên bản đồ.
   - Cập nhật đã lấy hàng, đã đến nơi, đã giao, giao thất bại; xem lịch sử giao và tiền COD đang giữ.
4. **Admin Panel**
   - Quản lý sản phẩm, banner, bàn, tài khoản nhân viên và shipper.
   - Cài đặt vị trí quán, giờ nhận đơn, bán kính giao, đơn tối thiểu và phí giao hàng.
   - Xử lý giao dịch chuyển khoản không khớp, hoàn tiền thủ công, đối soát COD, xem hiệu suất shipper.
   - Thống kê doanh thu theo thời gian, kênh bán, nhân viên, hình thức thanh toán và món bán chạy.

## Architecture

```mermaid
flowchart LR
    App["Flutter · 4 vai trò"] --> Auth["Firebase Auth"]
    App <-->|"Realtime"| DB[("Cloud Firestore")]
    App -->|"Đơn online, thanh toán, điều phối"| W["Cloudflare Worker"]
    Pay["SePay"] -->|"Webhook"| W
    W <--> DB
    App -->|"Trợ lý AI, thời tiết"| AI["FastAPI"]
    AI <--> DB
    AI <-->|"Gemini API"| G["Gemini 3.5 Flash-Lite"]
    AI -->|"Tùy chọn"| O["OpenWeatherMap"]
```

| Thư mục / File | Vai trò |
|---|---|
| [lib/](lib/) | Ứng dụng Flutter: giao diện, phân quyền [route_guard.dart](lib/core/route_guard.dart), models, providers, services |
| [worker/](worker/) | Cloudflare Worker (TypeScript): tạo đơn, đối soát SePay, điều phối shipper và cron mỗi phút |
| [chatbot_backend/](chatbot_backend/) | Máy chủ FastAPI: công cụ tra cứu thực đơn, gợi ý món, lưới an toàn và lịch sử hội thoại |
| [firestore.rules](firestore.rules) · [firestore.indexes.json](firestore.indexes.json) | Quy tắc phân quyền dữ liệu và chỉ mục Cloud Firestore |
| [test/](test/) · [worker/test/](worker/test/) · [chatbot_backend/tests/](chatbot_backend/tests/) · [firestore-tests/](firestore-tests/) | Bộ kiểm thử tự động cho từng thành phần |

## Technology Stack

### Frontend Libraries

- Flutter 3.47.2, Dart 3.13.2, Provider
- Firebase Core, Firebase Auth, Cloud Firestore
- flutter_map, latlong2, geolocator (bản đồ và định vị)
- image_picker, cached_network_image, flutter_svg
- qr_flutter (mã QR), pdf (xuất hóa đơn), flutter_ringtone_player (âm báo đơn/tin nhắn)
- http, crypto, intl, flutter_dotenv, shared_preferences, url_launcher

### Backend Libraries

- Firebase Authentication, Cloud Firestore, Security Rules
- Cloudflare Workers, TypeScript, Wrangler, Vitest
- Python 3.13, FastAPI, Uvicorn, Pydantic, firebase-admin, RapidFuzz, HTTPX, python-dotenv, pytest
- Gemini API qua chuẩn tương thích OpenAI (`gemini-3.5-flash-lite`)
- VietQR, SePay (thanh toán chuyển khoản), Cloudinary (ảnh), EmailJS (email), OpenWeatherMap (thời tiết)
- OpenStreetMap, OSRM, Valhalla, Vietmap (bản đồ và quãng đường)

## Backend Setup

### Prerequisites

Mở PowerShell tại thư mục dự án (cần cài sẵn **Flutter 3.47.2**, **Node.js**, **Firebase CLI** và **Python 3.13** nếu chạy trợ lý AI):

```powershell
git clone https://github.com/hoangminhquan05/meow_coffee.git
cd meow_coffee
Copy-Item .env.example .env
```

### Firebase

1. Tạo project trên Firebase Console, bật **Cloud Firestore** và **Authentication** (Email/Password; bật thêm Phone nếu dùng OTP).
2. Thêm ứng dụng Android, iOS, Web vào project và điền thông số vào `.env` theo mẫu [.env.example](.env.example).
3. Vào **Project settings → Service accounts → Generate new private key** để tải file JSON khóa quản trị, lưu **ngoài thư mục dự án** (ví dụ `D:\secrets\service-account.json`).

> **Lưu ý khi tự tạo project Firebase mới:** nhớ đổi mã project tương ứng trong [.firebaserc](.firebaserc), `FIREBASE_PROJECT_ID` của [worker/wrangler.toml](worker/wrangler.toml) và hằng `PROJECT_ID` trong [chatbot_backend/app/config.py](chatbot_backend/app/config.py).

### Environment Variables

**1. Ứng dụng Flutter (`.env` ở thư mục gốc):**

| Biến | Dùng cho |
|---|---|
| `FIREBASE_*` | Cấu hình Firebase cho Android, iOS và Web |
| `ORDER_API_BASE_URL` | Địa chỉ Cloudflare Worker |
| `CLOUDINARY_*` | Lưu ảnh sản phẩm, banner, ảnh đại diện và ảnh chat |
| `EMAILJS_*` | Gửi email mật khẩu ban đầu cho nhân viên và mã OTP |
| `VIETQR_*` | Tài khoản ngân hàng nhận tiền in trên mã QR |
| `VIETMAP_API_KEY` | Tìm kiếm địa chỉ trên bản đồ (để trống nếu không dùng) |
| `ASSISTANT_API` | Địa chỉ máy chủ trợ lý AI (để trống sẽ ẩn nút trợ lý) |
| `ASSISTANT_TIMEOUT_SECONDS` | Số giây chờ trợ lý trả lời (mặc định `7`, đề xuất đặt `20`) |
| `AUTH_PHONE_TEST_MODE` | Đặt `true` khi thử OTP bằng số điện thoại test trên bản debug |

**2. Cloudflare Worker (nạp qua `wrangler secret put`):**

| Biến | Dùng cho |
|---|---|
| `FIREBASE_SERVICE_ACCOUNT` | Nội dung JSON khóa service account của Firebase |
| `SEPAY_API_KEY` | Khóa xác thực cho webhook SePay |

**3. Máy chủ Trợ lý AI (`chatbot_backend/.env` và biến môi trường):**

| Biến | Dùng cho |
|---|---|
| `FIREBASE_PROJECT_ID` | Mã project Firebase |
| `GOOGLE_APPLICATION_CREDENTIALS` | Đường dẫn file JSON khóa service account (để ngoài thư mục dự án) |
| `LLM_MODE` | Đặt `api` để dùng Gemini API |
| `API_LLM_URL`, `API_LLM_MODEL` | Endpoint và tên mô hình (`gemini-3.5-flash-lite`) |
| `API_LLM_KEY_FILE` | Đường dẫn file văn bản chứa khóa Gemini API (để ngoài thư mục dự án) |
| `LLM_TIMEOUT` | Số giây chờ mô hình trả lời (đề xuất `15`) |
| `OWM_API_KEY` | Khóa OpenWeatherMap (không bắt buộc) |

> Không đưa `.env`, `worker/.dev.vars`, file khóa service account và khóa Gemini lên GitHub.

## Starting the Backend

### Firestore

Triển khai Security Rules và chỉ mục lên Firestore (chạy tại thư mục gốc):

```powershell
npm install -g firebase-tools
firebase login
firebase deploy --only firestore --project <ma-project-firebase>
```

### Cloudflare Worker

Triển khai Worker lên Cloudflare và điền URL trả về vào `ORDER_API_BASE_URL` trong `.env`:

```powershell
cd worker
npm install
npx wrangler login
Get-Content -Raw "D:\secrets\service-account.json" | npx wrangler secret put FIREBASE_SERVICE_ACCOUNT
npx wrangler secret put SEPAY_API_KEY
npm run deploy
```

- **Chạy thử trên máy:** tạo `worker/.dev.vars` có dòng `FIREBASE_SERVICE_ACCOUNT=<JSON trên một dòng>`, rồi chạy `npm run dev` (địa chỉ `http://localhost:8787`).
- **Tự xác nhận VietQR:** trên SePay, tạo webhook tiền vào trỏ tới `https://<dia-chi-worker>/webhooks/sepay` (xác thực `API Key` trùng `SEPAY_API_KEY`, dùng cùng tài khoản ngân hàng đã khai báo ở `VIETQR_*`).

### FastAPI

Bỏ qua mục này nếu không bật trợ lý AI. Lưu khóa Gemini vào một file ngoài dự án (ví dụ `D:\secrets\gemini_key.txt`), tạo môi trường Python một lần:

```powershell
cd chatbot_backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock.txt
Copy-Item .env.example .env
```

Mở `chatbot_backend/.env` và cập nhật các dòng sau:

```dotenv
LLM_MODE=api
LLM_TIMEOUT=15
API_LLM_URL=https://generativelanguage.googleapis.com/v1beta/openai
API_LLM_MODEL=gemini-3.5-flash-lite
API_LLM_KEY_FILE=D:/secrets/gemini_key.txt
```

Khởi động máy chủ FastAPI:

```powershell
$env:FIREBASE_PROJECT_ID = "<ma-project-firebase>"
$env:GOOGLE_APPLICATION_CREDENTIALS = "D:\secrets\service-account.json"
.\.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

> **Kiểm tra backend:** mở `/health` của Worker và `http://localhost:8000/health` (đợi `ok` và `menu_ready` cùng bằng `true`). Không nhập thông tin cá nhân hoặc nhạy cảm khi thử với gói Gemini miễn phí.

## Starting the Frontend

Điền địa chỉ backend vào `.env` gốc tùy theo thiết bị chạy thử (không thêm `/orders` hay `/assistant/chat` ở cuối):

| Thiết bị chạy app | `ORDER_API_BASE_URL` (khi chạy local) | `ASSISTANT_API` (khi chạy local) |
|---|---|---|
| Chrome (cùng máy) | `http://localhost:8787` | `http://localhost:8000` |
| Android Emulator | `http://10.0.2.2:8787` | `http://10.0.2.2:8000` |
| Điện thoại thật | URL HTTPS của Worker trên Cloudflare | `http://<IPv4-may-chu>:8000` (cùng Wi-Fi, chạy Uvicorn với `--host 0.0.0.0`) |

Tải thư viện và khởi chạy ứng dụng từ thư mục gốc:

```powershell
flutter pub get
flutter run -d chrome
```

*(Với điện thoại đang cắm cáp, dùng `flutter run`. Khởi động lại ứng dụng mỗi khi sửa `.env`.)*

## Testing Instructions

### Android, iOS và Web

1. **For Android Users:** bật Gỡ lỗi USB, cắm máy rồi chạy `flutter run`; hoặc đóng gói bằng `flutter build apk --release` (file nằm tại `build/app/outputs/flutter-apk/app-release.apk`).
2. **For iOS Users:** cắm iPhone vào máy Mac có Xcode và chạy `flutter run`; hoặc dùng workflow **iOS Build** trong tab Actions trên GitHub (cần khai báo secret `ENV_FILE` và chứng chỉ ký nếu cài lên thiết bị thật).
3. **For Web Users:** chạy `flutter run -d chrome` (khi gọi trợ lý AI local cần mở qua `localhost` hoặc `127.0.0.1`).

### Automated tests

Chạy từ thư mục gốc dự án sau khi đã cài thư viện của từng phần:

| Thành phần | Lệnh kiểm thử |
|---|---|
| Flutter App | `flutter test` |
| Cloudflare Worker | `npm --prefix worker run typecheck` và `npm --prefix worker test` |
| FastAPI Chatbot | `.\chatbot_backend\.venv\Scripts\python.exe -m pytest chatbot_backend\tests` |
| Firestore Rules | `firebase emulators:exec --only firestore --project demo-meowcoffee "npm --prefix firestore-tests test"` *(cần Java 11+, xem [firestore-tests/README.md](firestore-tests/README.md))* |

## API Documentation

Trừ `GET /health` và webhook SePay, mọi API đều yêu cầu header `Authorization: Bearer <Firebase ID token>`.

| API | Dịch vụ | Bên gọi | Chức năng |
|---|---|---|---|
| `POST /orders` | Worker | Khách hàng | Tạo đơn online, máy chủ tự tính giá và phí giao |
| `POST /orders/{id}/cancel` | Worker | Khách hàng | Hủy đơn khi quán chưa xác nhận |
| `POST /webhooks/sepay` | Worker | SePay | Báo tiền vào, tự khớp đơn online và QR tại quầy |
| `POST /admin/payments/{id}/resolve` | Worker | Admin | Xử lý giao dịch chuyển khoản không khớp |
| `POST /shipper/shift` | Worker | Shipper | Bắt đầu và kết thúc ca làm việc |
| `POST /shipper/orders/{id}` | Worker | Shipper | Cập nhật từng bước giao hàng |
| `POST /dispatch/{id}` | Worker | Nhân viên, admin | Báo pha xong, mời/gán shipper, giao lại, hủy |
| `POST /dispatch/{id}/respond` | Worker | Shipper | Nhận hoặc từ chối lời mời giao đơn |
| `POST /assistant/chat` | FastAPI | Khách hàng | Hỏi trợ lý AI về món, giá, phí giao và gợi ý |
| `POST /assistant/weather` | FastAPI | Khách hàng | Xem thời tiết tại vị trí khách chọn |
| `GET, DELETE /assistant/history` | FastAPI | Khách hàng | Xem hoặc xóa lịch sử trò chuyện với trợ lý |
| `GET /health` | Cả hai | Mọi người | Kiểm tra trạng thái máy chủ |

Chi tiết payload xem thêm tại [worker/README.md](worker/README.md) và Swagger UI `http://localhost:8000/docs` khi FastAPI đang chạy.

## User Manual

### 1. Backend

**Setup database:**

1. Hoàn tất tạo project Firebase và deploy Firestore Rules + chỉ mục như phần [Starting the Backend](#starting-the-backend).
2. Trong **Firebase Authentication**, thêm người dùng đầu tiên (Email/Password) và sao chép `UID`.
3. Trong **Cloud Firestore**, tạo document `users/{uid}` với các trường: `name`, `email`, `phone`, `avt_url` (chuỗi, có thể để rỗng), `role` = `admin` (chuỗi) và `is_active` = `true` (boolean).
4. Đăng nhập app bằng tài khoản admin, vào **Tài khoản → Cài đặt quán**, ghim vị trí quán trên bản đồ rồi bấm **Lưu cài đặt**.
5. Thêm sản phẩm, bàn, banner và tạo tài khoản nhân viên/shipper để bắt đầu vận hành.

**Username, password:**

| Vai trò | Cách có tài khoản |
|---|---|
| Admin | Tạo trực tiếp trên Firebase Console như bước 2–3 |
| Nhân viên, shipper | Admin tạo trong **Tài khoản → Quản lý nhân viên** (mật khẩu ban đầu gửi qua email) |
| Khách hàng | Tự đăng ký trên ứng dụng rồi xác minh qua email hoặc OTP |

*(Tài khoản demo nằm trong tài liệu nộp kèm vì kho mã nguồn là công khai. Gửi SMS OTP thật cần Firebase gói Blaze; khi chưa bật, khách xác minh bằng email hoặc thử bằng số test với `AUTH_PHONE_TEST_MODE=true`.)*

### 2. Frontend

1. **Khách hàng:** tab **Thực đơn** chọn món → **Giỏ** → chọn địa chỉ & thanh toán → tab **Đơn** theo dõi trực tiếp. Nút **Hỏi trợ lý AI** nằm ở **Trang chủ**.
2. **Nhân viên:** tab **Sản phẩm** chọn món → **Giỏ hàng** → thu tiền & xuất hóa đơn PDF; tab **Đơn online** để xác nhận, pha chế và báo pha xong.
3. **Shipper:** tab **Giao hàng** → bắt đầu ca → nhận lời mời → cập nhật từng bước tới khi giao hoàn tất.
4. **Admin:** tab **Tài khoản** quản lý sản phẩm, nhân viên, banner, bàn, xem thống kê, xử lý hoàn tiền, đối soát COD và cài đặt quán.

## Chatbot AI

Khách mở **Trang chủ → Hỏi trợ lý AI** để tra cứu dữ liệu thật từ thực đơn và cài đặt của quán (các câu hỏi liên quan dị ứng/sức khỏe hoặc đặt đơn sẽ được hướng dẫn chuyển sang **Chat với nhân viên** / giỏ hàng):

| Câu hỏi mẫu để thử | Kết quả |
|---|---|
| `"Trà đào cam sả có những size nào?"` | Báo các size và giá bán thực tế trong thực đơn |
| `"Gợi ý trà trái cây dưới 30 nghìn"` | Hiển thị các thẻ món khớp loại đồ uống và ngân sách |
| `"Món thứ hai có những thành phần gì?"` | Tra nguyên liệu của món trên thẻ vừa gợi ý |
| `"Đơn tối thiểu để được giao là bao nhiêu?"` | Báo mức đơn tối thiểu và chính sách phí giao của quán |

## Nhóm thực hiện

- hoangminhquan05
- nguyenthithanhthao04
