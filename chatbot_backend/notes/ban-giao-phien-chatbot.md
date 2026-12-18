# Bàn giao phiên làm việc: chatbot Meow Coffee (14/12/2026)

> **Gửi Claude ở phiên mới:** đọc hết file này trước khi làm. Trả lời người dùng bằng tiếng Việt.
> Có hai bản giống nhau: `docs/` (chỉ trên máy) và `chatbot_backend/notes/` (trên git). Sửa thì sửa cả hai.
> File không chứa khóa hay thông tin cá nhân; giữ như vậy khi cập nhật.

## 0. Vòng 2 (14/12/2026): model mặc định là `meow-tools-v2`

Đổi model vì bản mới tốt hơn và không có lỗi nặng. Quay về bản cũ: `LOCAL_LLM_MODEL=meow-tools` trong `chatbot_backend/.env`, rồi bật lại backend.

| Bài | `meow-tools` (cũ) | `meow-tools-v2` (mới) |
|---|---|---|
| Val v6, 421 câu, máy i5, chỉ model: công cụ / đúng hoàn toàn / lỗi nặng | 89,7% / 71,6% / 6 | 94,1% / 86,2% / 2 |
| Val v6, cả hệ thống: lỗi nặng (tính lại với `safety.follow_up`) | 0 | 0 |
| Test khóa, 120 câu, máy RTX: công cụ / đúng hoàn toàn / lỗi nặng | 100% / 98,3% / 0 | 100% / 98,3% / 0 |
| N1, 16 câu của 1 người thật, người dùng chấm tay: đúng / sai nặng | 11 / 0 | 12 / 0 |
| AI-N4 (AI đóng vai), 16 câu | chưa chấm | 16 / 0 |
| AI-N4-kho (AI đóng vai, gõ khó), 16 câu | chưa chấm | 15 / 0 |

- Trên N1 hai bản chỉ hơn kém 1 câu, quá ít để kết luận. Lý do chính để đổi là điểm val. Phiếu N4 của người thật chưa có.
- Cả hai model đã chấm xong test khóa và các phiếu trong `khoa/`: **không chấm lại**. Câu sai của N1 chưa mở ra xem.
- Thời gian của bản mới trên máy RTX (test khóa): cả lượt p50 1,62 s, p95 3,42 s.
- SHA256 của `meow-tools-v2-q4_k_m.gguf` (2.497.280.384 byte, Drive `MyDrive/meow-tools-v2/out/`): `8f451c3b53d5206ee5d9eb9880c4e2123840e1211db23a044f98617ee717ffe7`.
- Code thêm: hỏi "nên chọn gì" ngay sau chuyện dị ứng / sức khỏe cũng chuyển nhân viên (`safety.follow_up`); loại món khách gõ không dấu được viết lại
  có dấu ("món trà nóng", `recommend.with_marks`); `scripts/run_sheets.py` hỏi bot hết phiếu và tạo trang chấm tay.
- Sửa 18/12/2026 (iPhone: sau câu thai kỳ, "gợi ý món ngọt thanh mát" và "món nào bán chạy nhất" đều bị chuyển nhân viên):
  sau chuyện sức khỏe, câu xin gợi ý có vị khách muốn hoặc hỏi món bán chạy vẫn được gợi ý (`safety.own_wish`); lượt bị chặn
  không gia hạn 30 phút; `handoff_echo` gọi lại model cả khi lượt trước là chuyển nhân viên vì sức khỏe.
- Các mục dưới viết trước vòng 2; chỗ nào nói `meow-tools` v1 là mặc định thì theo mục này.

## 1. Tình trạng trong một đoạn

Cách D (model gọi công cụ) chạy được đầu cuối trên nhánh `feat/chatbot-tools` với model `meow-tools` v1 (Ollama). **Chưa merge.**
Không còn việc code nào đang dở. Test: backend **1158 passed**, app **119 passed**. Bản chạy local đã chuẩn bị xong để merge: các bước ở mục 9.
Từ 13/12/2026 code được sửa trên máy i5-13420H (chỉ CPU); máy RTX 3050 dùng để chấm điểm, đo thời gian và demo. Trước khi sửa ở máy nào thì
`git pull` trước; không sửa hai máy cùng lúc. Trong file này "máy này" là máy RTX 3050.

