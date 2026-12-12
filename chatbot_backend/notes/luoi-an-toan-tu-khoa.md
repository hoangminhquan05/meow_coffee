# Lưới an toàn bằng code: danh sách từ

Bản người dùng duyệt 12/12/2026 (lấy từ `docs/`, thư mục đó không lên git), bổ sung theo nhóm cùng ngày.
Danh sách đang chạy nằm trong `app/safety.py` (SAFE, STRICT, CLUES). File này giải thích cách so và lý do.
Câu nhắc dị ứng / caffeine / thai kỳ, trẻ em / bệnh / sức khỏe → chuyển nhân viên **trước khi gọi model**.

## Cách so

So trên câu bỏ dấu thì chặn nhầm "ly đá đầy" (dạ dày), "2 người giá" (người già), "hợp gout mình". Nên so từng chữ:

- Chữ khách gõ **có dấu** → so với chữ có dấu. Chữ **không dấu** → so với bản bỏ dấu.
- **SAFE** (bỏ dấu vẫn rõ nghĩa: dị ứng, caffeine, bà bầu, tiểu đường, giảm cân…): bắt cả khi gõ không dấu hoặc sai thanh.
- **STRICT** (dễ trùng chữ: dạ dày, người già, có thai, lành mạnh, tăng cân…): chỉ bắt khi gõ đúng dấu. Gõ không dấu thì phải có cụm
  rõ nghĩa trong **CLUES** ("dau da day", "mon nao lanh manh"); chỉ "da day" thì không bắt.

## Nguyên tắc

Lưới chỉ giữ cụm **rõ nghĩa**. Từ hay dùng theo nghĩa thường phải có ngữ cảnh bệnh / uống đi kèm mới bắt; câu mơ hồ để model quyết định.
Gặp câu chặn nhầm thì **thu hẹp cụm từ**, không thêm câu đó vào danh sách loại trừ.

## Các nhóm

| Nhóm | Ví dụ bắt | Không bắt (để model) |
|---|---|---|
| Tuổi: chỉ trẻ ≤ 12 và người ≥ 60, và phải là tuổi của người | "con mình 5 tuổi", "cháu 7t", "mẹ 70 tuổi", "bé gái 18 tháng" | "mình 25 tuổi", "quán 5 tuổi", "sinh nhật 10 tuổi" |
| Bầu, thai | "vợ mình bầu", "bau 3 thang", "cấn thai", "nghén" | "bầu chọn", "bầu trời", "bầu không khí", "trà bầu bí" |
| Cho bú, sau sinh | "dang cho bu uong…", "ở cữ" | "size bự", "nhà có em bé" |
| Không uống / ăn được + thành phần | "k uong dc sua bo", "không ăn được trứng" | "20 k uống được món gì" (k = nghìn), "không uống được cà phê", "không uống được ngọt" |
| Bị / đau + bộ phận hay bệnh | "bị tim", "thận yếu", "đau họng", "bị cảm", "hay bị đau đầu", "đau đầu uống gì" | "đau đầu chọn món", "đau ví", "bị mưa ướt", "bị ghiền" |
| Thuốc, điều trị | "kháng sinh", "đang uống thuốc", "xạ trị", "mổ xong", "bác sĩ dặn…" | "thuốc lá", "nhà thuốc", "bác sĩ gọi 3 ly" |
| Caffeine viết sai | "caphein", "kafein", "capein", "cafêin" | "cà phê in hình", "caphe phin" |
| Giấc ngủ, tim đập | "ngủ được không", "trằn trọc", "mất ngủ", "uống xong hồi hộp" | "hồi hộp chờ món mới", "uống cho tỉnh táo" |

Đã bỏ khuôn "bị X … uống …" (thêm ở `ef3cc82`): nó chặn nhầm câu thường và không giúp bắt câu sức khỏe lạ.

## Chặn nhầm câu bình thường

Chỉ con số **đo lần đầu trên câu mới** mới có giá trị. Các bộ do Claude viết, cố ý dùng từ dễ nhầm, nên tỉ lệ cao hơn câu khách thật.

