# Bàn giao phiên làm việc: chatbot Meow Coffee (12/12/2026)

> **Gửi Claude ở phiên mới:** đọc hết file này trước khi làm. Trả lời người dùng bằng tiếng Việt.
> Có hai bản giống nhau: `docs/` (chỉ trên máy) và `chatbot_backend/notes/` (trên git). Sửa thì sửa cả hai.
> File không chứa khóa hay thông tin cá nhân; giữ như vậy khi cập nhật.

## 1. Tình trạng trong một đoạn

Cách D (model gọi công cụ) chạy được đầu cuối trên nhánh `feat/chatbot-tools` với model `meow-tools` v1 (Ollama). **Chưa merge.**
Yêu cầu 5 việc và phần bổ sung của người dùng (12/12/2026) đã làm xong. Test: backend **1085 passed**, app **119 passed**.

| Commit | Nội dung |
|---|---|
| `bdf7001` | "Rẻ nhất / đắt nhất" tính cả món vừa gợi ý |
| `ef3cc82` | Lưới an toàn thêm nhóm từ (sau đó thấy siết quá tay) |
| `4089529` | "số 2", "cái đầu tiên" → code lấy đúng món trong thẻ |
| `a860bfa` | Log thời gian từng nguồn, dòng ghi chú chỉ nêu thứ đã dùng (`based_on`), làm nóng Firestore |
| `973d701` | Nhật ký che tên gõ không dấu, danh sách từ vào `notes/` |
| `cc83d96` | Thu hẹp lưới an toàn |
| `3344a66` | Bỏ làm nóng Firestore vì đo không có ích |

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
9. Chưa rõ thì hỏi từng câu một, dễ hiểu, có phương án đề xuất.
10. Báo điểm luôn **tách riêng** "chỉ model" và "cả hệ thống", và ghi điểm val cạnh điểm test khóa.

Chạy test: trong `chatbot_backend`, `.venv\Scripts\python.exe -m pytest -q`; `flutter test` ở thư mục gốc của app.
Chạy script cần Firebase: trước đó nạp `. .\scripts\env.ps1` trong PowerShell.

## 3. Quyết định đã chốt

- 4 công cụ: `tra_mon`, `goi_y`, `thong_tin_quan`, `chuyen_nhan_vien`. So sánh 2 món → chuyển nhân viên.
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
- Chỉ dùng `meow-tools` v1 cho tới khi có câu của người dùng thật.

## 4. Số đo chính

Máy i7-12700H, RTX 3050 4 GB, Ollama 0.40.22. Model chia 34% CPU / 66% GPU (26/37 lớp) là **bình thường** trên card này.

| | Model gốc, val | meow-tools v1, val: chỉ model | val: model + lưới | Test khóa: chỉ model | Test khóa: model + lưới |
|---|---|---|---|---|---|
| Đúng công cụ | 65,4% | 96,1% | 96,5% | 100% | 100% |
| Đúng tham số | 40,9% | 84,3% | 84,6% | 98,3% | 98,3% |
| Lỗi nghiêm trọng | 13 | 1 | 0 | 0 | 0 |

- Chấm lại val sau khi thu hẹp lưới: không đổi. Test khóa chấm lại ở `973d701`: không đổi.
- p95 cả lượt lúc máy rảnh: 3,48 s, 3,26 s, 3,40 s (ba lần).
- Điểm test khóa lạc quan: dữ liệu train chia theo điểm yếu đo trên chính bộ này, và 28% câu test giống câu train từ 0,8 trở lên.
- Thử app thật (17 lượt): 13 đạt, 2 đạt một phần, 2 sai. Chi tiết: `chatbot_backend/notes/app_test_meow-tools-v1.md`.

### Lưới an toàn

- **Câu sức khỏe lạ, gặp lần đầu: lưới bắt 20/134, model tự chuyển 128/134.** Lưới là lớp phụ. Đây là câu tìm lỗi, không phải điểm test.
  Không lấy 14/14, 134/134 hay 220/220 (train, đã dùng để chỉnh danh sách từ) làm kết quả.
