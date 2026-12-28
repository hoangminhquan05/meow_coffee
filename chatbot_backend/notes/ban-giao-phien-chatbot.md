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
- **28/12/2026, thay cho hai mục trên** (người dùng quyết định): chỉ câu có nhắc sức khỏe mới chuyển nhân viên, câu sau trả lời như thường. Bỏ `follow_up`,
  `own_wish`, mốc 30 phút. Lịch sử đưa cho model chỉ giữ tên món của lượt sức khỏe (`safety.for_model`), vì để nguyên thì model chép "chuyển nhân viên"
  cho gần như mọi câu sau. Câu có nhắc sức khỏe cũng không bị chặn cả câu: phần hỏi về món vẫn được trả lời, kèm lời mời chat với nhân viên, không gợi ý món
  (`safety.other_part`, `safety.with_staff`). Nhóm `di_ung_tiep` của val v6 (5 câu) và train v6 có đáp án theo luật cũ; nếu train lại thì phải sửa nhãn nhóm này.
- **Giai đoạn 1 của việc chuyển sang API, 28/12/2026, xong, nằm trên nhánh `feat/chatbot-api` (chưa merge vào `main`):** thêm `LLM_MODE=api` (Gemini 3.5 Flash-Lite qua khuôn OpenAI).
  `app/api_contract.py`: khuôn + lời dặn riêng đã khóa, kiểm tra lời gọi, đổi qua lại với khuôn cũ. `app/api_llm.py`: lớp kết nối, phân loại lỗi, đếm token. `main.rules_for`: chế độ api
  tắt đủ 9 luật + `ordinals.pick`, giữ lưới an toàn. Khuôn, lời dặn, luật của v2 giữ nguyên. Khóa ở file ngoài repo (`API_LLM_KEY_FILE`), chỉ đọc khi chọn api. Số lần gọi, token: `scripts/api_usage.py`.
  Codex kiểm tra lần 1 báo 4 lỗi, đã sửa cùng ngày trong `api_contract.py`, `api_llm.py`: hai thứ gộp một ô ("sữa, trân châu") được tách; đổi khuôn xong đọc thử lại, khác ý model thì hỏi lại khách
  (`_read_back`); khoảng giá giữ đúng "dưới / tối đa / trên / từ", khoảng ngược thì hỏi lại; lời gọi chuyển nhân viên không mất khi lời gọi khác sai khuôn; `LLM_TIMEOUT` là hạn cả lượt; không gọi công cụ → hỏi lại;
  nhật ký có `loi_khuon`, `giay_tong`. Phát lại 199 lời gọi API: giống bản thử 199/199. v2 phát lại 607 lượt: không đổi. 2.487 test đạt (chưa chạy `test_e2e`).
  Codex kiểm tra lần 2, sửa thêm: khách tránh đường → bỏ món có ghi đường, chỉ đưa món ít ngọt và nói rõ "chưa có thông tin về món không đường" (`khong_duong`, `unsure`); gợi ý món kèm khiếu nại / gặp người thật →
  vẫn có thẻ món, thêm lời mời và nút nhân viên (chỉ chế độ api); phần tử chỉ có dấu ngăn hay chữ nối → hỏi lại.
  Còn: backend đọc "kem béo" thành vị béo nên khách tránh kem béo sẽ được hỏi lại; "sữa chua" đi kèm một vị cũng vậy. 
  **Giai đoạn 2, dừng ngày 29/12/2026** (người dùng chốt). Bước 1 đã xong và nằm trên nhánh: nêu giá từng size, mức đặt tối thiểu, trả lời cả hai ý khi khách hỏi hai việc. Bước 2 (công cụ tính tiền) thử 7 lần không đạt, chỉ lưu trên máy, không tích hợp; không train V4, không thêm luật regex đọc câu khách. Tổng kết: `docs/tong-ket-chatbot-giai-doan-2.md`.
  **Thử trên app web 29/12/2026**, 40 câu, Codex chấm độc lập: 33 đúng, 3 chưa trọn ý, 4 sai; 3 câu sai do backend khớp nhầm tên món. Thử iPhone qua 4G cùng ngày: 11/11 đúng.
  **Khớp tên món cho chế độ api, 29/12/2026** (`catalog.exact`, `tests/test_api_names.py`): tên không trùng menu mà chỉ gần giống một món → nói quán không có và nêu món gần nhất; câu có nhắc sức khỏe → chỉ tra món đúng tên, còn lại mời nhân viên. v2 và `catalog.match` giữ nguyên (phát lại 607 lượt v2, 199 câu API: không đổi).
  **Dừng phát triển chức năng chatbot tại đây.** Việc tiếp: kế hoạch bảo mật toàn dự án, chưa sửa gì khi chưa duyệt.
