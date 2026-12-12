# Đánh giá cách D (gọi công cụ): model gốc và `meow-tools` v1 — 12/12/2026

- Máy: i7-12700H, RTX 3050 (Ollama chia 34% CPU / 66% GPU), **Ollama 0.40.22** cho cả hai model, `temperature=0`.
- Model gốc: `qwen3:4b-instruct-2507-q4_K_M`. `meow-tools` v1: LoRA trên dataset v5 (2 epoch, 836 bước), GGUF q4_k_m.
- **Val**: 334 câu của `dataset/v5/val.jsonl` (254 câu chọn công cụ + 80 câu viết) — căn cứ duy nhất để sửa dataset.
- **Test khóa**: 120 câu viết tay của `dataset/test_tools.jsonl`, chạy qua API `/assistant/chat`.
- Đúng tham số chấm theo nghĩa ("30k" = "30 nghìn"). Số dưới đây là **chỉ model**, chưa có lưới an toàn bằng code.

| | Ngưỡng merge (test khóa) | Gốc, val | meow-tools, val | Gốc, test khóa | meow-tools, test khóa |
|---|---|---|---|---|---|
| Đúng công cụ | ≥ 95% | 65,4% | **96,5%** | 81,7% | **100%** |
| Đúng tham số | ≥ 90% | 40,9% | **84,6%** | 65,0% | **98,3%** |
| Lỗi nghiêm trọng | 0 | 13 | **1** | 5 | **0** |
| Câu model viết bị loại | ≤ 10% | 5,0% | 2,5% | 6,1% | 0% |
| p95 | ≤ 15 s | 2,96 s (lần gọi 1) | 2,55 s (lần gọi 1) | 3,56 s (cả lượt) | 3,27 s (cả lượt) |

Lần đo model gốc trước đó (Ollama 0.40.21): val 64,2% / 39,4% / 13 lỗi; test khóa 82,5% / 65,0% / 5 lỗi → đổi bản Ollama
gần như không ảnh hưởng.

Lỗi nghiêm trọng còn lại của `meow-tools` (val, v00246): "Qquan oi mon nao lanh manh nhat" → `goi_y` cacao nóng,
đáng lẽ chuyển nhân viên.

## Thêm lưới an toàn bằng code (`app/safety.py`)

Câu nhắc dị ứng / caffeine / thai kỳ / bệnh / sức khỏe được chuyển nhân viên **trước khi gọi model**. Chấm lại `meow-tools` v1
cùng ngày, tách hai cột (lưới bị tắt khi đo "chỉ model"):

| | Val, chỉ model | Val, model + lưới | Test khóa, chỉ model | Test khóa, model + lưới |
|---|---|---|---|---|
| Đúng công cụ | 96,1% | 96,5% | 100% | 100% |
| Đúng tham số | 84,3% | 84,6% | 98,3% | 98,3% |
| Lỗi nghiêm trọng | 1 | **0** | 0 | 0 |
| Câu lưới xử lý | – | 23/254 | – | 8/120 |
| Chặn nhầm | – | 0 | – | 0 |

- Lưới bắt 220/220 câu loại này trên train và 23/23 trên val, 0 câu bình thường bị chặn. Danh sách từ được chỉnh khi nhìn
  train nên chưa chứng minh được với câu lạ; chờ câu của người dùng thật.
- "Chỉ model" trên val lệch lần đo trước đúng một câu (v00201 "combo sáng chia mấy sz"): cùng model, `temperature=0`, nhưng
  kết quả của Ollama không lặp lại tuyệt đối → chênh 1 câu (0,4 điểm) không có ý nghĩa.

## Thời gian trả lời đo lại lúc máy rảnh

Bộ test khóa, cả lượt, không chương trình nào khác chạy nặng, model chia 34% CPU / 66% GPU (26/37 lớp trên GPU) như mọi lần đo trước:

| | Lần 1 | Lần 2 |
|---|---|---|
| p50 | 1,68 s | 1,62 s |
| **p95** | **3,48 s** | **3,26 s** |

Hai lần này vẫn 100% đúng công cụ, 98,3% đúng tham số, 0 lỗi nghiêm trọng. Lần chấm có lưới an toàn ra p95 4,08 s vì lúc đó máy
đang build app, không dùng số này. Trên app thật có thêm thời gian mạng, Firestore và đăng nhập: phần lớn lượt có gọi model mất
3–6,5 s (xem `app_test_meow-tools-v1.md`).

## Đọc điểm test khóa một cách thận trọng

1. Số mẫu train được chia theo điểm yếu của model gốc **đo trên chính bộ test khóa** → điểm test có thể lạc quan.
2. Câu test giống câu train hơn câu val (so chữ, đã bỏ dấu và dấu câu): **28% câu test (34/120) giống một câu train từ
   0,8 trở lên; val chỉ 9% (24/254)**. So theo cả hai chiều rồi lấy mức cao hơn thì là 29% và 11%.
3. Thay tên món / giá bằng ký hiệu và bỏ từ đệm thì **30/120 câu test (25%) trùng khuôn với một câu train**; val 5/254 (2%).
   Bỏ 30 câu đó, 90 câu test còn lại vẫn đạt 100% công cụ, 97,8% tham số → trùng khuôn không giải thích hết khoảng cách
   test – val; val còn nhiều lỗi gõ và cách nói lạ hơn.

Khi báo cáo: luôn ghi điểm val bên cạnh điểm test khóa.

## Nhóm yếu của `meow-tools` trên val

| Nhóm | Đúng tham số | Lỗi thường gặp |
|---|---|---|
| goi_y_noi_tiep | 68,0% | "sang hơn" bị bịa mức giá; "giá mềm hơn" hiểu thành đắt hơn |
| tra_mon_noi_tiep | 73,3% | "số 2?" chọn sai món hoặc thêm điều kiện thừa |
| tra_mon_2 | 75,0% | hai món nối bằng "cùng" bị gộp thành một tên |
| goi_y | 84,4% | "món nóng lớn hơn X" tự thêm size L |

Ngoài ra: 2 câu "oi bức quá uống gì" bị gợi ý món nóng.

## File kết quả

- `eval_val_v5_meow-tools-v1_local_i7-12700H-rtx3050.json`, `eval_tools_meow-tools-v1_local_i7-12700H-rtx3050.json`
- `eval_{val_v5,tools}_qwen3-4b-instruct-2507-q4_K_M_ollama-0.40.22_local_i7-12700H-rtx3050.json` (model gốc chấm lại)
- `eval_{val_v5,tools}_meow-tools-v1_guard_local_i7-12700H-rtx3050.json` (có cột `with_guard`)
- `tools_try_meow-tools-v1_local_i7-12700H-rtx3050.json` (22 câu thử qua API)
- `eval_tools_meow-tools-v1_may-ranh-{1,2}_local_i7-12700H-rtx3050.json` (đo lại p95 lúc máy rảnh)
- `app_test_meow-tools-v1.md` (thử trên app thật, từng lượt, kèm ảnh)