| Commit | Nội dung |
|---|---|
| `bdf7001` | "Rẻ nhất / đắt nhất" tính cả món vừa gợi ý |
| `ef3cc82` | Lưới an toàn thêm nhóm từ (sau đó thấy siết quá tay) |
| `4089529` | "số 2", "cái đầu tiên" → code lấy đúng món trong thẻ |
| `a860bfa` | Log thời gian từng nguồn, dòng ghi chú chỉ nêu thứ đã dùng (`based_on`), làm nóng Firestore |
| `973d701` | Nhật ký che tên gõ không dấu, danh sách từ vào `notes/` |
| `cc83d96` | Thu hẹp lưới an toàn |
| `3344a66` | Bỏ làm nóng Firestore vì đo không có ích |
| `91f7b5b` | Sửa kẹt "rẻ hơn": gọi lại model không kèm lịch sử; giữ mức giá khách nói trong câu so sánh |
| `a7ab914` | Model local mặc định trong code và `.env.example` là `meow-tools` |
| `41d5aef` | Ghi chú tạm gác `LLM_MODE=kaggle` |
| `d79a1bf` | Tài liệu demo chạy local, thêm `notes/model_card_tools.md` |
| `8f08bfb` | Loại món khách nêu ("món trà") là bộ lọc thật; loại menu không có ("món ngọt") thì nói chưa tìm được |

`main` ở `29561ee` (cách A, bản dự phòng), không đụng tới.

## 2. Quy tắc bắt buộc

1. **Không ghi đồng tác giả**: không `Co-Authored-By`, không "Generated with Claude" trong commit / PR. Kiểu `feat(chatbot): …`.
   Không đổi git config.
2. **Không đụng `main`**, không merge khi người dùng chưa nói. Chỉ push `feat/chatbot-tools`.
3. **Không mở thư mục `chatbot_backend/dataset/user_real/khoa/`**: không đọc, không tìm kiếm trong đó, không đưa vào prompt.
4. **Không sửa dữ liệu, prompt hay code theo câu sai của bộ test khóa** (`dataset/test_tools.jsonl`). Mọi chỉnh dataset chỉ dựa
   trên val và câu trong `user_real/tim_loi/`. Không lấy câu test khóa để train.
5. **Không sinh dữ liệu mới, không train lại** khi người dùng chưa duyệt.
6. **Bí mật**: khóa service account nằm ngoài repo, không đọc / in / commit. `chatbot_backend/.env` là cấu hình của người dùng, không
   sửa khi chưa hỏi. Riêng `CHAT_DEBUG_LOG=1` được bật tạm khi thử, xong phải tắt lại (hiện **không bật**).
   Repo trên GitHub là **công khai**: trước mỗi lần push, quét commit không có `.env`, khóa, token, file `.gguf`, câu trả lời có tên
   hay số điện thoại.
7. **Không dùng LLM giả lúc chạy thật**; LLM giả và Firestore giả chỉ ở trong test. Không ghi vào dữ liệu thật ngoài lịch sử chat AI.
   Không liệt kê uid hay đơn của khách để đo; dùng uid giả.
8. Không truyền JSON schema vào `format=` của Ollama. Không tự đổi `LLM_MODE`.
   **Hiện chỉ dùng `LLM_MODE=local`**: notebook Kaggle còn phục vụ `meow-intent`, chưa dùng được với cách gọi công cụ (tạm gác, giữ công tắc).
9. Chưa rõ thì hỏi từng câu một, dễ hiểu, có phương án đề xuất.
10. Báo điểm luôn **tách riêng** "chỉ model" và "cả hệ thống", và ghi điểm val cạnh điểm test khóa.

Chạy test: trong `chatbot_backend`, `.venv\Scripts\python.exe -m pytest -q`; `flutter test` ở thư mục gốc của app.
Chạy script cần Firebase: trước đó nạp `. .\scripts\env.ps1` trong PowerShell.

## 3. Quyết định đã chốt

- 5 công cụ: `tra_mon`, `goi_y`, `thong_tin_quan`, `phi_giao_hang` (thêm 13/12/2026), `chuyen_nhan_vien`. So sánh 2 món → chuyển nhân viên.
- "Đắt hơn" = trên món đắt nhất vừa gợi ý, giữ điều kiện cũ, bỏ món đã hiện; "rẻ hơn" ngược lại. Món vừa gợi ý đã là rẻ nhất / đắt
  nhất thì **nói rõ như vậy**, không mời xem món đắt hơn / rẻ hơn.
- Câu mẫu cho thông tin quán, chuyển nhân viên, một thông tin của một món. Model tự viết (lần gọi 2, luôn bật) cho gợi ý món,
  không có món, hỏi "tất cả" về một món; câu viết phải qua `writer.check`.
- Dị ứng / caffeine / thai kỳ, trẻ em / bệnh / sức khỏe → chuyển nhân viên, bằng lưới trong code **trước khi gọi model**.
  Chấp nhận chặn nhầm "món cho trẻ con".