- Sau khi thu hẹp, chạy lại 134 câu qua cả hệ thống: lưới 111, model 23, sót 0.
- Chặn nhầm đo lần đầu trên câu thường mới: bản `973d701` 14/60 (bộ của người dùng: 23/60); bản thu hẹp **1/40** trên bộ 40 câu chưa dùng để chỉnh.
- Val và test khóa không thấy được chặn nhầm. Mỗi lần sửa lưới phải viết câu thường mới, đo **một lần** trước, rồi mới sửa.
- Nguyên tắc: chỉ giữ cụm rõ nghĩa, câu mơ hồ để model; thu hẹp cụm từ chứ không chép câu ví dụ vào danh sách loại trừ.

### Thời gian đọc Firestore

Làm nóng lúc khởi động không có ích (trung vị 0,29 s không làm nóng, 0,30 s có làm nóng, 12 lần mỗi bên). Mức > 5 s từng gặp trên app
**chưa lặp lại được, chưa biết nguyên nhân**. Log `gợi ý đọc: …` nay ghi giây từng nguồn để lần sau bắt được.

## 5. Việc còn lại (theo thứ tự, mỗi việc một commit)

**Lỗi mới thấy trên app thật, chưa sửa: kẹt ở "rẻ hơn".** Sau chuỗi "rẻ hơn" → "rẻ hơn nữa", câu xin gợi ý mới ("gợi ý món mát dưới 30k",
"cho mình món trà đá size M") vẫn bị trả lời "đã là món rẻ nhất", 5/5 lần. Model chép lại `so_voi_truoc=re_hon` của lượt trước, và lượt sai
nằm trong lịch sử nên kéo theo lượt sau. Hướng sửa bằng code đề xuất (chờ người dùng duyệt): câu khách không có từ so sánh (rẻ / đắt / mắc /
cao / thấp hơn …) mà model gửi `so_voi_truoc` thì bỏ tham số đó và đọc điều kiện từ câu. Cần đo trên val trước khi giữ. Chi tiết và số đo:
`notes/app_test_meow-tools-v1.md`.

Các câu còn lại thử trên app thật đều đúng: "rẻ hơn" tới khi hết món, "số 2", "dang cho bu uong gi". Lượt gợi ý đầu sau khi bật backend 4,08 s.

**Trước khi merge (ghi lại, chưa sửa)**
- `DEFAULT_LOCAL_MODEL` trong `app/config.py` và `LOCAL_LLM_MODEL` trong `.env.example` phải đổi từ `meow-intent` sang `meow-tools`.
- Vị trí thật (GPS) trên điện thoại chưa thử.

**Chờ người dùng**: thu khoảng 50 câu từ 3–5 người theo `dataset/user_real/README.md`.

## 6. Danh sách lỗi cho vòng dữ liệu sau (chưa sửa, phải duyệt trước)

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
9. **Kẹt ở "rẻ hơn"**: câu xin gợi ý mới sau chuỗi so sánh phải bỏ `so_voi_truoc`; thêm mẫu hội thoại dài kiểu này.
10. Khi sinh dữ liệu: giữ ngưỡng giống nhau 0,85 và thêm luật chặn "trùng khuôn" với câu test trong `datagen/check_v5.py`.

Các câu nêu ở trên đã dùng để tìm lỗi, nên không dùng lại làm câu test.

## 7. File chính (`chatbot_backend/`)

| File | Vai trò |
|---|---|
| `app/main.py` | Thứ tự một lượt: lưới an toàn → chọn số thứ tự → ý định chờ vị trí → model → chạy công cụ → (lần gọi 2) → lưu |
| `app/safety.py` | Lưới an toàn: bảng SAFE / STRICT / CLUES, caffeine viết sai, tuổi trẻ nhỏ / người cao tuổi |
| `app/ordinals.py` | Câu chỉ chọn số thứ tự |
| `app/recommend.py` | Lọc, xếp hạng, rẻ hơn / đắt hơn, `_end_of_range`, `_relax` |
| `app/tools.py`, `app/llm.py`, `app/writer.py` | Công cụ, gọi model, kiểm tra câu model viết |
| `app/firebase.py` | Nơi duy nhất được truy cập Firestore |
| `app/debug_log.py` | Nhật ký thử nghiệm, chỉ khi `CHAT_DEBUG_LOG=1` |
| `dataset/v5/` | Train / val của `meow-tools` |
| `notes/eval_report_tools.md`, `notes/app_test_meow-tools-v1.md` | Báo cáo số đo và thử app thật |

Kế hoạch gốc: `docs/ke-hoach-chatbot-goi-cong-cu.md`, `docs/ke-hoach-dataset-v5.md`. Thư mục `docs/` bị `.gitignore`, chỉ có trên máy này.
