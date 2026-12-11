# Đo tốc độ Qwen3-4B trên máy Windows (CPU)

- Model: `qwen3:4b-instruct-2507-q4_K_M` (Ollama 0.40.21)
- Máy: i5-13420H, 16 GB RAM, Intel UHD (không GPU rời)
- Ngày đo: 08/12/2026
- Điều kiện: chạy qua `ollama run --verbose --think=false` (temperature mặc định 0,7); app khác đang mở: Claude desktop

## Kết quả (lấy từ dòng `--verbose` của `ollama run`)

| Lượt | prompt eval count | prompt eval rate (tok/s) | eval count | eval rate (tok/s) | load duration | total duration |
|---|---|---|---|---|---|---|
| Cold (lần đầu) | 17 | 57.77 | 279 | 12.15 | 4.58s | 27.85s |
| Ngắn 1 | 16 (3 cached) | 50.40 | 475 | 11.47 | 0.003s | 41.69s |
| Ngắn 2 | bỏ qua (tốc độ sinh đã rõ) | | | | | |
| Ngắn 3 | bỏ qua | | | | | |
| Dài 1 (`long_1.txt`) | 462 (3 cached) | 62.69 | 36 | 9.09 | 0.006s | 11.33s |
| Dài 2 (`long_2.txt`) | 468 (207 cached) | 37.17 | 39 | 10.16 | 0.005s | 10.91s |
| Dài 3 (`long_3.txt`) | 454 (207 cached) | 37.45 | 23 | 10.28 | 0.006s | 8.88s |

## Tổng hợp

- Tốc độ đọc prompt: ~62,7 tok/s khi không có cache; có cache 207 token thì thời gian đọc vẫn ~7 s (6,6–7,3 s cho ~460 token) → **đọc prompt chiếm ~70% thời gian**
- Tốc độ sinh: ~10,2 tok/s với prompt dài (11,5–12 tok/s với prompt ngắn)
- Thời gian chờ ước tính cho Lần gọi A ≈ `prompt eval count / prompt eval rate + 30 / eval rate` = 460 / 62,7 + 30 / 10,2 ≈ **10,3 giây** (đo thật: 8,9–11,3 s)
  (30 ≈ số token của JSON đã bỏ trường `null`)
- Kết luận: với **prompt hiện tại (model gốc, system prompt dài, lịch sử đầy đủ câu trả lời)** → **> 8 giây**.
- Ước tính sau khi tối ưu (chưa đo): system prompt 1 câu (~30 token) + 6 cặp lịch sử rút gọn chỉ còn câu hỏi + tên món (~90 token) + câu hỏi (~20 token) ≈ 150 token → 150 / 62,7 + 30 / 10,2 ≈ **5,3 giây**.
- Quyết định: **giữ 6 cặp nhưng ở dạng rút gọn**; đo lại bằng model đã fine-tune ở bước 9 rồi mới chốt số cặp và timeout.

## Đo lại trên Kaggle GPU (08/12/2026) — runtime đã chốt

- Notebook `kaggle/serve_model_kaggle.ipynb`, Kaggle **GPU T4 x2** (Ollama dùng 1 T4, `ollama ps` = **100% GPU**, 3,2 GB VRAM), Ollama 0.40.21, cùng model.
- Đo từ máy Windows qua Cloudflare quick tunnel + proxy token bằng `scripts/kaggle_ping.py` (nay là `scripts/llm_ping.py`) (`temperature=0`, `num_predict=64`); **Tổng = thời gian thật máy chờ, gồm mạng**. Đi–về mạng (`/api/version`) ≈ 221 ms.
- Làm nóng lần đầu trong notebook (ô 4) mất **135 s** (chỉ một lần mỗi phiên; các lượt sau "Nạp" = 0).

| Lượt | Prompt tok | Đọc tok/s | Sinh tok | Sinh tok/s | Tổng (s) |
|---|---|---|---|---|---|
| Ngắn | 20 | 435 | 64 | 63,0 | 1,27 |
| Dài 1 | 461 | 2 009 | 30 | 68,5 | 0,92 |
| Dài 2 | 467 | 3 303 | 31 | 67,8 | 0,85 |
| Dài 3 | 453 | 3 746 | 23 | 68,5 | 0,71 |
| Dài 1 lần 2 (cache) | 461 | 32 832 | 30 | 68,7 | 0,71 |

- So với CPU: Lần gọi A dài **8,9–11,3 s → 0,7–0,9 s** (nhanh hơn ~12 lần); sinh 10 → 68 tok/s; đọc prompt 63 → 2 000–3 700 tok/s.
- Phần lớn thời gian còn lại là mạng + tunnel (~0,2–0,5 s) → không cần rút lịch sử xuống 3 cặp; vẫn giữ prompt ngắn và JSON bỏ `null` để ổn định.

## Ghi chú

- Model gốc không có ngữ cảnh: hỏi "Bac xiu co size gi?" thì hiểu "bạc xỉu" là trò cá cược (tài xỉu), trả lời 475 token lạc đề → minh chứng cho việc cần system prompt + fine-tune theo ngữ cảnh quán.

- Có xuất hiện `<think>` trong câu trả lời không: **không** (cả 3 lượt dài, với `--think=false`)
- JSON trả về của model gốc (chưa fine-tune, không ép schema, temperature mặc định 0,7):
  - `long_1` "vậy size nhỏ nhất bn tiền shop" → `{"action":"search_menu","query":"cà phê sữa đá","size":"S","field":"price"}` — **đúng** (hiểu được hỏi nối tiếp).
  - `long_2` "minh di ung sua thi uong bac xiu dc ko" → `{"action":"ask_clarify","query":"minh di ung sua...","field":"availability"}` — **sai**: hỏi dị ứng phải là `handoff`.
  - `long_3` "cái đó còn bán không" → `{"action":"availability","query":"cà phê sữa đá","size":"L"}` — **sai schema** (`availability` không phải `action` hợp lệ) và đoán món (lượt có món gần nhất là Trà đào sữa).
  - → 1/3 đúng: số liệu minh họa cho baseline trước fine-tune (đánh giá chính thức làm ở bước 8–9).

## Độ trễ Firestore từ máy Windows (09/12/2026) — phần lịch sử chat

Đo bằng `scripts/check_history.py` (uid test `zz-history-check`, tự dọn) trên `meowcoffee-cb07b` thật.

- Một lượt đi–về Firestore ≈ **0,28 s**, thỉnh thoảng vọt **~1 s** (đọc 1 doc: 1910 / 291 / 988 / 286 ms).
- Thiết kế đầu (đọc nối tiếp + transaction): `begin` ≈ 1,6–2,3 s, lưu ≈ 2,9–4,7 s → **~4–5 s mỗi câu chỉ riêng lịch sử** (gấp ~4 lần model trên Kaggle).
- Đã sửa: 3 lượt đọc chạy **song song**; lưu bằng **1 batch** có điều kiện `update_time` của hồ sơ chat (thay transaction 4 lượt đi–về).
  → **begin + lưu ≈ 1,6 s trung bình** (7 lượt). Ước tính 1 câu hỏi ≈ 1,6 s Firestore + ~1 s model ≈ **2,6 s**.
- Chi phí mỗi câu: ~8 lượt đọc (hồ sơ 1 + tìm request_id 1 + 6 cặp gần nhất) + 2 lượt ghi (cặp mới + chạm hồ sơ). 50k đọc/ngày ≈ 6 000 câu hỏi.
