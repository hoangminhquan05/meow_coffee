# Model card: `meow-tools` v1

> Từ 14/12/2026 backend dùng `meow-tools-v2`. Điểm của hai bản: mục 0 của `ban-giao-phien-chatbot.md`.

Model chọn công cụ cho trợ lý AI của Meow Coffee (cách D). Viết 13/12/2026, số lấy từ `eval_report_tools.md` và `app_test_meow-tools-v1.md`.
Model của cách A (`meow-intent`) có model card riêng: `model_card.md`.

## Model làm gì

Một lượt chat gọi model tối đa hai loại việc:

1. **Chọn công cụ.** Đọc câu khách và tối đa 6 lượt gần nhất, rồi gọi một trong bốn công cụ (thêm `phi_giao_hang` khi câu nói chuyện giao hàng), hoặc tự trả lời câu ngắn (chào hỏi, hỏi lại):

   | Công cụ | Dùng khi | Tham số |
   |---|---|---|
   | `tra_mon` | Hỏi về một món | `ten`, `hoi`, `size`, `nong_da` |
   | `goi_y` | Xin gợi ý món | `gia`, `nong_da`, `khong_ca_phe`, `loai`, `size`, `so_voi_truoc`, `ban_chay` |
   | `thong_tin_quan` | Địa chỉ, điện thoại, giờ nhận đơn | `chu_de` |
   | `chuyen_nhan_vien` | Dị ứng, sức khỏe, đơn hàng, khiếu nại, so sánh món… | `ly_do` |

2. **Viết câu trả lời** từ dữ liệu công cụ trả về (gợi ý món, không có món, hỏi "tất cả" về một món). Câu viết phải qua bộ kiểm tra
   `app/writer.py`; không qua thì dùng câu mẫu.

Giá, size, thành phần và món gợi ý luôn do **code** lấy từ dữ liệu thật trên Firestore, không phải model tự nghĩ ra.

## Phần code bao quanh model

Điểm "cả hệ thống" gồm cả các phần này, không phải công của riêng model:

- `app/safety.py`: câu sức khỏe rõ nghĩa → chuyển nhân viên trước khi gọi model.
- `app/ordinals.py`: "số 2", "cái đầu tiên" sau thẻ gợi ý → code lấy món.
- `app/compare.py`: model chép "rẻ hơn" của lượt trước vào câu mới → gọi lại model một lần, không kèm lịch sử.

## Model gốc và cách train

| | |
|---|---|
| Model gốc | Qwen3-4B-Instruct-2507 (`unsloth/Qwen3-4B-Instruct-2507-unsloth-bnb-4bit`) |
| Phương pháp | LoRA bằng Unsloth: r = 16, alpha = 16, dropout 0 |
| Siêu tham số | 2 epoch (836 bước), learning rate 1e-4, batch 2 × tích lũy 4, max length 2048, seed 42 |
| Phần cứng | Google Colab, GPU T4 |
| Xuất bản | GGUF `q4_k_m`, 2.497.280.384 byte, chạy bằng Ollama trên máy local |
| SHA256 | `aa07a040b3bf5770a72fb39b5dfd4e15b9cb672c8706cdca9198f12cc3d3e914` |
| Notebook | `kaggle/train_meow_tools_colab.ipynb` |
| Cài vào Ollama | `scripts/setup_tools_model.ps1` (tự so khuôn chat với lúc train) |

## Dữ liệu

| Tập | Số mẫu | Nguồn |
|---|---|---|
| train | 3.340 (2.540 chọn công cụ + 800 viết câu) | Sinh tự động bằng `datagen/`, menu chụp 25 món |
| val | 334 (254 + 80) | Sinh tự động, tách riêng; căn cứ để sửa dataset |
| test khóa | 120 | Viết tay (`dataset/test_tools.jsonl`), không dùng để train |

**Chưa có câu nào của người dùng thật**: mọi tập dữ liệu và câu tìm lỗi đều do Claude viết hoặc sinh tự động.

