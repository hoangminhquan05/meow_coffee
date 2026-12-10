# Review dataset v2 — sửa nhãn caffeine (10/12/2026)

## Vì sao sửa

Dataset v1 (09/12/2026) có câu gốc `"{dish} có cafein không"` nằm trong nhóm **ingredients**. Vì vậy model học
`{"action":"search_menu","field":"ingredients"}` cho câu hỏi caffeine, và backend trả lời bằng danh sách thành phần.

Nhãn này sai về khái niệm: **caffeine là một chất, không phải thành phần**.
- Menu chỉ lưu thành phần (cà phê, sữa, trà…). Trà, matcha, cacao đều có caffeine dù thành phần không ghi "cà phê".
- Danh sách thành phần không trả lời được câu hỏi caffeine, và có thể khiến khách hiểu sai ("không thấy cà phê → không có caffeine").
- Câu caffeine thường là câu hỏi sức khỏe (mất ngủ, bầu bí, tim mạch). Hệ thống đã có quy tắc: câu sức khỏe → chuyển nhân viên.

**Quyết định:** mọi câu hỏi caffeine → `{"action":"handoff"}`. Câu `"{dish} có cà phê không"` vẫn là hỏi thành phần,
vì cà phê là nguyên liệu và menu có lưu.

## Thay đổi

| File | Thay đổi |
|---|---|
| `datagen/seeds.py` | Bỏ `"{dish} có cafein không"` khỏi `ingredients`. Thêm nhóm `caffeine` (25 câu gốc train + 4 câu gốc val, nhãn handoff). |
| `datagen/build.py` | `TARGETS` thêm `caffeine: (60, 8)`. Nhóm caffeine chọn món như handoff. Lịch sử của câu hỏi lại (`clarify`, `mt_dangling`) không được chứa câu khách gõ tên món (lỗi phụ, xem dưới). |
| `app/llm.py` | `SYSTEM_PROMPT`: `dị ứng/sức khỏe` → `dị ứng/sức khỏe/caffeine`. MockLLM bắt `cafein / caffeine / cafeine / decaf` → handoff. |
| `tests/test_datagen.py` | +3 test: nhóm caffeine luôn handoff, không câu caffeine nào ra ingredients, MockLLM chuyển caffeine, lịch sử câu hỏi lại không nhắc món. |
| `dataset/*` | Sinh lại train/val. `test.jsonl` dựng lại bằng `scripts/make_test.py` (chỉ đổi system prompt; **107/107 câu và nhãn giữ nguyên**, đã so từng dòng). |

Câu gốc caffeine bao phủ các kiểu hỏi sau:
- **Có hay không**: "{món} có cafein không", "trong {món} có caffeine không", "{món} chứa caffeine không".
- **Bao nhiêu**: "{món} bao nhiêu caffeine", "lượng caffeine trong {món} là bao nhiêu", "{món} có nhiều cafein không".
- **Cách nói khác**: "chất kích thích", "uống có bị tỉnh ngủ không", "decaf", "là không caffeine phải không".
- **Câu chung, không nêu món**: "món nào không có caffeine", "quán có đồ uống decaf không", "trà ở quán có caffeine không".
- **Câu nối tiếp**: "món đó có caffeine không", "vậy nó có cafein không" (khi đã có lịch sử, vẫn là handoff).
- **Cách viết**: cafein, caffeine, cafeine, caffein, cafêin. Lỗi gõ, không dấu và viết hoa được thêm tự động.
- Val dùng cách hỏi riêng, không có trong train: "hàm lượng caffeine sao", "có chứa cafein hay không", "zero caffeine", "cái đó có caffeine hông".

Đã bỏ cách viết "cà phê in": nó quá giống "có cà phê không" (hỏi thành phần), dễ dạy model lẫn hai loại.

## Kết quả kiểm tra

| Kiểm tra | v1 | v2 |
|---|---|---|
| Số mẫu train / val / test | 2100 / 211 / 107 | **2160 / 219 / 107** |
| `scripts/check_dataset.py` | 0 lỗi | **0 lỗi** |
| `pytest` toàn bộ | 166 passed | **171 passed** (33 deselected = test cần Firebase/Kaggle) |
| Câu caffeine trong train → nhãn | **15 câu → ingredients** ❌ | **52 câu → handoff**, 0 → ingredients |
| Câu caffeine trong val → nhãn | 0 câu | 7 → handoff |
| Lịch sử có lượt "hỏi caffeine → trả thành phần" | 8 | 0 |
| "{món} có cà phê không" → ingredients (đối chứng, phải giữ) | có | còn 9 câu ✅ |
| Câu hỏi lại mà lịch sử khách đã gõ tên món | 1 | 0 |
| Trùng prompt y hệt train↔val↔test | 0 | 0 |
| Trùng câu hỏi (chuẩn hóa) train↔test | 0 | 1 (xem dưới) |
| Prompt dài nhất | — | ~1 555 ký tự, dưới max_len 1024 token |

