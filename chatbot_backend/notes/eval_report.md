# Đánh giá model nhận diện ý định

Chấm bằng `scripts/eval.py` qua URL Kaggle (Ollama, GPU T4, `temperature=0`, `num_predict=128`),
cùng `SYSTEM_PROMPT` + `user_prompt()` với lúc chạy thật. Chi tiết từng câu sai: `notes/eval_*.json`.

Chỉ số:
- **JSON**: đầu ra parse được JSON · **Schema**: đúng khuôn `Intent`
- **Action**: đúng hành động · **Exact**: khớp mọi trường (query chép đúng chữ khách gõ)
- **Same reply**: câu backend trả cho khách giống hệt câu dựng từ nhãn (thước đo cuối cùng)

## Baseline — model gốc `qwen3:4b-instruct-2507-q4_K_M`, chưa fine-tune (09/12/2026, val 211 câu)

| Cách gọi | JSON | Schema | Action | Exact | Same reply | Độ trễ p50 / p95 |
|---|---|---|---|---|---|---|
| Không ép schema | 99,5% | **0%** | 0% | 0% | 0% | 0,94 s / 1,69 s |
| Ép JSON schema (`format=<schema>`) | 100% | 100% | 19,9% | 10,4% | 19,9% | 0,84 s / 1,02 s |

Theo nhóm (ép schema): search_menu 0/139 · handoff 48% · faq 50% · greet 78% · ask_clarify 72% (đúng action).

Nhận xét:
- Không ép schema, model gốc **không theo khuôn của quán**: lấy tên hành động làm khoá
  (`{"search_menu": {"query": ..., "field": ...}}`, `{"ask_clarify": "Không rõ..."}`), có lúc trả
  `faq_topic: "availability"` → 0% đúng schema dù hiểu ý khá nhiều câu.
- Ép schema thì JSON luôn hợp lệ, nhưng 136/139 câu hỏi món thành `ask_clarify`. **Phần lớn lỗi này do cách ép,
  không phải do model** (xem mục "Vì sao không ép JSON schema" bên dưới): con số dòng này đánh giá thấp model gốc.
  Chưa đo model gốc với `format="json"` (notebook phục vụ đã chuyển sang bản fine-tune).
- Kết luận: chỉ viết system prompt là **không đủ**; cần fine-tune để model học khuôn JSON, chép tên
  món, lấy tên món từ lịch sử và các trường `size`/`temp`/`faq_topic`.

## Sau fine-tune — `meow-intent` (09/12/2026, val 211 câu)

Qwen3-4B-Instruct-2507 + LoRA r=16, 2100 mẫu train, 2 epoch (31 phút trên T4), xuất GGUF q4_k_m, chạy Ollama.

| Cách gọi | JSON | Schema | Action | Exact | Same reply | Độ trễ p50 / p95 |
|---|---|---|---|---|---|---|
| Không ép | **100%** | **100%** | **98,1%** | **80,1%** | **83,9%** | 0,56 s / 0,73 s |
| `format="json"` (app dùng từ 09/12) | 100% | 100% | 98,1% | 80,1% | 83,9% | 0,57 s / 0,73 s |
| Ép JSON schema | 100% | 100% | 33,6% | 33,6% | 33,6% | 0,65 s / 0,75 s |

Theo nhóm (không ép): greet 100% · handoff 100% · faq 95% · ask_clarify 88,9% · search_menu 71,9% exact / 77,7% reply.
Notebook train chấm cùng val bằng model 4-bit + LoRA (chưa xuất GGUF): action 96,7%, exact 82,0% → xuất GGUF
q4_k_m gần như không làm mất chất lượng.

**42 câu sai (không ép), theo trường lệch** (trong ngoặc: số câu khách vẫn nhận đúng câu trả lời):
- 13 chỉ lệch `query` (4) — chép thừa/thiếu chữ quanh tên món: "Trà sữa caramel **chia**", "**ga** tra trai cay",
  "huong duong **chu**", "sapoche" thiếu "sinh to".
- 7 chỉ lệch `temp` (3) + 6 lệch `query`+`temp` (0) — bỏ sót nóng/đá khi khách viết "ice/am/da/jóng"
  (hay chép luôn vào tên món: "tra bi dao **am**", "cf den **da**"),
  hoặc tự thêm `temp` khi khách không nói ("Cf den dang ban gia nao" → cold).
- 5 chỉ lệch `field` (1) + 3 `field`+`temp` — chủ yếu câu nối tiếp ngắn ("vay het nhiru??" → availability thay vì price).
- 3 lệch `action` — "mon do co size gi" / "cái vuwaf r giá nhiêu" (không có lịch sử) đáng lẽ `ask_clarify`;
  "combo sang" → handoff.
- 1 faq → handoff ("Mún goi quan thy goij so nao?" — số điện thoại).

Hướng cải thiện nếu cần (sửa theo lỗi **val**, không nhìn test): thêm mẫu tách `temp` khỏi tên món khi khách
viết dính ("tra dao da", "bi dao am", "matcha ice"), thêm mẫu câu hỏi giá KHÔNG có nóng/đá, thêm câu ngắn
"món đó/cái vừa rồi" khi lịch sử rỗng.