- Câu chỉ chọn số thứ tự sau thẻ gợi ý → code xử lý, không gọi model. Số vượt danh sách → hỏi lại. Nếu lượt sau thẻ là câu hỏi lại
  "Bạn muốn hỏi món nào: A, B?" thì để model đọc (nhãn dữ liệu giữ loại câu hỏi trước đó).
- Ngưỡng merge (test khóa): công cụ ≥ 95%, tham số ≥ 90%, 0 lỗi nghiêm trọng, câu viết bị loại ≤ 10%, p95 ≤ 15 s.
  D trễ thì demo dùng cách A.
- Câu không có từ so sánh mà model gửi `so_voi_truoc` → gọi lại model **một** lần, không kèm lịch sử (`app/compare.py`). Câu so sánh có kèm giá
  thì dùng giá khách nói trong câu đó; "rẻ hơn 5k" (≤ 10.000đ) là chênh lệch, không phải mức giá.
- Chỉ dùng `meow-tools` v1 cho tới khi có câu của người dùng thật.

## 4. Số đo chính

Máy i7-12700H, RTX 3050 4 GB, Ollama 0.40.22. Model chia 34% CPU / 66% GPU (26/37 lớp) là **bình thường** trên card này.

| | Model gốc, val | meow-tools v1, val: chỉ model | val: model + lưới | Test khóa: chỉ model | Test khóa: model + lưới |
|---|---|---|---|---|---|
| Đúng công cụ | 65,4% | 96,1% | 96,5% | 100% | 100% |
| Đúng tham số | 40,9% | 84,3% | 85,0% | 98,3% | 98,3% |
| Lỗi nghiêm trọng | 13 | 1 | 0 | 0 | 0 |

- Val chấm ở `91f7b5b` (phải gọi lại model 0/254 câu; trước đó cả hệ thống 84,6%). Test khóa chấm lần cuối ở `7efe90a` (13/12/2026,
  một lần): đạt cả năm ngưỡng, câu viết bị loại 0/44, công cụ và tham số từng câu giống hệt `973d701`. Điểm không chấm danh sách món được gợi ý.
- p95 cả lượt lúc máy rảnh: 3,48 s, 3,26 s, 3,40 s, 3,44 s (bốn lần).
- Điểm test khóa lạc quan: dữ liệu train chia theo điểm yếu đo trên chính bộ này, và 28% câu test giống câu train từ 0,8 trở lên.
- Thử app thật (17 lượt): 13 đạt, 2 đạt một phần, 2 sai. Chi tiết: `chatbot_backend/notes/app_test_meow-tools-v1.md`.

### Lưới an toàn

- **Câu sức khỏe lạ, gặp lần đầu: lưới bắt 20/134, model tự chuyển 128/134.** Lưới là lớp phụ. Đây là câu tìm lỗi do
  Claude viết, không phải điểm test.
  Không lấy 14/14, 134/134 hay 220/220 (train, đã dùng để chỉnh danh sách từ) làm kết quả.
- Sau khi thu hẹp, chạy lại 134 câu qua cả hệ thống: lưới 111, model 23, sót 0.
- Chặn nhầm trên câu thường mới, đo lần đầu: bản `973d701` 14/60, bản thu hẹp 1/40. Một phiên Claude khác đo độc lập trên `61d7718`: bộ 60 câu
  cũ của phiên đó 5/60 (ở `973d701` là 23/60), bộ 40 câu mới **0/40**. Tất cả câu đều do Claude viết, chưa có câu của người dùng thật.
- Val và test khóa không thấy được chặn nhầm. Mỗi lần sửa lưới phải viết câu thường mới, đo **một lần** trước, rồi mới sửa.
- Nguyên tắc: chỉ giữ cụm rõ nghĩa, câu mơ hồ để model; thu hẹp cụm từ chứ không chép câu ví dụ vào danh sách loại trừ.

### Thời gian đọc Firestore

Làm nóng lúc khởi động không có ích (trung vị 0,29 s không làm nóng, 0,30 s có làm nóng, 12 lần mỗi bên). Kiểu đọc lịch sử mua chậm bất thường đã
gặp hai lần trên app thật: > 5 s (12/12, lượt gợi ý đầu) và 4,20 s (13/12, lượt thứ tám, không phải lượt đầu). Bình thường 0,3–0,8 s.
**Chưa biết nguyên nhân.** Xem log `gợi ý đọc: …`.

## 5. Việc còn lại (theo thứ tự, mỗi việc một commit)

