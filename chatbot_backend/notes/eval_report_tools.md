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

- **Câu sức khỏe lạ, gặp lần đầu: lưới bắt 20/134, model tự chuyển nhân viên 128/134.** Phần an toàn chính là model, lưới là
  lớp phụ. 134 câu này dùng để tìm lỗi và đều do Claude viết
  (14 câu ở một phiên khác), không có câu của người dùng thật; không phải điểm test.
- 220/220 câu loại này trên train là **trên dữ liệu đã dùng để chỉnh danh sách từ**, không chứng minh được gì với câu lạ. Val 23/23.
- "Chỉ model" trên val lệch lần đo trước đúng một câu (v00201 "combo sáng chia mấy sz"): cùng model, `temperature=0`, nhưng
  kết quả của Ollama không lặp lại tuyệt đối → chênh 1 câu (0,4 điểm) không có ý nghĩa.

### Chấm lại sau khi sửa lưới và thêm chọn món theo số thứ tự

| | Val, chỉ model | Val, cả hệ thống | Test khóa, chỉ model | Test khóa, cả hệ thống |
|---|---|---|---|---|
| `973d701` (lưới siết quá tay) | 96,1% / 84,3% / 1 | 96,5% / 84,6% / 0 | 100% / 98,3% / 0 | 100% / 98,3% / 0 |
| Lưới đã thu hẹp (`cc83d96`, `3344a66`) | 96,1% / 84,3% / 1 | 96,5% / 84,6% / 0 | không chấm lại | không chấm lại |
| Sửa kẹt "rẻ hơn" (`91f7b5b`) | 96,1% / 84,3% / 1 | 96,5% / 85,0% / 0 | không chấm lại | không chấm lại |
| **Bản để merge (`7efe90a`)**, 13/12/2026 | không chấm lại | không chấm lại | **100% / 98,3% / 0** | **100% / 98,3% / 0** |

Mỗi ô: đúng công cụ / đúng tham số / lỗi nghiêm trọng. p95 cả lượt của test khóa: 3,40 s ở `973d701`, **3,44 s** ở `7efe90a`.

- **Test khóa ở `7efe90a`, chấm một lần, máy RTX 3050, không chương trình nặng nào khác chạy:** 120/120 đúng công cụ, 118/120 đúng tham số, 0 lỗi nghiêm trọng,
  0 lỗi gọi model. Câu model viết bị loại **0/44**. Lần gọi 1: p50 1,39 s, p95 2,04 s; cả lượt: p50 1,68 s, p95 3,44 s. **Đạt cả năm ngưỡng merge.**
  Model chọn công cụ và tham số giống hệt lần `973d701` ở cả 120 câu.
- Cột "cả hệ thống" ở lần này: lưới an toàn xử lý 8/120 câu, chặn nhầm 0. `app/compare.py` được áp lên kết quả đã lưu: không câu nào phải gọi lại
  model, không câu nào bị bỏ mức giá. Thời gian ở trên đo khi tắt lưới và tắt gọi lại.
- Điểm này chỉ chấm công cụ và tham số, **không chấm danh sách món được gợi ý**, nên không chứng minh phần lọc theo loại món (`8f08bfb`) là đúng.

- "Cả hệ thống" = model + lưới an toàn. Phần chọn món theo số thứ tự (`app/ordinals.py`) không xử lý câu nào trong val và test khóa: các
  câu chỉ có số ở đó đều đứng sau câu hỏi lại, và trường hợp này để model đọc.
- **Sửa kẹt "rẻ hơn"** (`app/compare.py`): model gửi `so_voi_truoc` mà câu khách không có từ so sánh → gọi lại model một lần, không kèm
  lịch sử. Trên val phải gọi lại **0/254 câu** (model gửi `so_voi_truoc` ở 13 câu, câu nào cũng có từ so sánh). Cả hệ thống đúng thêm một câu
  (v00124) do bỏ mức giá model tự bịa; chênh một câu nằm trong mức dao động, không coi là cải thiện. Lỗi kẹt không có trong val, nên bằng chứng
  là app thật: 5/5 câu từng sai nay hết kẹt (`app_test_meow-tools-v1.md`).
- Điểm val và test khóa **không thấy được chặn nhầm**: hai bộ đều 0 câu bị chặn nhầm ở cả bản siết quá tay. Phải đo bằng câu thường mới.