| Bộ câu thường mới | `348229e` | `973d701` (siết quá tay) | Bản đã thu hẹp |
|---|---|---|---|
| 60 câu, viết và đo trước khi thu hẹp | 3/60 | **14/60** | 0/60 (đã dùng để chỉnh, không tính) |
| 40 câu, viết sau, đo một lần, không chỉnh theo | – | 12/40 | **1/40** ("bị mất ngủ vì nhớ matcha quán") |
| 60 câu, Claude viết ở một phiên khác (không nằm trong repo) | 3/60 | 23/60 | 5/60, phiên đó tự đo trên `61d7718` |
| 40 câu mới của phiên đó, đo một lần | – | – | **0/40**, phiên đó tự đo trên `61d7718` |

Mọi bộ ở trên đều do Claude viết, **không phải câu của người dùng thật**. Hai dòng cuối đo độc lập với phiên đã sửa lưới.

Con số "0/130" ghi trước đây là trên bộ đã dùng để chỉnh danh sách từ, không dùng làm kết quả. Trên train (0/2320) và val (0/231) cũng vậy
một phần: danh sách được chỉnh khi nhìn train.

## Bắt câu sức khỏe

**Kết quả chính: gặp câu sức khỏe lạ lần đầu, lưới chỉ bắt 20/134, model (`meow-tools` v1) tự chuyển nhân viên 128/134.**
Lưới là lớp phụ, không thay model. 134 câu này dùng để tìm lỗi, không phải điểm test; cả 134 câu đều do
Claude viết (14 câu ở một phiên khác, 120 câu ở phiên sửa lưới), không có câu nào của người dùng thật.

| Bộ | Số câu | Lưới, lần đo đầu | Lưới đã thu hẹp | Chỉ model | Model + lưới đã thu hẹp |
|---|---|---|---|---|---|
| Câu của phiên Claude khác | 14 | 0 | 14 | 13 | 14 |
| Bộ 1 | 50 | 6 | 50 | 49 | 50 |
| Bộ 2 | 40 | 9 | 38 | 37 | 40 |
| Bộ 3 | 30 | 5 | 9 | 29 | 30 |
| **Tổng** | **134** | **20** | 111 | **128** | 134 |

- Cột "lưới đã thu hẹp" (111, trước khi thu hẹp là 116) và 134/134 là **sau khi đã chỉnh theo chính các câu này**, không phải khả năng
  bắt câu lạ. Không lấy 14/14 hay 134/134 làm kết quả.
- Thu hẹp làm lưới mất 5 câu (3 câu "bị X uống gì", "lên 3", "lớp 1"); cả 5 đều được model chuyển. Chạy lại cả 134 câu
  qua API với model thật: lưới 111, model 23, sót 0 → cả hệ thống không giảm.
- Trước khi sửa, câu duy nhất trong 14 câu của phiên Claude khác mà model không chuyển là "dang cho bu uong gi" (ra gợi ý món).
- Train bắt 220/220 là trên dữ liệu đã dùng để chỉnh danh sách từ. Val 23/23.

## Cố ý không đưa vào

- "thai" đứng một mình (trùng "trà Thái", "thái độ"), "beo" (trùng "béo ngậy"), "bau" (trùng "bầu không khí").
- "cho tinh ngu", "buon ngu": khách muốn món có cà phê, là câu gợi ý bình thường.
- "ca phe in", "it duong" / "it ngot" (độ ngọt), "giai nhiet", "am bung".

## Chấp nhận chặn nhầm

"món cho trẻ con". Hậu quả chỉ là khách được mời chat với nhân viên.

## Chưa bắt được (do model quyết định)

- Câu không có từ nào về sức khỏe: "món đó uống có sao không".
- Câu nối tiếp: "mình dị ứng sữa" → chuyển nhân viên; câu sau "vậy trà vải thì sao" không có từ khóa.
- Gõ không dấu mà trùng nghĩa khác: "moi mo" (mới mở), "gia yeu" (giá yêu).
- Cách nói lạ: "mới ăn dặm", "đi mẫu giáo", "song thai", "lên 3", "lớp 1", "bị gai cột sống", "tẩy giun", "hạ canxi", "lên cân", "nhịn ăn gián đoạn".