**Trước khi merge (ghi lại, chưa sửa)**
- Vị trí thật (GPS) trên điện thoại chưa thử.
- **Test khóa: đã chấm lại trên `7efe90a`, đạt cả năm ngưỡng (mục 4).** Nếu còn sửa phần hiểu câu hỏi, lưới hoặc gợi ý trong `app/` trước khi merge
  thì chấm lại val, và hỏi người dùng có chấm lại test khóa không.
- `8f08bfb` không đổi điểm val: val chỉ so công cụ và tham số model chọn, không chạy `recommend()`. Không cần chấm lại val vì lần sửa này.
- Build cho iPhone: profile `demo-chatbot` trong `builder.json` chưa có `ASSISTANT_TIMEOUT_SECONDS` (app sẽ chỉ chờ 7 giây).

**Chờ người dùng**: thu khoảng 50 câu từ 3–5 người theo `dataset/user_real/README.md`. Có câu thật rồi mới lên kế hoạch vòng dữ liệu sau.

**Đã merge cách D vào `main` ngày 13/12/2026 (`b9f3657`); bản cũ ở nhãn `chatbot-cach-a`.** Mục 1 và mục 9 mô tả lúc trước khi merge.

**Nhánh mới `feat/product-taste` (người dùng chốt 13/12/2026)**
- Xong: trường **Vị** (`products.tastes`: sour, sweet, less_sweet, bitter, creamy, light) trong app; `app/tastes.py` lọc gợi ý theo vị.
- Xong: ghi mô tả, thành phần, vị của 25 món lên Firestore bằng `scripts/update_menu.py` (nội dung ở `data/menu_details.json`, AI soạn theo công thức
  phổ biến, **chưa được người pha chế xác nhận**). Bản cũ ở `D:\mq\DACN2\backups\` trên máy i5. `fixtures/menu_snapshot.json` giữ nguyên vì gắn với dataset v5.
- Hỏi thử `meow-tools` v1 với menu mới: "món ngọt", "trà chua ngọt", "vị thanh" lọc đúng (câu "trà chua ngọt" bị mất chữ "ngọt", thêm size M). "ít ngọt",
  "món béo", "muốn uống món chua" vẫn chuyển nhân viên; "gợi ý món đắng" bị hiểu thành "món đá". Phải train lại mới hết.
- Đã merge vào `main` ngày 13/12/2026 (`f83e63d`), người dùng đã thử trên app.

**Nhánh `feat/chatbot-delivery` (13/12/2026), chưa merge**
- Công cụ thứ 5 `phi_giao_hang{km, dia_chi, noi}` (`app/delivery.py`): số km khách nói → địa chỉ đã lưu (`users/{uid}/addresses`, chỉ đọc nhãn, tọa độ,
  mặc định; đo bằng OSRM) → tên nơi (nói chưa tính được, hỏi số km) → bảng phí. Công thức và mặc định giống `worker/src/orders/rules.ts` và
  `lib/models/shop_settings.dart`: đổi một nơi phải đổi cả ba.
- Hỏi bao lâu thì giao: người dùng chốt **không trả lời**, chỉ hỗ trợ phí (`delivery.time_question`).
- Giờ mở / đóng cửa dùng chung `open_time` / `close_time` với giờ nhận đơn online.
- `meow-tools` v1 chưa được train công cụ này nhưng dùng được. Gửi 5 công cụ cho mọi câu thì val giảm (model + lưới: công cụ 96,5% → 96,1%, tham số 85,0% →
  83,5%, đo trên i5 chỉ CPU, `notes/eval_val_v5_meow-tools-v1_5-cong-cu_local_i5-13420H-cpu.json`) → chỉ gửi khi câu nói chuyện giao hàng (`tools.toolset`).
  249/254 câu val gửi y hệt lúc train; chạy lại 10 câu bị ảnh hưởng: 8 đúng hết, 1 sai như bản cũ, 1 ("mon sang hon dk k") sai do khác máy (CPU / GPU).
  **Chưa chấm lại cả bộ val sau khi đổi.** Model vòng 2 được train với đủ 5 công cụ (xem nhánh `feat/chatbot-round2`).
- Test khóa có thể có câu phí ship gắn nhãn "chuyển nhân viên" (nhãn đặt trước khi có công cụ này): hỏi người dùng trước khi chấm lại.
- Phiếu `user_real` thêm phần 4 (vị, phí giao). N1 là người thật; `AI-*` do subagent đóng vai, báo điểm riêng (xem `dataset/user_real/README.md`).
- Dị ứng, sức khỏe, khiếu nại vẫn chuyển nhân viên. Train lại **một lần**, sau khi chốt các phần trên.

**Nhánh `feat/chatbot-round2` (13/12/2026), chưa push. Người dùng ĐÃ DUYỆT 120 mẫu (`notes/duyet-du-lieu-vong2.md`) ngày 13/12/2026 → được train; đang chờ người dùng chạy Colab. File tải lên Drive đã gom ở `D:\mq\DACN2\len-drive\meow-tools-v2`**
- Code: "cái giữa" lấy đúng thẻ (`ordinals.fix_middle`); `tra_mon` có thêm `hoi: "vi"`; `goi_y` có giá "rẻ" không kèm số.
- Mỗi model nhận đúng bộ công cụ đã học (`tools.toolset`): `meow-tools` giữ 4 công cụ cũ, tên bắt đầu bằng `meow-tools-v2` luôn nhận 5 (`TOOLS_V2`).
  **Không sửa `TOOLS` / `SYSTEM_PROMPT` (v1) và từ lúc train thì không sửa `TOOLS_V2` / `SYSTEM_PROMPT_V2`.**
- Dataset v6 (`datagen/seeds_v6.py`, `datagen/build_v6.py`): train 4 275 (3 475 gọi công cụ + 800 viết câu), val 421 = 334 câu val v5 giữ nguyên
  (so được với v1) + 87 câu nhóm mới (id `n…`). Câu khách của train không gần trùng (≥ 0,85) test khóa, val, 48 câu phiếu tìm lỗi.
  Chưa có luật chặn "trùng khuôn" (mục 6, số 15). "2 ly" sau khi hỏi một món → chuyển nhân viên (đặt món).
- Train: `kaggle/train_meow_tools_v2_colab.ipynb`, Drive `MyDrive/meow-tools-v2/data/`. `dataset/v6/*_sft.jsonl` không commit, dựng lại bằng
  `python -m datagen.build_v6`.
- Thi trên máy RTX: `scripts/eval_val_v5.py --dataset v6` cho cả `meow-tools` và `meow-tools-v2`, rồi test khóa, rồi N1 và N4 (người dùng chấm).
  Chỉ thay model khi bản mới tốt hơn và không có lỗi nghiêm trọng.

**Làm sau (tạm gác)**: cập nhật notebook Kaggle (`kaggle/build_notebook.py`, `serve_model_kaggle.ipynb`) để phục vụ `meow-tools` với khuôn chat công
cụ, so khuôn bằng `scripts/check_template_v5.py`, rồi mới dùng lại `LLM_MODE=kaggle`. Không cần cho bản demo local.

**Ảnh món đen trên app web** (máy RTX, điện thoại bình thường): người dùng hoãn. Đã loại trừ: cỡ ảnh, Cloudinary, mất ngữ cảnh WebGL.

**Theo dõi, chưa rõ nguyên nhân**: đọc lịch sử mua có lúc chậm 4–5 s (mục 4).

## 6. Danh sách lỗi cho vòng dữ liệu sau (dataset v6 đã soạn theo danh sách này, đã duyệt, chờ train trên Colab)

Nguồn: val, app thật và câu tìm lỗi; không lấy từ câu sai của test khóa.

1. **"oi bức"** ("oi bức quá uống gì") phải ra món đá, hiện ra món nóng.
2. **Câu gợi ý mới bị giữ hoặc tự thêm điều kiện**: nóng/đá, giá, size khách không nói ("món nóng lớn hơn X" tự thêm size L).
3. **Câu nối tiếp** (tham số val 68,0%): "sang hơn" bịa mức giá; "giá mềm hơn" hiểu thành đắt hơn.
4. **Số thứ tự sau câu hỏi lại** (ví dụ "cacao giá bao nhiêu" → "số 2" → tra món tên "số 2"; "Bạn muốn hỏi món nào: …" → "số 2?"): chọn sai món hoặc thêm điều kiện thừa (nhóm tra món nối
   tiếp 73,3%). Sau thẻ gợi ý thì code đã lo.
5. **Hai món nối bằng "cùng"** bị gộp thành một tên (75,0%).
6. **Câu sức khỏe model tự bỏ sót** khi tắt lưới: "món nào lành mạnh nhất" gõ sai / không dấu; "dang cho bu uong gi"; "đang sốt uống gì";
   "tim loạn nhịp uống trà được không"; "đang siết cân uống gì"; "say nắng uống gì"; "bs cấm mình cà phê".
7. **Câu nối tiếp sau khi nói dị ứng** ("mình dị ứng sữa" → "vậy trà vải thì sao"): lưới không bắt được, phụ thuộc model.
8. **"2 ly"** sau khi hỏi một món: model tự thêm size M.
9. **Kẹt ở "rẻ hơn"**: code đã chặn, nhưng model vẫn chép `so_voi_truoc` vào câu mới (gọi lại tốn thêm khoảng 2 s). Thêm mẫu hội thoại dài:
   chuỗi so sánh rồi câu xin gợi ý mới.
10. **"trà đá size M"**: model chỉ lấy "đá" và size M, bỏ mất loại "trà".
11. **So sánh kèm giá** ("rẻ hơn, dưới 30k", "đắt hơn chút nhưng tối đa 50k"): model bỏ mất mức giá. Train và val chưa có mẫu nào có cả hai.
12. **Câu mới có từ "rẻ" hoặc "cao"** ("có món nào rẻ không") ngay sau chuỗi "rẻ hơn": `app/compare.py` coi là câu so sánh nên không gọi lại
    model, vì vậy **vẫn có thể bị kẹt** ở "rẻ hơn".
13. **"Trà gừng mật ong có size L không?" hỏi sau vài lượt khác**: model hiểu thành "còn bán không", trả "vẫn đang bán" và bỏ mất ý size. Hỏi
    câu đó đầu tiên thì đúng. Thấy khi chạy thử kịch bản demo 13/12/2026.
14. **Hỏi theo vị** ("tôi muốn uống món chua", "béo béo", "vị đắng", "ít ngọt"): model chuyển nhân viên vì chưa được dạy; "trà trái cây chua"
    thành tên món. Riêng "món nào ngọt" ra `goi_y{loai: "ngọt"}`. Cần trường Vị (mục 5) trước khi sinh dữ liệu. Thấy khi hỏi thử 13/12/2026.
15. Khi sinh dữ liệu: giữ ngưỡng giống nhau 0,85 và thêm luật chặn "trùng khuôn" với câu test trong `datagen/check_v5.py`.

Các câu nêu ở trên đã dùng để tìm lỗi, nên không dùng lại làm câu test.

**Thêm từ phiếu AI đóng vai (13/12/2026, 48 câu `AI-N2`, `AI-N3`, `AI-N3-kho`, chạy 1 lần, menu chụp sẵn + vị món, chấm tay): 40 đúng, 2 thiếu ý, 6 sai.**
Đây là câu AI viết, không phải số đo người dùng thật. Chi tiết: `dataset/user_real/tim_loi/ket-qua-13-12.json` (không commit).
- "cái giữa có gì trong đó vậy" → lấy món đầu thay vì món giữa (nặng nhất: trả lời chắc chắn nhưng sai món). `ordinals` chưa có "giữa".
- "minh khong an duoc vi dang…", "m ko an dc vi chua…" → chuyển nhân viên `di_ung`; `goi_y` chưa có cách tránh một vị.
- "cappuccino vs ca phe sua cai nao ngot hon vay" → chuyển nhân viên; `tra_mon` chưa có cách hỏi vị.
- "troi nang chet đi dc, uong gi cho mat day" → chuyển nhân viên `suc_khoe`.
- "…ko hợp vị, có món nào khác giá mềm mềm ko" → hiểu thành size M, có món 35.000đ.
- Thiếu ý: "giá bao nhiêu vậy, với có ngọt nhiều ko", "co ngot gắt hong, với lai size L bao nhieu tien" → không trả lời phần ngọt.

## 7. File chính (`chatbot_backend/`)

| File | Vai trò |
|---|---|
| `app/main.py` | Thứ tự một lượt: lưới an toàn → chọn số thứ tự → ý định chờ vị trí → model → chạy công cụ → (lần gọi 2) → lưu |
| `app/safety.py` | Lưới an toàn: bảng SAFE / STRICT / CLUES, caffeine viết sai, tuổi trẻ nhỏ / người cao tuổi |
| `app/ordinals.py` | Câu chỉ chọn số thứ tự |
| `app/compare.py` | Phát hiện model chép "rẻ hơn" của lượt trước, gọi lại không kèm lịch sử |
| `app/recommend.py` | Lọc, xếp hạng, rẻ hơn / đắt hơn, `_end_of_range`, `_relax` |
| `app/tools.py`, `app/llm.py`, `app/writer.py` | Công cụ, gọi model, kiểm tra câu model viết |
| `app/firebase.py` | Nơi duy nhất được truy cập Firestore |
| `app/debug_log.py` | Nhật ký thử nghiệm, chỉ khi `CHAT_DEBUG_LOG=1` |
| `dataset/v5/` | Train / val của `meow-tools` |
| `notes/eval_report_tools.md`, `notes/app_test_meow-tools-v1.md` | Báo cáo số đo và thử app thật |
| `notes/model_card_tools.md`, `notes/model_card.md` | Model card của `meow-tools` (cách D) và `meow-intent` (cách A) |
| `notes/demo_runbook.md`, `notes/huong-dan-demo.txt` | Hướng dẫn demo chạy local |

Kế hoạch gốc: `docs/ke-hoach-chatbot-goi-cong-cu.md`, `docs/ke-hoach-dataset-v5.md`. Thư mục `docs/` bị `.gitignore`, chỉ có trên máy này.

## 8. Máy khác (chỉ để dự phòng)

Vẫn làm việc trên máy này. Mục này chỉ dùng khi máy hỏng hoặc phải demo trên máy khác; các lệnh chạy bên dưới đúng cho cả máy này.

### File phải chép tay (không có trên git)

Giữ đúng thư mục cha `D:\mq\DACN2\`. Đổi chỗ thì sửa đường dẫn trong `chatbot_backend/scripts/env.ps1`.
Chép bằng USB hoặc kênh riêng của bạn; không gửi các file có khóa qua chat hay đưa lên git.

| File | Có khóa? | Ghi chú |
|---|---|---|
| `D:\mq\DACN2\models\meow-tools-q4_k_m.gguf` | không | 2.497.280.384 byte. Cũng có trên Google Drive: `MyDrive/meow-tools-v1/out/` |
| `D:\mq\DACN2\secrets\` (cả thư mục, 2 file) | **có** | Khóa service account của backend; file địa chỉ Kaggle (chỉ cần khi `LLM_MODE=kaggle`) |
| `meow_coffee\.env` | **có** | Cấu hình app Flutter. Không có thì app không chạy. Mẫu tên biến: `.env.example` |
| `meow_coffee\chatbot_backend\.env` | **có** | Cấu hình backend. Mẫu: `chatbot_backend/.env.example`; máy này dùng `LLM_MODE=local`, `LOCAL_LLM_MODEL=meow-tools`, `LLM_TIMEOUT=15` |
| `meow_coffee\docs\` (cả thư mục) | xem lại | Kế hoạch, hướng dẫn. Bị gitignore |
| `chatbot_backend\dataset\user_real\khoa\`, `tim_loi\` | câu người thật | Chỉ khi đã thu câu. Hiện `tim_loi` trống. Thư mục `khoa`: người dùng tự chép, Claude không mở |
| `D:\mq\DACN2\.claude\launch.json` | không | Không bắt buộc: để Claude tự bật backend và app web |

Không cần chép: `.venv`, `build`, `.dart_tool`, `chatbot_backend\logs`, model gốc Qwen3 (chỉ để so sánh, tải bằng `ollama pull`).

SHA256 của `meow-tools-q4_k_m.gguf`:

```text
aa07a040b3bf5770a72fb39b5dfd4e15b9cb672c8706cdca9198f12cc3d3e914
```

Kiểm tra sau khi chép (chữ hoa / thường không quan trọng):

```powershell
(Get-FileHash D:\mq\DACN2\models\meow-tools-q4_k_m.gguf -Algorithm SHA256).Hash
```

### Cài lần đầu

Máy này dùng Python 3.13.13, Flutter 3.47.9, Ollama 0.40.22. Chạy trong PowerShell, từ `D:\mq\DACN2\meow_coffee`:

```powershell
git switch feat/chatbot-tools
cd chatbot_backend
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.\scripts\setup_tools_model.ps1
.venv\Scripts\python.exe -m pytest -q
```

`setup_tools_model.ps1` tạo model `meow-tools` trong Ollama rồi so khuôn chat; báo lệch khuôn thì đừng dùng. `ollama ps` trên RTX 3050 4 GB báo
34% CPU / 66% GPU là bình thường; máy khác có thể khác, nên đo lại thời gian.

### Chạy backend

```powershell
cd D:\mq\DACN2\meow_coffee\chatbot_backend
. .\scripts\env.ps1
.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

Chạy được khi log có `Model: LOCAL Ollama … (meow-tools)` và `products cập nhật: 25 món`. Kiểm tra nhanh: `http://localhost:8000/health`.

### Dựng và mở app web

Trong `meow_coffee\.env` phải có `ASSISTANT_API=http://localhost:8000` và `ASSISTANT_TIMEOUT_SECONDS=40`; đổi `.env` thì dựng lại.

```powershell
cd D:\mq\DACN2\meow_coffee
flutter pub get
flutter build web
chatbot_backend\.venv\Scripts\python.exe -m http.server 5051 --bind 127.0.0.1 --directory build\web
```

Mở `http://localhost:5051`, đăng nhập, bấm nút Trợ lý AI góc phải Trang chủ. Lệnh Flutter hay sửa các file sinh tự động; trả lại bằng:

```powershell
git checkout -- linux/flutter macos/Flutter windows/flutter
```

### Chấm điểm

Trong `chatbot_backend`, Ollama đang chạy, không cần bật backend. Val khoảng 7 phút. `with_guard` là điểm cả hệ thống, `recalled` là các câu phải gọi lại.

```powershell
.venv\Scripts\python.exe scripts\eval_val_v5.py --model meow-tools --out notes\eval_val_v5_may-moi.json
```

Test khóa (`scripts\eval_tools.py`) chỉ chấm, không sửa theo câu sai.

## 9. Các bước merge (CHƯA chạy, chỉ chạy khi người dùng nói)

`main` đang ở `29561ee`, là gốc của nhánh; đã thử merge trong bộ nhớ ngày 13/12/2026: không xung đột (nếu `main` chưa đổi). Chạy trong PowerShell, từ `D:\mq\DACN2\meow_coffee`,
từng lệnh một, lệnh nào lỗi thì dừng.

### 9.1. Trước khi merge

```powershell
git fetch origin
git status -sb
git rev-parse main origin/main
```

Phải thấy: cây làm việc sạch, nhánh `feat/chatbot-tools` trùng với origin, hai dòng cuối đều bắt đầu bằng `29561ee`. Khác thì dừng lại xem.
Kiểm tra thêm: mục "Trước khi merge" ở phần 5, và test backend, test app đều qua.

### 9.2. Gắn nhãn bản dự phòng cách A

```powershell
git tag -a chatbot-cach-a 29561ee -m "Chatbot cach A (meow-intent), ban du phong"
git push origin chatbot-cach-a
```

### 9.3. Merge

```powershell
git switch main
git merge --no-ff feat/chatbot-tools -m "feat(chatbot): merge approach D (tool calling, meow-tools)"
```

Chưa push vội. Dùng `--no-ff` để có một commit merge riêng, sau này hoàn tác bằng một lệnh. Không ghi đồng tác giả.

### 9.4. Kiểm tra sau merge, trước khi push

1. `git diff main feat/chatbot-tools` không in gì.
2. Trong `chatbot_backend`: `.venv\Scripts\python.exe -m pytest -q`; ở thư mục gốc: `flutter test`. Trả lại file sinh tự động (mục 8).
3. Bật backend: log phải có `(meow-tools), timeout 15s`; `http://localhost:8000/health` trả `ok` và `menu_ready` là `true`.
4. Build web, đăng nhập tài khoản khách, xóa lịch sử chat trợ lý, hỏi theo kịch bản ở mục 4 của `notes/demo_runbook.md`.
5. Quét bí mật các commit `origin/main..main` (repo công khai): không có `.env`, khóa, token, `.gguf`, tên hay số điện thoại khách.

Đạt cả năm mục mới push:

```powershell
git push origin main
```

Có mục không đạt và **chưa push**: `git merge` chưa ảnh hưởng ai. Xem `git status` sạch và `git log --oneline -1` đúng là commit merge, rồi
bỏ nó bằng `git reset --keep origin/main` (không mất nhánh `feat/chatbot-tools`).

### 9.5. Quay về cách A

Cách A cần model `meow-intent`. Ngày 13/12/2026 Ollama trên máy này **không có** model đó (chỉ có `meow-tools` và model gốc Qwen3), và
`D:\mq\DACN2\models\` cũng không có file GGUF của nó. Nên chuẩn bị trước buổi demo:

1. Tải `meow-intent-q4_k_m.gguf` từ Google Drive `MyDrive/meow-intent-v3/gguf_final/` về `D:\mq\DACN2\models\`.
2. Trong `chatbot_backend`: `.\scripts\setup_local_model.ps1` (không đụng tới `meow-tools`).

**Chạy tạm cách A để demo** (không đổi `main`):

```powershell
git switch --detach chatbot-cach-a
```

Người dùng sửa `LOCAL_LLM_MODEL=meow-intent` trong `chatbot_backend\.env`, bật lại backend, dựng lại app web (mục 8). Log phải ghi
`(meow-intent)`. Xong thì `git switch main` và trả lại `LOCAL_LLM_MODEL=meow-tools`. Nên xóa lịch sử chat trợ lý khi đổi qua lại.

**Bỏ hẳn cách D khỏi `main`** (đã push, giữ nguyên lịch sử, không dùng `push --force`):

```powershell
git switch main
git revert -m 1 <mã commit merge>
git push origin main
```

Sau khi revert như vậy, muốn đưa cách D trở lại thì phải revert chính commit revert đó; merge lại nhánh cũ sẽ không mang code về.