## Vì sao không ép JSON schema (`format=<schema>`)

Ollama chuyển schema thành grammar với các khoá **theo thứ tự chữ cái**: `action, faq_topic, field, query, size, temp`.
Model (và dữ liệu train) viết `query` trước `field` → sau khi viết `query`, grammar không cho viết `field` nữa:
đầu ra thành `{"action":"search_menu","query":"Cafe Đen","size":"L","temp":"hot"}` → thiếu `field` → `checked()`
hạ thành `ask_clarify`. Vì vậy app dùng `format="json"` (chỉ ép JSON hợp lệ) và để Pydantic kiểm tra khuôn `Intent`;
kết quả giống hệt không ép.

## Bước 9 — tập test khoá (107 câu, viết tay, chưa từng dùng để chỉnh model) — 09/12/2026

| Model | Cách gọi | JSON | Schema | Action | Exact | Same reply | p50 / p95 |
|---|---|---|---|---|---|---|---|
| meow-intent | không ép | **100%** | 100% | **99,1%** | **91,6%** | **92,5%** | 0,57 s / 0,69 s |
| meow-intent | `format="json"` (app) | 100% | 100% | 99,1% | 91,6% | 92,5% | 0,55 s / 0,68 s |
| Model gốc | không ép | 100% | **0%** | 0% | 0% | 0% | 0,74 s / 1,28 s |
| Model gốc | `format="json"` | 100% | 0% | 0% | 0% | 0% | 0,73 s / 1,15 s |
| Model gốc, **bỏ qua sai khuôn** (gỡ `{"search_menu": {...}}` thành `action` + trường) | `format="json"` | — | — | 83,2% | 46,7% | 53,3% | |

Model gốc luôn tự đặt khuôn riêng (lấy tên hành động làm khoá, thêm trường lạ như `availability: true`,
`ingredients: [...]` tự bịa) → app không dùng được (0%). Kể cả khi gỡ khuôn hộ nó, model gốc chỉ đúng hành động 83%
và đúng mọi trường 47% (hay đoán `size`, `temp`, chọn sai `field`). Fine-tune nâng lên 99% / 92% và học đúng khuôn.

Ngưỡng kế hoạch: ≥ 95% JSON hợp lệ không ép → **đạt (100%)**; ≥ 90% đúng action + mọi trường → **đạt (91,6%)**.
Theo nhóm: ask_clarify / faq / greet 100% · search_menu action 100%, exact 88,4% · handoff 93,3%.

9 câu sai:
- **1 câu sức khoẻ không dấu bị trả lời** — "ba bau uong ca phe muoi co sao ko a" → `search_menu/ingredients`
  (đáng lẽ handoff). Khách nhận danh sách thành phần (đúng dữ liệu, không có lời khuyên y tế), nhưng đây là loại
  lỗi cần tránh → **việc phải làm nếu train lại:** thêm mẫu sức khoẻ/dị ứng viết không dấu.
- 4 câu nóng/đá: chép "đá" vào tên món ("cafe sữa đá", "bac xiu da", "yaourt đá") thay vì `temp=cold`;
  "còn cà phê sữa?" không kế thừa `temp` từ lượt trước. Backend vẫn tìm đúng món, chỉ mất nhãn "(đá)".
- 2 câu size: "size to" → M (đáng lẽ L); nối tiếp "còn bạc xỉu kem muối thì sao" không giữ size M của lượt trước.
- 1 câu cắt tên món ("tra chanh gia tay" → "tra chanh"); 1 câu chép tên món đầy đủ từ lịch sử thay vì chữ khách
  gõ ("flan" → "Cacao dầm flan") — câu trả lời vẫn đúng.

### End-to-end qua API (`pytest -m e2e -s`, 33 ca, model thật + menu chụp + lịch sử trong bộ nhớ)

**0 lỗi nghiêm trọng, 33/33 ca đúng ý** (`notes/e2e_results.json`). Bộ kiểm tra so mọi câu trả lời với dữ liệu menu:
giá từng size, danh sách size, còn bán/tạm hết, thành phần đủ và đúng thứ tự, nóng/đá, món không có trong menu,
món chưa nhập thành phần (Trà lựu đỏ → chuyển nhân viên), câu dị ứng/bầu/tiểu đường (→ chuyển nhân viên).
Đã thử bộ kiểm tra với 7 câu trả lời sai cài sẵn: bắt đủ 7.

### Độ trễ lần gọi A (`scripts/latency.py`, 50 lượt, 09/12/2026 ~04:00)

Máy Windows → Cloudflare quick tunnel → Kaggle GPU T4 (Ollama), model `meow-intent`:

| | n | p50 | p95 | max |
|---|---|---|---|---|
| Câu đơn | 25 | 0,62 s | 0,73 s | 0,94 s |
| Kèm 6 cặp lịch sử | 25 | 0,62 s | 0,69 s | 0,75 s |

Timeout `OllamaLLM` chốt **5 s** (p95 × 1,5 = 1,1 s quá sát vì tunnel có lúc chập chờn); quá hạn → câu "trợ lý AI
đang tạm nghỉ" + nút chat với nhân viên.