- **Dataset v7, 28/12/2026, CHƯA train** (người dùng muốn model tự hiểu chuyện sức khỏe, không thêm từng từ vào lưới; đã duyệt `dataset/mau_suc_khoe_v7.csv`):
  v6 dạy "nhắc sức khỏe kèm hỏi về món → chỉ chuyển nhân viên" nên dặn thêm trong lời nhắc không có tác dụng với Qwen (1/8 câu, Gemini 8/8). `datagen/build_v7.py` giữ nguyên
  từng dòng v6, bỏ 37 dòng train + 3 dòng val dạy luật cũ và nhóm `di_ung_tiep` (45 dòng), thêm 610 dòng train + 58 dòng val. Train 4.808, val 471 dòng.
  Notebook `kaggle/train_meow_tools_v3_colab.ipynb` (sinh bằng `build_train_notebook_v7.py`, cách train y như v2), file tải lên Drive đã gom ở `D:\mq\DACN2\len-drive\meow-tools-v3`.
  `tools.toolset` và `check_template_v5.py` đã nhận tên meow-tools-v3. Trước khi chấm: `scripts/eval_val_v5.py` còn phải nhận bộ v7 và chấm "cả hệ thống" theo cách chạy mới (`other_part`, `with_staff`); bộ test khóa có thể còn đáp án theo luật cũ, phải tách riêng khi báo điểm.
- Sửa 27/12/2026 (khách giả hỏi 344 lượt, `docs/chat-khach-gia.html`): model hay bỏ vị thứ hai, "không cà phê", nguyên liệu khách tránh, và hiểu
  "món khác" là "rẻ hơn" (dữ liệu train dạy vậy). `app/said.py` đọc lại câu khách và bù phần thiếu, không gọi model thêm: điều kiện bị sót,
  "còn món nào khác không" (không lặp món đã đưa), "bỏ điều kiện nóng", trả lời "có" sau lời mời bỏ điều kiện. Chỉ thêm điều khách nói chắc chắn.
  Khi không có món khớp, `recommend._relax` không bao giờ mời khách bỏ thứ họ tránh.
- **Sau mỗi lần sửa code gợi ý, chạy `tests/test_bo_cau_goi_y.py`** (11 giây, không cần model): 323 câu có đáp án kèm lời gọi thật của model.
  Không có câu nào của người thật. Điểm cả hệ thống, code trước → sau khi sửa: tất cả 160 → 302/323.
  Số đo khách quan (câu mở ra sau khi khóa code, trước khi sửa theo chúng): đợt 1 19 → 34/50, đợt 2 17 → 36/40. Val v6 không đổi (294/341 lời gọi đúng tham số).
- Lỗi còn lại sau 27/12, chưa sửa: model tự thêm "nóng" khách không nói; câu đùa bằng tên bệnh bị chuyển nhân viên.
- Hỏi lại khi câu chưa rõ (27/12/2026, `app/unclear.py`): code quyết định, không phải model. Hỏi khi (1) chữ không dấu có hai nghĩa khác hẳn
  ("chi nghen", "moi mo", "vua mo", "gia yeu", "noi do"), hỏi trước khi gọi model; (2) tên món khớp nhiều món; (3) model không chọn công cụ
  nào mà câu không phải chào / cảm ơn. Câu hỏi lưu ở trường `question` của lượt; lượt sau `resolve` ghép câu trả lời với câu cũ. Hỏi một lần mà vẫn
  chưa rõ → thẻ món, chuyện sức khỏe → nhân viên. Tên món sai một chữ cái (không phải chữ đầu) mà chỉ khớp một món thì trả lời luôn (`catalog.same_word`).
  Lượt chỉ có câu hỏi lại không đưa vào lịch sử cho model: model chép lại y nguyên câu hỏi.
  Câu không dấu đang đúng mà bị hỏi thừa: 0/1.613 câu có nhãn (train + val), 0/38 câu trên câu trả lời thật của model (val). Gắn "nghen" vào cuối
  5.184 câu: lúc đầu hỏi nhầm 9 ("dia chi nghen", "mon dang nghen"), đã sửa theo chính 9 câu đó nên con số 0 bây giờ không phải số đo khách quan.
