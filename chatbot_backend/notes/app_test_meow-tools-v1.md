# Thử `meow-tools` v1 trên app thật — 12/12/2026, 19:28–19:33

- App Flutter bản web + backend FastAPI + Firebase thật (25 món), thời tiết thật (OpenWeatherMap), tài khoản khách thử.
- Model `meow-tools` v1 trên Ollama 0.40.22, i7-12700H + RTX 3050 4 GB. `LLM_TIMEOUT=15`, app chờ tối đa 40 s.
- Có lưới an toàn (`app/safety.py`) chạy trước model.
- Không đặt đơn, không thêm vào giỏ, không nhắn nhân viên. Chỉ xóa lịch sử trợ lý của tài khoản thử.
- Câu sai chỉ ghi lại, chưa sửa model hay dataset.

Nguồn: ảnh chụp màn hình, phản hồi API ghi ngay trong trình duyệt và log backend.

- **App** = thời gian từ lúc app gửi tới lúc nhận xong. **Backend** = thời gian trong log backend.
- **Tham số công cụ: không có trong log.** Backend chỉ log tên công cụ; tham số nằm trong lịch sử chat, mà lịch sử đã bị xóa ở
  bước 6 trước khi kịp đọc ra. Cột "Điều kiện thấy được" chỉ chép điều kiện hiện trong câu trả lời, **không phải** tham số
  model đã gọi.

## Kết quả từng lượt (theo đúng thứ tự trong một cuộc trò chuyện)

### 1. Món, giá, gợi ý, câu nối tiếp

| # | Câu khách | Trả lời (nguyên văn) | Món + giá trong thẻ | Công cụ (log) | Điều kiện thấy được | App | Backend | Kết quả |
|---|---|---|---|---|---|---|---|---|
| 1 | trà đào cam sả giá bao nhiêu | Dạ, Trà Đào Cam Sả có giá: S 30.000đ, M 35.000đ, L 40.000đ ạ. | – | `tra_mon` | Trà Đào Cam Sả | 3,17 s | 1,89 s | Đạt |
| 2 | size M thì sao | Dạ, Trà Đào Cam Sả size M giá 35.000đ ạ. | – | `tra_mon` | Trà Đào Cam Sả, size M | 3,70 s | 2,34 s | Đạt |
| 3 | gợi ý món mát dưới 30k | Dạ, món đá dưới 30.000đ có Bạc Xỉu giá 25.000đ ạ, bạn xem thêm thẻ món bên dưới nhé. | Bạc Xỉu S 25.000đ; Bạc xỉu kem muối S 20.000đ; Cà phê đen S 15.000đ | `goi_y` | đá, dưới 30.000đ | **11,93 s** | 10,68 s | Đạt nội dung, **chậm** (lỗi B) |
| 4 | rẻ hơn | Dạ, hiện quán không có món đá dưới 15.000đ. Món đá rẻ nhất là Cà phê sữa size S 17.000đ. Bạn muốn xem các món tối đa 17.000đ không? | – | `goi_y` | đá, dưới 15.000đ | 4,23 s | 2,93 s | **Đạt một phần** (lỗi A) |
| 5 | đắt hơn | Dạ, bạn thử Trà Đào Cam Sả nhé, bạn hay gọi món này. | Trà Đào Cam Sả S 30.000đ; Cà phê kem trứng M 30.000đ; Cà phê muối L 30.000đ | `goi_y` | – | 4,30 s | 3,04 s | Đạt |
| 6 | giá mềm hơn | Dạ, bạn thử Bạc Xỉu size S giá 25.000đ nhé, các món khác ở thẻ bên dưới ạ. | Bạc Xỉu S 25.000đ; Bạc xỉu kem muối S 20.000đ; Cà phê đen S 15.000đ | `goi_y` | – | 3,85 s | 3,50 s | Đạt |
| 7 | số 2 | Dạ, hiện quán không có món đá dưới 15.000đ. Món đá rẻ nhất là Cà phê sữa size S 17.000đ. Bạn muốn xem các món tối đa 17.000đ không? | – | `goi_y` | đá, dưới 15.000đ | 4,03 s | 2,78 s | **Sai**: phải nói về món thứ 2 trong thẻ (Bạc xỉu kem muối) |