Số nhóm khác giữ nguyên, chỉ thêm `caffeine` (60 train / 8 val). Trong 60 mẫu caffeine train có 52 câu chứa chữ
caffeine; 8 câu còn lại là các cách nói "chất kích thích", "tỉnh ngủ", "decaf".

Phân bố action (train): search_menu 64%, handoff 14% (v1: 12%), faq 9%, ask_clarify 8%, greet 4%.

## Soi tay

- Đọc ngẫu nhiên 30 mẫu caffeine train, toàn bộ caffeine val, và 3 mẫu ngẫu nhiên mỗi nhóm (20 nhóm). Không thấy nhãn sai.
- Ví dụ đạt:
  - `"TS HAT DE CO NHIEU CAFEIN KHONG ạ?"` → handoff.
  - `"món đó có caffeine ko??"` (lịch sử đang nói Trà trái cây) → handoff.
  - `"tra sua socola co ca phe khong"` → ingredients (đúng, vì hỏi thành phần).

## Điểm còn lưu ý (không chặn train)

1. **Lỗi phụ đã sửa luôn.** Câu "hỏi lại" (ask_clarify) đôi khi có lịch sử là câu handoff có tên món. Ví dụ: lịch sử
   "con dị ứng trứng có uống trà đào được không", rồi khách hỏi "Có nóng không" → nhãn ask_clarify. Nhãn này đáng
   tranh cãi vì món đã nằm trong lịch sử. Generator giờ bỏ các câu có tên món khỏi lịch sử của nhóm này.
2. **Trùng 1 câu với test**: câu chỉ có tên món "trà sữa hạt dẻ" (khách chọn món sau câu "Bạn muốn hỏi món nào?").
   Lịch sử và nhãn khác nhau hoàn toàn (train: sizes/temperature, test: price), nên không lộ đáp án. Giữ nguyên.
3. **Không** thêm mẫu "sức khỏe viết không dấu", dù model card v1 gợi ý. Gợi ý đó lấy từ lỗi trên tập test; thêm vào
   là dùng test để chỉnh model và làm điểm test v2 đẹp giả. Nhóm handoff đã có câu không dấu nhờ noise.
4. **Câu kiểu "uống buổi tối món nào không có caffeine"** là xin gợi ý. Giai đoạn 1 nó là handoff; sang giai đoạn 2
   (recommend) cần quyết lại: caffeine vẫn không có trong dữ liệu menu, nên đề xuất giữ handoff.
5. **SYSTEM_PROMPT đã đổi.** Model đang chạy (v1) được train với prompt cũ, nên backend hiện gửi prompt hơi khác lúc
   train. Thay đổi chỉ thêm 1 chữ, model v1 vẫn chạy được, nhưng nên train lại sớm để hai bên khớp nhau.

## Train lại

Không đổi siêu tham số. 2160 mẫu → 270 bước/epoch × 2 = 540 bước (v1: 526), khoảng 32 phút trên T4.
1. Kaggle → dataset riêng tư chứa `train.jsonl` + `val.jsonl` → **New Version**, upload 2 file mới từ `chatbot_backend/dataset/`. **Không** upload `test.jsonl`.
2. Notebook `train_meow_kaggle.ipynb` → Add Input / cập nhật dataset lên version mới → **Save Version → Save & Run All**.
3. Output → cập nhật dataset `meow-intent-gguf` (New Version) bằng `gguf/meow-intent-q4_k_m.gguf` mới.
4. Notebook phục vụ → cập nhật input `meow-intent-gguf` lên version mới → chạy như cũ → dán URL/token vào `kaggle_llm.json`.
5. Chấm: `scripts/eval.py --split val --format json`, rồi `--split test --format json`. So với v1 (test: đúng mọi trường 91,6%, same reply 92,5%).
   Câu test caffeine ("mất ngủ… ít caffeine") phải ra handoff.