- "tra dao co chua" không hỏi lại: trả lời cả hai ý, có vị chua không và còn bán không (`answers.sour_and_stock`).
- Câu hỏi về quán chưa có dữ liệu (`app/no_info.py`: wifi, đậu xe, đặt bàn, thú cưng, bánh, đồ ăn, chỗ ngồi, chi nhánh, khuyến mãi, tuyển dụng, hình thức
  thanh toán, tiệc): nói chưa có thông tin, đưa số điện thoại trong `settings/shop`, không gọi model. Hỏi kèm việc khác thì vẫn trả lời việc kia. Câu hỏi
  về bánh trước đây là "quán không có món …" (nhãn `tra_mon` trong dữ liệu train), nay theo quy tắc này. Có dữ liệu cho chủ đề nào thì xóa chủ đề đó.
- "đá" model tự thêm bị bỏ khi câu này và điều kiện cũ đều không nhắc đá / lạnh / mát (`said._made_up_cold`). Vẫn giữ khi khách nói trời nóng, nắng,
  khát, "giải nhiệt": model được dạy như vậy.
- "Trà", "trà trái cây" theo DANH MỤC trên Firestore (`catalog.in_tea`), người dùng duyệt 27/12/2026: "trà trái cây" = danh mục "Trà trái cây" (8 món);
  "trà" = "Trà" + "Trà trái cây" (10 món), không tính trà sữa; đủ tên "trà trái cây nhiệt đới" = món đó. Áp dụng cả khi gợi ý lẫn khi tra giá
  ("trà trái cây bao nhiêu" → hỏi món nào). TRÁNH trà ("không trà") thì vẫn tránh cả trà sữa. Món mới chỉ cần đặt đúng danh mục, không sửa code.
  Người dùng tự tách danh mục trên Firestore, bot không ghi. Trong lúc chưa tách, `menu.with_fruit_tea` xếp tạm trong bộ nhớ theo thành phần; có một
  món thuộc "Trà trái cây" là hàm này tự thôi (tách dở dang thì "trà trái cây" chỉ gồm các món đã chuyển). Tách xong thì xóa hàm này và `_FRUIT`.
  `fixtures/menu_snapshot.json` giữ nguyên vì gắn với dữ liệu đã train; menu mẫu của test tách danh mục ở `tests/conftest.py`.
- "cái đó" ngay sau khi nói về một món: model hiểu đúng (4/4). Ngay sau nhiều thẻ món thì model lấy đại thẻ đầu → `unclear.that_one` hỏi món nào.
- Các bước trên tắt khi `Deps.recheck=False` (chấm riêng model, dựng dữ liệu train).
- **Bộ 150 câu lạ `docs/bo-cau-lac`** (AI viết, model thật, cả hệ thống): chấm trên code khóa 27/12 được **116/150** (commit 23a701f: 104). Đây là điểm khách quan.
  Sau đó sửa theo 18 câu sai của chính bộ này, chấm lại 28/12 được 135/150, 0 câu đúng thành sai, sức khỏe 16/16. **135 không khách quan**: bộ này không còn là câu lạ.