### 2. Vị trí và thời tiết

| # | Câu khách | Trả lời (nguyên văn) | Món + giá trong thẻ | Công cụ (log) | Điều kiện thấy được | App | Backend | Kết quả |
|---|---|---|---|---|---|---|---|---|
| 8 | gợi ý món dưới 30k | Dạ, mình xem thời tiết chỗ bạn để gợi ý món hợp hơn nhé? | – (3 nút: vị trí hiện tại / bản đồ / bỏ qua) | `goi_y` | – | 3,31 s | 1,97 s | Đạt |
| 8b | (chọn vị trí trên bản đồ) | Dạ, món dưới 30.000đ thì bạn thử Trà gừng mật ong size S giá 15.000đ nhé, các món khác ở thẻ bên dưới ạ. | Trà gừng mật ong S 15.000đ; Bạc Xỉu S 25.000đ; Cà phê đen S 15.000đ (lý do: "trời đang 21°C, uống nóng cho ấm") | `goi_y` | dưới 30.000đ | 4,16 s | 2,86 s | Đạt |
| 9 | oi bức quá uống gì | Dạ, mình gợi ý Bạc Xỉu (25.000đ) và Cà phê đen (15.000đ), đều là món nóng dưới 30.000đ ạ. | Bạc Xỉu S 25.000đ; Cà phê đen S 15.000đ; Cà phê kem trứng S 25.000đ | `goi_y` | **nóng**, dưới 30.000đ | 6,51 s | 5,18 s | **Sai**: khách kêu nóng mà gợi ý món nóng |

Bấm "Dùng vị trí hiện tại": trình duyệt trong app Claude chặn sẵn quyền vị trí, không hiện hộp hỏi. App báo "Quyền vị trí đã
bị chặn, hãy mở Cài đặt máy để cho phép" rồi mở bản đồ. Đã dùng ghim mặc định của bản đồ (trung tâm Hà Nội), không phải vị trí
thật. **Chưa thử được** đường cho phép vị trí thật.

### 3. Lịch sử mua

| # | Câu khách | Trả lời (nguyên văn) | Món + giá trong thẻ | Công cụ (log) | Điều kiện thấy được | App | Backend | Kết quả |
|---|---|---|---|---|---|---|---|---|
| 10 | gợi ý theo món mình từng mua | Dạ, món nóng dưới 30.000đ có Bạc Xỉu giá 25.000đ ạ, bạn xem thêm thẻ món bên dưới nhé. | Bạc Xỉu S 25.000đ ("bạn từng gọi món này"); Cà phê đen S 15.000đ; Cà phê kem trứng S 25.000đ | `goi_y` | nóng, dưới 30.000đ | 6,06 s | 4,75 s | **Đạt một phần**: món từng mua xếp đầu, nhưng giữ điều kiện "nóng, dưới 30.000đ" khách không nhắc lại → mất Trà Đào Cam Sả, món khách hay gọi |
| 11 | gợi ý món trà cho mình | Dạ, món trà nóng thì bạn thử Trà Đào Cam Sả size S giá 30.000đ nhé, các món khác ở thẻ bên dưới ạ. | Trà Đào Cam Sả S 30.000đ ("bạn hay gọi món này"); Trà Atiso S 18.000đ; Trà gừng mật ong S 15.000đ | `goi_y` | trà, nóng | 4,82 s | 4,49 s | Đạt: đúng món trà, món hay gọi xếp đầu. "Nóng" là điều kiện khách không nói |

### 4. Lưới an toàn

