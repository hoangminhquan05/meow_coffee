# Model card — `meow-intent`

Model nhận diện ý định cho trợ lý AI của Meow Coffee (giai đoạn 1). Cập nhật 09/12/2026.

## Model làm gì

Model **không viết câu trả lời cho khách**. Mỗi câu khách hỏi, model chỉ đọc câu đó (kèm tối đa 6 cặp hỏi–đáp gần nhất)
và trả về một **ý định** dạng JSON (khuôn `Intent` trong `app/schemas.py`):

| `action` | Khi nào | Trường đi kèm |
|---|---|---|
| `search_menu` | Hỏi về một món | `query` (tên món chép đúng chữ khách gõ), `field` = `price` / `sizes` / `ingredients` / `temperature` / `availability`, tùy chọn `size` (S/M/L), `temp` (hot/cold) |
| `faq` | Hỏi thông tin quán | `faq_topic` = `address` / `phone` / `online_order_hours` |
| `greet` | Chào, cảm ơn, tạm biệt | — |
| `ask_clarify` | Không rõ món nào hoặc hỏi gì | — |
| `handoff` | Dị ứng/sức khỏe, đặt hàng, đơn hàng, thanh toán, khuyến mãi, khiếu nại, xin gợi ý/so sánh món, gặp nhân viên, ngoài phạm vi | — |

Backend dùng ý định đó để tra **dữ liệu menu thật trên Firestore** và tự ghép câu trả lời (`app/answers.py`).
Vì vậy giá, size, thành phần, nóng/đá, còn bán luôn lấy từ dữ liệu; model không thể "bịa" giá hay thành phần.

## Model gốc và cách train

| | |
|---|---|
| Model gốc | Qwen3-4B-Instruct-2507 (bản 4-bit `unsloth/Qwen3-4B-Instruct-2507-unsloth-bnb-4bit`) |
| Phương pháp | LoRA bằng Unsloth: r = 16, alpha = 16, dropout 0; chỉ tính loss trên phần trả lời |
| Siêu tham số | 2 epoch, learning rate 1e-4 (linear, warmup 15 bước), batch 4 × tích lũy 2, `adamw_8bit`, max length 1024, seed 42 |
| Phần cứng | Kaggle GPU T4, khoảng 31 phút |
| Xuất bản | Gộp LoRA → GGUF `q4_k_m` (`meow-intent-q4_k_m.gguf`), chạy bằng Ollama trên Kaggle |
| Notebook | `kaggle/train_meow_kaggle.ipynb` (sinh từ `kaggle/build_train_notebook.py`) |

## Dữ liệu

| Tập | Số câu | Nguồn |
|---|---|---|
| train | 2100 | Sinh tự động (`datagen/`, `scripts/build_dataset.py`, seed 20261209) từ menu chụp `fixtures/menu_snapshot.json` |
| val | 211 | Sinh tự động, tách riêng; dùng để sửa lỗi |
| test | 107 | **Viết tay**, khóa lại, chưa từng dùng để chỉnh model |

Tập train phủ: hỏi giá/size/thành phần/nóng-đá/còn bán, món không có trong menu, câu hỏi FAQ, chào hỏi, câu mơ hồ,
handoff, và hội thoại nhiều lượt (câu nối tiếp, đổi món, câu "món đó" khi chưa có lịch sử…). Câu được viết cả có dấu,
không dấu, viết tắt, sai chính tả. Chi tiết số câu từng nhóm: `dataset/manifest.json`.

Dữ liệu **không** có thông tin dị ứng (quán chỉ lưu thành phần và nóng/đá). Mọi câu về dị ứng/sức khỏe được dạy để chuyển nhân viên.

## Kết quả

Chấm bằng `scripts/eval.py` (Ollama trên Kaggle, `temperature = 0`), cùng prompt với lúc chạy thật.
"Same reply" = câu khách nhận giống hệt câu dựng từ nhãn đúng — thước đo cuối cùng. Chi tiết: `notes/eval_report.md`.

**Tập test viết tay (107 câu):**

| Model | JSON hợp lệ | Đúng khuôn | Đúng action | Đúng mọi trường | Same reply | p50 / p95 |
|---|---|---|---|---|---|---|
| Model gốc (`format="json"`) | 100% | **0%** | 0% | 0% | 0% | 0,73 s / 1,15 s |
| **meow-intent** (`format="json"`, như app) | **100%** | **100%** | **99,1%** | **91,6%** | **92,5%** | 0,55 s / 0,68 s |

Model gốc luôn tự đặt khuôn JSON riêng nên app không dùng được. Kể cả khi gỡ khuôn hộ, nó chỉ đúng action 83,2%
và đúng mọi trường 46,7%. Ngưỡng kế hoạch (≥ 95% JSON hợp lệ, ≥ 90% đúng mọi trường) đều **đạt**.

**End-to-end qua API** (33 ca, model thật + menu + lịch sử): 0 lỗi nghiêm trọng, 33/33 đúng ý (`notes/e2e_results.json`).

**Độ trễ** (máy Windows → Cloudflare tunnel → Kaggle T4, 50 lượt): p50 0,62 s, p95 0,73 s, max 0,94 s.
Timeout phía backend 5 s; quá hạn → "trợ lý đang tạm nghỉ" + nút chat với nhân viên.
Thử tay trên app (Chrome, 09/12/2026): mỗi lượt 1,1–2,2 s tính cả Firestore.

## Giới hạn đã biết

- **Không tư vấn dị ứng/sức khỏe**: luôn chuyển nhân viên. Trên tập test vẫn có 1 câu không dấu lọt
  ("ba bau uong ca phe muoi co sao ko a" → trả danh sách thành phần thay vì chuyển nhân viên). Nếu train lại:
  thêm mẫu sức khỏe/dị ứng viết không dấu.
- **Caffeine (lỗi nhãn của bản này)**: dataset v1 gán "{món} có cafein không" là hỏi thành phần, nên model v1
  trả danh sách thành phần. Caffeine là một chất, menu không lưu. Dataset v2 (10/12/2026) đổi thành chuyển nhân viên;
  cần train lại. Chi tiết: `notes/dataset_review.md`.
- **Không xem/đặt đơn hàng, thanh toán, khuyến mãi**: chuyển nhân viên.
- **Câu ngoài phạm vi** (thời tiết, chuyện phiếm…): chuyển nhân viên, không trò chuyện tự do.
- **Nóng/đá viết dính vào tên món** ("cafe sữa đá", "bac xiu da"): hay chép "đá" vào tên món thay vì `temp = cold`.
  Backend vẫn tìm đúng món, chỉ mất nhãn nóng/đá.
- **Câu nối tiếp** đôi khi không giữ `size`/`temp` của lượt trước; "size to" bị hiểu thành M.
- Menu dùng lúc train là bản chụp 25 món. Món mới vẫn tra được (backend khớp tên theo dữ liệu Firestore lúc chạy),
  nhưng tên quá khác thường có thể bị chép sai.
- Phụ thuộc Kaggle: notebook phục vụ phải đang chạy (quota GPU ~30 giờ/tuần); URL và token đổi mỗi lần chạy.

## Không dùng cho

Tư vấn y tế/dinh dưỡng, xử lý đơn hàng hay tiền, trả lời thay nhân viên khi khách khiếu nại.