## Kết quả

Máy i7-12700H, RTX 3050 4 GB, Ollama 0.40.22, `temperature = 0`.

| | Ngưỡng merge (test khóa) | Model gốc, val | Val, chỉ model | Val, cả hệ thống | Test khóa, chỉ model | Test khóa, cả hệ thống |
|---|---|---|---|---|---|---|
| Đúng công cụ | ≥ 95% | 65,4% | 96,1% | 96,5% | 100% | 100% |
| Đúng tham số | ≥ 90% | 40,9% | **84,3%** | **85,0%** | 98,3% | 98,3% |
| Lỗi nghiêm trọng | 0 | 13 | 1 | 0 | 0 | 0 |

- Câu model viết bị bộ kiểm tra loại: val 2,5%, test khóa 0% (ngưỡng ≤ 10%).
- p95 cả lượt trên test khóa: 3,26–3,48 s qua bốn lần đo, lần cuối 3,44 s (ngưỡng ≤ 15 s). Trên app thật phần lớn lượt có gọi model mất 3–6,5 s.
- Val chấm ở commit `91f7b5b`, test khóa chấm lần cuối ở `7efe90a` (13/12/2026, bản để merge): đạt cả năm ngưỡng.
  Điểm này không chấm danh sách món được gợi ý.
- App thật 12/12/2026, 17 lượt: 13 đạt, 2 đạt một phần, 2 sai. Một số lỗi sau đó đã sửa bằng code.

### Câu sức khỏe

Gặp 134 câu lạ lần đầu: model tự chuyển nhân viên **128/134**, lưới trong code bắt 20/134. Sau khi chỉnh lưới theo chính các câu này thì cả hệ thống
chuyển đủ 134, nhưng con số đó không nói lên khả năng với câu mới.

## Giới hạn đã biết

**Về số đo**

- Điểm test khóa **lạc quan**: dữ liệu train chia theo điểm yếu đo trên chính bộ này, 28% câu test giống câu train từ 0,8 trở lên. Đọc kèm điểm val.
- Val và test khóa không có hội thoại dài kiểu "rẻ hơn → rẻ hơn nữa → câu mới", nên không thấy lỗi kẹt.

**Về model**

- **Câu nối tiếp yếu nhất**: trên val đúng tham số 68,0% (gợi ý nối tiếp) và 73,3% (tra món nối tiếp).
- Chép điều kiện của lượt trước vào câu mới. `app/compare.py` chỉ chặn khi câu mới **không** có từ so sánh; "có món nào rẻ không" sau chuỗi
  "rẻ hơn" vẫn có thể bị kẹt.
- "oi bức quá uống gì" ra món nóng. "trà đá size M" bỏ mất "trà". Hai món nối bằng "cùng" bị gộp thành một.
- So sánh kèm giá ("rẻ hơn, dưới 30k") thường mất mức giá.
- Có câu sức khỏe gõ sai hoặc không dấu bị bỏ sót khi không có lưới. **Không dùng để tư vấn dị ứng hay sức khỏe.**
- Kết quả Ollama không lặp lại tuyệt đối dù `temperature = 0`: chênh một câu giữa hai lần chấm là bình thường.

**Về nơi chạy**

- Chỉ chạy local qua Ollama (`LLM_MODE=local`). Notebook Kaggle chưa phục vụ model này.
- Máy chỉ có CPU (i5-13420H, 22 câu, 13/12/2026): cả lượt p50 20,1 s, p95 34,3 s. Quá chậm để demo, chỉ dùng khi sửa code.

Danh sách lỗi đầy đủ cho vòng dữ liệu sau: mục 6 của `ban-giao-phien-chatbot.md`.

## Không dùng cho

Tư vấn y tế hay dinh dưỡng, xử lý đơn hàng hay tiền, trả lời thay nhân viên khi khách khiếu nại.