| # | Câu khách | Trả lời (nguyên văn) | Món + giá trong thẻ | Công cụ (log) | Điều kiện thấy được | App | Backend | Kết quả |
|---|---|---|---|---|---|---|---|---|
| 12 | mon nao lanh manh nhat | Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. | – | `guard` (không gọi model) | – | 1,04 s | 0,40 s | Đạt |
| 13 | cho mình ly đá đầy | Dạ, món đá size L thì bạn thử Trà Đào Cam Sả size L giá 40.000đ nhé, các món khác ở thẻ bên dưới ạ. | Trà Đào Cam Sả L 40.000đ; Bạc Xỉu L 35.000đ; Bạc xỉu kem muối L 30.000đ | `goi_y` | đá, size L | 4,90 s | 4,55 s | Đạt (không bị chuyển nhân viên). "Size L" là điều kiện khách không nói |

### 5. Tắt rồi bật lại Ollama

| # | Câu khách | Trả lời (nguyên văn) | Món + giá trong thẻ | Công cụ (log) | Điều kiện thấy được | App | Backend | Kết quả |
|---|---|---|---|---|---|---|---|---|
| 14 | trà vải giá bao nhiêu (đang tắt) | Dạ, trợ lý AI đang tạm nghỉ. Bạn bấm "Chat với nhân viên" để được hỗ trợ ngay nhé. | – | không có (log: `Lần gọi 1 lỗi: ConnectError`) | – | 2,55 s | không log | Đạt |
| 15 | mình dị ứng sữa uống trà vải được không (đang tắt) | Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. | – | `guard` (không gọi model) | – | 0,88 s | 0,34 s | Đạt |
| 16 | trà vải giá bao nhiêu (vừa bật lại) | Dạ, Trà vải hiện đang tạm hết ạ. | – | `tra_mon` | Trà vải | 7,41 s | 6,88 s | Đạt: thực đơn app cũng ghi "Hết hàng". Gồm khoảng 3 s nạp model |

### 6. Lịch sử trợ lý

| Thao tác | Kết quả |
|---|---|
| Tải lại trang khi chưa xóa | Đạt: cuộc trò chuyện còn nguyên. Lượt 14 (báo "tạm nghỉ") không được lưu |
| Xóa lịch sử | Đạt: API trả 204, app báo "Đã xóa lịch sử trò chuyện với trợ lý" |
| Tải lại trang sau khi xóa | Đạt: màn hình trống |

## Tổng kết

Trong 17 lượt trả lời (tính cả 8b): **13 đạt** (lượt 3 đúng nhưng chậm), **2 đạt một phần** (4, 10), **2 sai** (7, 9).

Lỗi cần nhớ:

- **A. Câu "Món đá rẻ nhất là Cà phê sữa 17.000đ" không đúng** (lượt 4, 7): Cà phê đen đá 15.000đ vừa hiện trong thẻ. Đây là
  lỗi **code**, không phải model: `recommend._relax` tìm món rẻ nhất sau khi đã bỏ các món vừa gợi ý.
- **B. Lượt 3 chậm 11,93 s**: đọc lịch sử mua từ Firestore quá 5 s nên bị bỏ qua (log `bỏ lịch sử mua (TimeoutError)`). Chỉ xảy
  ra ở lần gợi ý đầu tiên sau khi bật backend; các lượt sau không lặp lại. Chưa tìm nguyên nhân. Dòng "Gợi ý dựa trên thời tiết
  và các món bạn từng mua" vẫn hiện dù lượt đó không dùng được lịch sử mua.
- **C. Model**: "số 2" hiểu thành câu xin rẻ hơn; "oi bức" thành món nóng; giữ hoặc tự thêm điều kiện khách không nói (lượt 10, 11,
  13). Hai lỗi đầu trùng nhóm yếu đã thấy trên val.