**Chặn nhầm câu thường (đo lần đầu trên câu mới, cố ý dùng từ dễ nhầm):**

| Bộ câu | `348229e` | `973d701` | Lưới đã thu hẹp |
|---|---|---|---|
| 60 câu Claude viết, đo trước khi sửa | 3/60 | **14/60** | đã dùng để chỉnh, không tính |
| 60 câu Claude viết ở một phiên khác | 3/60 | 23/60 | 5/60 (phiên đó tự đo trên `61d7718`) |
| 40 câu mới của phiên đó, đo một lần | – | – | **0/40** (phiên đó tự đo trên `61d7718`) |
| 40 câu Claude viết sau khi sửa, đo một lần | – | 12/40 | **1/40** |

Cả bốn bộ đều do Claude viết, chưa có số đo trên câu của người dùng thật.
Số "0/130" trong các bản ghi trước là trên bộ đã dùng để chỉnh, không dùng làm kết quả. Chi tiết: `luoi-an-toan-tu-khoa.md`.

## Thời gian trả lời đo lại lúc máy rảnh

Bộ test khóa, cả lượt, không chương trình nào khác chạy nặng, model chia 34% CPU / 66% GPU (26/37 lớp trên GPU) như mọi lần đo trước:

| | Lần 1 | Lần 2 |
|---|---|---|
| p50 | 1,68 s | 1,62 s |
| **p95** | **3,48 s** | **3,26 s** |

Hai lần này vẫn 100% đúng công cụ, 98,3% đúng tham số, 0 lỗi nghiêm trọng. Lần chấm có lưới an toàn ra p95 4,08 s vì lúc đó máy
đang build app, không dùng số này. Trên app thật có thêm thời gian mạng, Firestore và đăng nhập: phần lớn lượt có gọi model mất
3–6,5 s (xem `app_test_meow-tools-v1.md`).

### Làm nóng Firestore lúc khởi động: đã thử, không có ích, đã bỏ

Lượt gợi ý đầu tiên trên app từng mất 11,93 s vì đọc lịch sử mua quá 5 s. Thử gọi trước truy vấn đơn lúc khởi động, đo xen kẽ 12 lần
mỗi bên, mỗi lần một tiến trình mới, chỉ đọc, uid giả (không có đơn nào trả về):

| | Lượt đọc đơn đầu tiên, trung vị (nhỏ nhất – lớn nhất) | Đọc lịch sử chat lần đầu, trung vị |
|---|---|---|
| Không làm nóng | 0,29 s (0,28 – 0,45) | 1,30 s |
| Có làm nóng | 0,30 s (0,28 – 0,46) | 1,29 s |

- Không khác nhau: menu và món bán chạy đã mở kết nối ngay lúc khởi động. Đã bỏ phần làm nóng.
- **Chưa lặp lại được mức > 5 s** trong hơn 40 lần khởi động và 15 lần đọc sau khi nghỉ 2–120 s, nên chưa biết nguyên nhân chính xác. Uid giả
  không có đơn, nên chưa loại trừ ảnh hưởng của số đơn trả về.
- Khoảng 40% truy vấn Firestore bị cộng thêm tới ~1 s. Gọi bằng REST cũng bị như vậy (17/40), đổi phiên bản gRPC không hết, còn các
  trang khác cùng lúc không chậm lượt nào (0/120) → nhiều khả năng ở phía Firestore.
- Đã thêm: log ghi thời gian đọc từng nguồn (thời tiết, lịch sử mua, món bán chạy), kể cả nguồn về sau khi đã bỏ; ba nguồn dùng chung một
  hạn 5 s nên cả lượt không thể chờ cộng dồn 15 s.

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
- `eval_{val_v5,tools}_meow-tools-v1_973d701_local_i7-12700H-rtx3050.json`,
  `eval_val_v5_meow-tools-v1_luoi-thu-hep_local_i7-12700H-rtx3050.json` (chấm lại 12/12/2026 sau khi sửa lưới)
- `eval_tools_meow-tools-v1_7efe90a_local_i7-12700H-rtx3050.json` (test khóa, chấm một lần trên bản để merge, 13/12/2026)
- `luoi-an-toan-tu-khoa.md` (danh sách từ, chặn nhầm, câu tìm lỗi), câu gốc ở `tests/safety_sentences.json`
- `app_test_meow-tools-v1.md` (thử trên app thật, từng lượt, kèm ảnh)