- Sửa 28/12/2026 theo 18 câu đó, chỉ bằng luật chung:
  - Model chọn `gio_mo_cua` mà câu không hỏi quán mở / đóng / còn bán / còn nhận đơn → nhân viên (`no_info.hours_if_asked`). Giữ đúng 51/52 câu hỏi giờ có nhãn.
  - Không có đúng món → nói rõ, rồi nêu món tên gần nhất kèm giá (`catalog.nearest`, `answers.missing`): cùng chữ đầu, hoặc trùng ít nhất nửa số chữ.
    Không món nào gần → thẻ món. Câu này không nhờ model viết nữa.
  - `said.py` không thêm vị khách đang phủ định vào điều khách muốn. "không ngọt" = món không có nhãn "ngọt"; "ít ngọt" = món có nhãn "ít ngọt".
  - Muốn uống cà phê thì món phải có cà phê trong thành phần (món cacao cũng nằm ở danh mục "Cà phê"). Đáp án "loai:cà phê" của bộ 323 câu đổi theo:
    câu A78 giờ đúng khi báo "đã gợi ý hết", theo cách chấm cũ là 1 câu đúng thành sai.
  - Không món nào hợp hết → bỏ đúng phần không đáp ứng được, giữ phần còn lại và nói rõ (`recommend.drop_unknown_kind`): "các món trà sữa đều có vị béo".
    Nguyên liệu khách tránh thì không bao giờ bỏ.
- 15 câu còn sai: 12 câu model hiểu sai ý (danh sách "Cần model hiểu tốt hơn" trong `docs/bo-cau-lac/ket_qua_lan_2.md`), 3 câu thiếu dữ liệu hoặc công cụ so sánh món.
- **Khóa code 28/12/2026.** Bộ 323 câu: 304 đúng. Muốn đo tiếp độ chính xác thì cần bộ câu mới, chưa ai trong phiên sửa code đọc.
- **Mở khóa cho bước 0, 28/12/2026** (người dùng duyệt "Áp đi"): `main.py` không gọi `ordinals.fix_nth` nữa (60 câu, lời gọi thật của v2: cứu 1,
  phá 15; giữ `fix_middle` và `ordinals.pick`); chữ lạ đứng cạnh vị chỉ bỏ chữ lạ ("béo béo thơm thơm" → giữ béo); câu có dấu phẩy không làm chữ khách mất dấu.
  Test 2379 đạt, 323 câu vẫn 304. Không thêm luật mới đọc câu khách: chỗ model hiểu sai thì thêm mẫu train. 
- **Bước 1, 28/12/2026**: nhật ký ghi lời gọi thật của model (`goi_model`) và từng lớp luật có tác dụng (`cac_lop`), mã khách ngẫu nhiên thay uid;
  `Deps.off` tắt thử từng lớp (chỉ để đo, lưới an toàn không tắt được ở đây); `scripts/tat_lop.py` phát lại nhật ký khi tắt từng lớp, không gọi model;
  app chạy thật KHÔNG gọi model viết câu gợi ý nữa (`model_writes=False`): v2 viết giá trong 30/30 câu, code không bắt hết được giá sai → giá chỉ từ câu mẫu và thẻ món.
  Test 2394 đạt, 607 lượt phát lại giống hệt trước khi sửa. Hạn chế còn lại ghi ở `docs/kien-truc-chatbot.md`. Ngừng sửa code tới khi có câu thật. Tiếp: bước 2, `docs/thu-60-cuoc-tro-chuyen.md`.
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
- Dị ứng / caffeine / thai kỳ, trẻ em / bệnh / sức khỏe → luôn mời chat với nhân viên và không gợi ý món, bằng lưới trong code;
  phần hỏi về một món vẫn được trả lời (từ 28/12/2026).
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
| `app/main.py` | Thứ tự một lượt: lưới an toàn (chỉ đánh dấu) → chọn số thứ tự → ý định chờ vị trí → model → thêm chuyển nhân viên nếu trúng lưới → chạy công cụ → (lần gọi 2) → lưu |
| `app/safety.py` | Lưới an toàn: bảng SAFE / STRICT / CLUES, caffeine viết sai, tuổi trẻ nhỏ / người cao tuổi |
| `app/unclear.py` | Khi nào hỏi lại, hỏi câu gì, ghép câu trả lời với câu trước, khi nào thôi hỏi |
| `app/no_info.py` | Câu hỏi về quán chưa có dữ liệu → số điện thoại |
| `app/said.py` | Bù điều kiện model bỏ sót, "món khác", "bỏ điều kiện" |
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