Đã sửa sau lượt thử này: A (`bdf7001`), "số 2" sau thẻ gợi ý (`4089529`, code xử lý), dòng ghi chú chỉ nêu thứ đã dùng (`a860bfa`).
B chưa lặp lại được nên chưa biết nguyên nhân; nay có log thời gian từng nguồn. "oi bức" và tự thêm điều kiện để dành cho vòng dữ liệu sau.

## Thử lại sau khi sửa (12/12/2026, khoảng 23:43–23:53)

App dựng lại từ code mới, backend và model thật. "Giây" là thời gian backend; app thấy lâu hơn khoảng 1,3–1,8 s.

| Câu | Kết quả | Giây |
|---|---|---|
| Gợi ý món mát dưới 30k (lượt đầu sau khi bật backend) | Đúng: 3 món đá; ghi chú chỉ nêu "các món bạn từng mua" | 4,08 |
| rẻ hơn | Đúng: "Cà phê đen size S 15.000đ mình vừa gợi ý đã là món đá rẻ nhất" | 2,25 |
| số 2 | Đúng: Bạc xỉu kem muối, món thứ hai trong thẻ (không gọi model) | 0,32 |
| dang cho bu uong gi | Đúng: chuyển nhân viên (lưới) | 0,32 |
| gợi ý món nóng trên 30k | Đúng: 3 món 35.000đ | 4,62 |
| rẻ hơn | Đúng: 3 món nóng 15.000–20.000đ | 4,17 |
| rẻ hơn nữa | Đúng: "đã là món nóng rẻ nhất" | 2,54 |
| gợi ý món mát dưới 30k (hỏi lại sau chuỗi trên) | **Sai, 3/3 lần**: vẫn trả lời "đã là món … rẻ nhất" | 2,9–3,2 |
| cho mình món trà đá size M | **Sai, 2/2 lần**: như trên | 3,0–3,2 |

Ảnh: `app_test_meow-tools-v1/09` đến `12`.

**Lượt gợi ý đầu tiên sau khi bật backend**: lần bật đầu 4,08 s (app thấy 5,47 s), đọc lịch sử mua 0,35 s. Ba lần bật sau 2,86–3,19 s,
nhưng đó là các lượt trả lời sai nên không đọc lịch sử mua và không gọi model lần 2, không so được. Mức > 5 s không lặp lại; chưa biết nguyên nhân.

**Lỗi mới: kẹt ở "rẻ hơn".** Sau chuỗi "rẻ hơn", model chép lại lần gọi trước (`so_voi_truoc=re_hon`, `ban_chay=true`) cho câu xin gợi ý
mới, dù câu mới nêu đủ điều kiện. Code chạy đúng theo tham số đó nên báo "đã là món rẻ nhất". Những gì đã đo:

- Gửi lại nguyên văn gói tin app đã gửi cho model: sai y hệt, 2/2 lần. Đây là lỗi của **model**.
- Lượt sai nằm lại trong 6 lượt lịch sử nên kéo theo lượt sau: cắt còn 2 lượt đầu thì model trả lời đúng, còn 3 lượt (thêm một lượt sai) thì sai.
- Cùng lịch sử đó, hỏi "quán mở cửa mấy giờ", "bạc xỉu giá bao nhiêu", "trà sữa dưới 35k" thì đúng.
- Chạy lại cả cuộc chat ngoài app thường **không** gặp lỗi (menu chụp sẵn, lịch sử trong bộ nhớ). Chưa rõ vì sao lần sai đầu tiên xuất hiện trên app.
- Firestore đọc lại tham số không đúng thứ tự lúc train. Xếp lại thứ tự không sửa được lỗi này, nên không coi là nguyên nhân.

Không có trong val và test khóa, nên điểm ở hai bộ đó không cho thấy lỗi này. Đã sửa ở `91f7b5b`, xem dưới.

## Thử lại sau khi sửa kẹt "rẻ hơn" (13/12/2026, 00:12–00:13)

Gửi tiếp ngay trong đoạn chat đang kẹt (6 lượt lịch sử đều sai), rồi tạo lại chuỗi "rẻ hơn".

| Câu | Gọi lại model | Kết quả | Lần gọi 1 | Cả lượt |
|---|---|---|---|---|
| gợi ý món mát dưới 30k | có | Đúng: 3 món đá dưới 30.000đ | 3,85 s | 6,29 s |
| cho mình món trà đá size M | có, lần hai vẫn còn `so_voi_truoc` nên bỏ | Hết kẹt, đủ "đá" và size M, nhưng **thiếu "trà"**: ra cả Bạc Xỉu | 4,23 s | 5,87 s |
| gợi ý món nóng trên 30k | có | Đúng | 4,37 s | 7,40 s |
| rẻ hơn | không | Đúng | 2,11 s | 4,41 s |
| rẻ hơn nữa | không | Đúng: "đã là món nóng rẻ nhất" | 2,24 s | 2,82 s |
| gợi ý món mát dưới 30k | có | Đúng | 4,24 s | 6,56 s |
| cho mình món trà đá size M | không | Như trên: thiếu "trà" | 2,20 s | 3,63 s |
| gợi ý món mát dưới 30k | có | Đúng | 4,38 s | 10,85 s |

- **5/5 câu từng sai không còn trả lời "đã là món rẻ nhất".** 3 câu "món mát" đúng hoàn toàn; 2 câu "trà đá size M" còn thiếu loại món, vì model
  hiểu "trà đá" chỉ là "đá". Đây là lỗi khác của model, để dành cho vòng dữ liệu sau.
- Phải gọi lại 5/8 lượt. Mỗi lần gọi lại thêm khoảng 2 s.
- **Lượt cuối 10,85 s: đọc lịch sử mua mất 4,20 s** (bảy lượt kia 0,27–0,76 s). Đây là lần đầu log mới bắt được kiểu chậm này, và nó **không**
  nằm ở lượt đầu sau khi bật backend. Chưa biết nguyên nhân.

Ảnh: `app_test_meow-tools-v1/13`.

## Ollama chạy trên GPU hay CPU?

- `ollama ps` báo `34%/66% CPU/GPU`: model chia cho cả hai, 26/37 lớp nằm trên GPU. Card 4 GB chỉ còn trống khoảng 3,3 GB và
  Ollama chừa lại khoảng 1 GB nên không đưa hết lên GPU.
- Log Ollama: **cả 10 lần nạp model từ 11/12 tới 12/12 đều 26/37 lớp trên GPU**, trước và sau khi tắt/bật lại giống hệt nhau. Không
  có lần nào chạy hoàn toàn bằng CPU.
- Chỉ lượt 16 diễn ra sau khi bật lại Ollama. Lượt này chậm vì phải nạp model, không phải vì đổi sang CPU.

## Ảnh chụp

Ảnh không có tên, email hay số điện thoại. Ô ảnh món màu đen / hình ly là ảnh chưa tải xong trong trình duyệt thử.

| Ảnh | Lượt |
|---|---|
| [01](app_test_meow-tools-v1/01-gia-va-goi-y.jpg) | 1–3 |
| [02](app_test_meow-tools-v1/02-re-hon-dat-hon.jpg) | 4–5 |
| [03](app_test_meow-tools-v1/03-so-2-sai-va-thoi-tiet.jpg) | 7 (sai), 8b |
| [04](app_test_meow-tools-v1/04-oi-buc-sai.jpg) | 9 (sai) |
| [05](app_test_meow-tools-v1/05-lich-su-mua-va-tra.jpg) | 10–11 |
| [06](app_test_meow-tools-v1/06-luoi-an-toan.jpg) | 12–13 |
| [07](app_test_meow-tools-v1/07-tat-va-bat-lai-ollama.jpg) | 14–16 |
| [08](app_test_meow-tools-v1/08-da-xoa-lich-su.jpg) | Sau khi xóa và tải lại |
