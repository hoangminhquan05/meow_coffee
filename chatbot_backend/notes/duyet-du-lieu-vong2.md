# Mẫu dữ liệu vòng 2 để duyệt

Lấy ngẫu nhiên từ `dataset/v6/train.jsonl`. Câu cố ý gõ sai, không dấu. Xem hai cột cuối: **bot hiểu có đúng ý khách không, trả lời có ổn không?**
Thấy câu sai thì báo số thứ tự. Cột "Bot trả lời" là câu app trả ra khi hiểu như cột bên trái, theo quán mẫu: giá, phí, giờ, địa chỉ không phải của quán thật.

## Hỏi phí giao

| # | Trước đó | Khách nhắn | Bot hiểu là | Bot trả lời |
|---|---|---|---|---|
| 1 |  | Chỗ làm cách quán 9km hơn, giao hết nhiêu | Tính phí giao: **9km hơn** | Dạ, quán chỉ giao trong 7 km nên chưa giao tới chỗ cách quán 9 km được ạ. |
| 2 |  | tiền vận chuyển tính sao | **Hỏi cách tính phí / phạm vi giao** (khách chưa nói ở đâu) | Dạ, quán có giao hàng trong 7 km, phí 15.000đ cho 3 km đầu, mỗi km thêm 5.000đ, nhận đơn từ 20.000đ ạ. Bạn cho mình biết chỗ bạn cách quán khoảng mấy km nhé. |
| 3 |  | ship 7 cây số bao nhiêu tiền? | Tính phí giao: **7 cây số** | Dạ, cách quán 7 km thì phí giao hàng là 35.000đ ạ. Lúc đặt đơn, app sẽ tính lại theo đường đi thật tới địa chỉ của bạn. |
| 4 |  | tu qján toi chỗ mik 4 km, ship sao nha... | Tính phí giao: **4 km** | Dạ, cách quán 4 km thì phí giao hàng là 20.000đ ạ. Lúc đặt đơn, app sẽ tính lại theo đường đi thật tới địa chỉ của bạn. |
| 5 |  | bao lau thi giao toi | **Hỏi thời gian giao** | Dạ, mình chỉ hỗ trợ tính phí giao hàng, không báo được thời gian giao ạ. |
| 6 |  | mới đi làm về nè, mang tới đường Lê Lợi được không | Tính phí giao: **đường Lê Lợi** | Dạ, mình chưa tính được khoảng cách theo tên nơi. Quán có giao hàng trong 7 km, phí 15.000đ cho 3 km đầu, mỗi km thêm 5.000đ, nhận đơn từ 20.000đ ạ. Bạn cho mình biết chỗ bạn cách quán khoảng mấy km nhé. |
| 7 |  | Tien ship tinh theo chi | **Hỏi cách tính phí / phạm vi giao** (khách chưa nói ở đâu) | Dạ, quán có giao hàng trong 7 km, phí 15.000đ cho 3 km đầu, mỗi km thêm 5.000đ, nhận đơn từ 20.000đ ạ. Bạn cho mình biết chỗ bạn cách quán khoảng mấy km nhé. |
| 8 |  | ship tới công ty mình nhiêu | Tính phí giao: **công ty đã lưu** | Dạ, địa chỉ Công ty bạn đã lưu cách quán 2,4 km, phí giao hàng là 15.000đ ạ. |
| 9 |  | Sop ơi ship 3 cây rưỡi mất bao lâu, nhiu tiềng?? | Tính phí giao: **3 cây rưỡi** | Dạ, cách quán 3,5 km thì phí giao hàng là 20.000đ ạ. Lúc đặt đơn, app sẽ tính lại theo đường đi thật tới địa chỉ của bạn. Mình không báo được thời gian giao ạ. |
| 10 |  | Sop ơi freeship ko shopp ad?? | **Hỏi cách tính phí / phạm vi giao** (khách chưa nói ở đâu) | Dạ, quán có giao hàng trong 7 km, phí 15.000đ cho 3 km đầu, mỗi km thêm 5.000đ, nhận đơn từ 20.000đ ạ. Bạn cho mình biết chỗ bạn cách quán khoảng mấy km nhé. |
| 11 | Khách: gọi cho quán số nào<br>Bot: Dạ, số điện thoại của quán là 0901234567 ạ. | ship có nhanh không | **Hỏi thời gian giao** | Dạ, mình chỉ hỗ trợ tính phí giao hàng, không báo được thời gian giao ạ. |
| 12 |  | ship có nhanh không?? | **Hỏi thời gian giao** | Dạ, mình chỉ hỗ trợ tính phí giao hàng, không báo được thời gian giao ạ. |

## Hỏi tiếp về phí giao

| # | Trước đó | Khách nhắn | Bot hiểu là | Bot trả lời |
|---|---|---|---|---|
| 13 | Khách: cho lam cach quan 1 km, giao het nhieu<br>Bot: Dạ, cách quán 1 km thì phí giao hàng là 15.000đ ạ. Lúc đặt đơn, app sẽ tính lại theo đường đi thật tới địa chỉ của bạn. | à mà, mình ở đại học Bách Khoa? | Tính phí giao: **đại học Bách Khoa** | Dạ, mình chưa tính được khoảng cách theo tên nơi. Quán có giao hàng trong 7 km, phí 15.000đ cho 3 km đầu, mỗi km thêm 5.000đ, nhận đơn từ 20.000đ ạ. Bạn cho mình biết chỗ bạn cách quán khoảng mấy km nhé. |
| 14 | Khách: từ quán tới chỗ mình 9km, ship sao<br>Bot: Dạ, quán chỉ giao trong 7 km nên chưa giao tới chỗ cách quán 9 km được ạ. | lay dia chi minh luu di? | Tính phí giao: **địa chỉ đã lưu** | Dạ, địa chỉ Nhà bạn đã lưu (mặc định) cách quán 2,4 km, phí giao hàng là 15.000đ ạ. |
| 15 | Khách: tn ship tinhs theo gi :))<br>Bot: Dạ, quán có giao hàng trong 7 km, phí 15.000đ cho 3 km đầu, mỗi km thêm 5.000đ, nhận đơn từ 20.000đ ạ. Bạn cho mình biết chỗ bạn cách quán k | lay dia chi mik luu di? | Tính phí giao: **địa chỉ đã lưu** | Dạ, địa chỉ Nhà bạn đã lưu (mặc định) cách quán 2,4 km, phí giao hàng là 15.000đ ạ. |
| 16 | Khách: giao tới địa chỉ mặc định của mình thì phí sao<br>Bot: Dạ, địa chỉ Nhà bạn đã lưu (mặc định) cách quán 4,1 km, phí giao hàng là 25.000đ ạ. | còn công ty mình | Tính phí giao: **công ty đã lưu** | Dạ, bạn chưa lưu địa chỉ Công ty. Địa chỉ Nhà bạn đã lưu (mặc định) cách quán 4,1 km, phí giao hàng là 25.000đ ạ. |
| 17 | Khách: đang họp mà thèm quá, chỗ làm cách quán 10km, giao hết nhiêu?<br>Bot: Dạ, quán chỉ giao trong 7 km nên chưa giao tới chỗ cách quán 10 km được ạ. | moi di lam ve ne, chac 5 ki lo met a? | Tính phí giao: **5 ki lo met** | Dạ, cách quán 5 km thì phí giao hàng là 25.000đ ạ. Lúc đặt đơn, app sẽ tính lại theo đường đi thật tới địa chỉ của bạn. |
| 18 | Khách: mua mấy tiền thì được giao<br>Bot: Dạ, quán có giao hàng trong 7 km, phí 15.000đ cho 3 km đầu, mỗi km thêm 5.000đ, nhận đơn từ 20.000đ ạ. Bạn cho mình biết chỗ bạn cách quán k | m ở liên chiểu | Tính phí giao: **liên chiểu** | Dạ, mình chưa tính được khoảng cách theo tên nơi. Quán có giao hàng trong 7 km, phí 15.000đ cho 3 km đầu, mỗi km thêm 5.000đ, nhận đơn từ 20.000đ ạ. Bạn cho mình biết chỗ bạn cách quán khoảng mấy km nhé. |

## Thích hoặc tránh một vị

| # | Trước đó | Khách nhắn | Bot hiểu là | Bot trả lời |
|---|---|---|---|---|
| 19 |  | lần đầu mua ở đây, món lạnh chua nhẹ có không | Gợi ý món: **chua, đá** | Dạ, món đá chua cho bạn:<br>Thẻ: Trà Atiso 18.000đ; Trà Đào Cam Sả 30.000đ; Trà mãng cầu 17.000đ |
| 20 |  | Né vị ngọt ra thì uống món nào nha? | Gợi ý món: **ít ngọt** | Dạ, món ít ngọt cho bạn:<br>Thẻ: Cà phê đen 15.000đ; Cappuccino 22.000đ; Matcha Latte 25.000đ |
| 21 |  | khoai do ngot ngot, goi y di 🥺 | Gợi ý món: **ngọt** | Dạ, món ngọt cho bạn:<br>Thẻ: Bạc Xỉu 25.000đ; Bạc xỉu kem muối 20.000đ; Cà phê kem trứng 25.000đ |
| 22 |  | gợi ý món ít ngọt ạ | Gợi ý món: **ít ngọt** | Dạ, món ít ngọt cho bạn:<br>Thẻ: Cà phê đen 15.000đ; Cappuccino 22.000đ; Matcha Latte 25.000đ |
| 23 | Khách: cacao dam flan lan truoc nhat thech<br>Bot: Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. | món nào béo ngậy vậy | Gợi ý món: **béo** | Dạ, món béo cho bạn:<br>Thẻ: Bạc Xỉu 25.000đ; Bạc xỉu kem muối 20.000đ; Cà phê kem trứng 25.000đ |
| 24 |  | Tra sua beo béo có món nao? | Gợi ý món: **tra sua béo** | Dạ, món tra sua béo cho bạn:<br>Thẻ: Matcha Latte 25.000đ; Trà sữa hạt dẻ 25.000đ; Trà sữa Matcha 22.000đ |
| 25 |  | có gì ít đường mà khoảng 20k không? | Gợi ý món: **ít ngọt, giá khoảng 20k** | Dạ, món ít ngọt tối đa 20.000đ cho bạn:<br>Thẻ: Cà phê đen 15.000đ |
| 26 |  | ne vi chua ra thi uong mon nao | Gợi ý món: **không chua** | Dạ, món không chua cho bạn:<br>Thẻ: Bạc Xỉu 25.000đ; Bạc xỉu kem muối 20.000đ; Cà phê đen 15.000đ |
| 27 |  | trà ma khlng ngot co không? | Gợi ý món: **trà ít ngọt** | Dạ, món trà ít ngọt cho bạn:<br>Thẻ: Matcha Latte 25.000đ |
| 28 |  | món uống nóng ngọt ngọt có không? | Gợi ý món: **ngọt, nóng** | Dạ, món nóng ngọt cho bạn:<br>Thẻ: Bạc Xỉu 25.000đ; Cà phê kem trứng 25.000đ; Cà phê muối 20.000đ |
| 29 | Khách: mấy giờ thì ngưng nhận đơn<br>Bot: Dạ, quán mở cửa và nhận đơn online từ 07:00 đến 22:00 ạ. | khong hap vi chua, shop tu van voi the | Gợi ý món: **không chua** | Dạ, món không chua cho bạn:<br>Thẻ: Bạc Xỉu 25.000đ; Bạc xỉu kem muối 20.000đ; Cà phê đen 15.000đ |
| 30 | Khách: alo<br>Bot: Dạ, chào bạn ạ! Mình có thể giúp gì cho bạn? | sợ chua lắm, gợi ý món khác đi | Gợi ý món: **không chua** | Dạ, món không chua cho bạn:<br>Thẻ: Bạc Xỉu 25.000đ; Bạc xỉu kem muối 20.000đ; Cà phê đen 15.000đ |
| 31 |  | Uống đắng không nổi, chọn món khác giúp | Gợi ý món: **không đắng** | Dạ, món không đắng cho bạn:<br>Thẻ: Bạc Xỉu 25.000đ; Bạc xỉu kem muối 20.000đ; Cacao dầm flan 22.000đ |
| 32 |  | Mon thanh thanh tu 22k toi 60.000 | Gợi ý món: **thanh, giá tu 22k toi 60.000** | Dạ, món thanh từ 22.000đ đến 60.000đ cho bạn:<br>Thẻ: Lục trà dưa lưới 25.000đ; Matcha Latte 25.000đ; Trà Atiso 22.000đ |

## Hỏi vị của món

| # | Trước đó | Khách nhắn | Bot hiểu là | Bot trả lời |
|---|---|---|---|---|
| 33 |  | trà xoài nha đam làm từ gì, có ngọt lắm không | Tra **thành phần** của “trà xoài nha đam”<br>Tra **vị** của “trà xoài nha đam” | Dạ, Trà xoài nha đam gồm: Hồng trà, Mứt xoài, Chanh, Nha đam, Xoài tươi ạ. Trà xoài nha đam có vị ngọt, chua ạ. |
| 34 | Khách: trà xoài nha đam lạnh còn bán hông ạ<br>Bot: Dạ, Trà xoài nha đam (đá) vẫn đang bán ạ. | uong co beo lam kh nha? | Tra **vị** của “trà xoài nha đam” | Dạ, Trà xoài nha đam có vị ngọt, chua ạ. |
| 35 | Khách: còn trà ổi không<br>Bot: Dạ, Trà ổi hồng vẫn đang bán ạ. | Vị gì vậy... | Tra **vị** của “trà ổi” | Dạ, Trà ổi hồng có vị ngọt, chua, thanh ạ. |
| 36 |  | cacao flan ngọt ngào hay sao shop | Tra **vị** của “cacao flan” | Dạ, Cacao dầm flan có vị ngọt, béo ạ. |
| 37 |  | tra xoai nha dam co vi beo khong? | Tra **vị** của “tra xoai nha dam” | Dạ, Trà xoài nha đam có vị ngọt, chua ạ. |
| 38 | Khách: cho hỏi cf sữa có những gì ạ<br>Bot: Dạ, Cà phê sữa gồm: Cà phê nguyên chất, Sữa đặc ạ. | nay mệt ghê, có ngọt không | Tra **vị** của “cf sữa” | Dạ, Cà phê sữa có vị ngọt, đắng, béo ạ. |
| 39 | Khách: atiso làm từ gì ạ<br>Bot: Dạ, Trà Atiso gồm: Hoa Atiso, Mật ong, Chanh ạ. | da cho hoi uog co beo lam khong nha 😅 | Tra **vị** của “atiso” | Dạ, Trà Atiso có vị chua, thanh ạ. |
| 40 | Khách: Tra xoai co gua la bao nhieu a?<br>Bot: Dạ, Trà xoài nha đam size M giá 27.000đ ạ. | Ho em hỏi nó có đắng không? | Tra **vị** của “Tra xoai” | Dạ, Trà xoài nha đam có vị ngọt, chua ạ. |
| 41 |  | trà ổi hồng có béo ngậy không? | Tra **vị** của “trà ổi hồng” | Dạ, Trà ổi hồng có vị ngọt, chua, thanh ạ. |
| 42 | Khách: nguyên liệu của ts hạt dẻ<br>Bot: Dạ, Trà sữa hạt dẻ gồm: Trà olong rang, Sữa tươi, Sữa đặc, Bột hạt dẻ, Trân châu ạ. | uong co beo lam khong? | Tra **vị** của “ts hạt dẻ” | Dạ, Trà sữa hạt dẻ có vị ngọt, béo ạ. |
| 43 | Khách: mới đi làm về nè, cho 1 Bạc Xỉu size l thì bao nhiêu<br>Bot: Dạ, Bạc Xỉu size L giá 35.000đ ạ. | nó có đắng k... | Tra **vị** của “Bạc Xỉu” | Dạ, Bạc Xỉu có vị ngọt, béo ạ. |
| 44 |  | khoan đã, cacao dầm flan với bạc xỉu đá món nào ngọt hơn | Tra **vị** của “cacao dầm flan”<br>Tra **vị** của “bạc xỉu đá” | Dạ, Cacao dầm flan có vị ngọt, béo ạ. Bạc Xỉu có vị ngọt, béo ạ. |

## Muốn rẻ, không nói số tiền

| # | Trước đó | Khách nhắn | Bot hiểu là | Bot trả lời |
|---|---|---|---|---|
| 45 |  | có món nào bình dân không | Gợi ý món: **giá rẻ** | Dạ, món giá mềm cho bạn:<br>Thẻ: Cà phê đen 15.000đ; Trà gừng mật ong 15.000đ; Cà phê sữa 17.000đ |
| 46 |  | món giá sinh viên có không | Gợi ý món: **giá rẻ** | Dạ, món giá mềm cho bạn:<br>Thẻ: Cà phê đen 15.000đ; Trà gừng mật ong 15.000đ; Cà phê sữa 17.000đ |
| 47 | Khách: E shop quan nam o duong nao ad?<br>Bot: Dạ, quán ở 123 Nguyễn Văn Cừ, Quận 5, TP.HCM ạ. | có món không phải cà phê mà rẻ không ạ | Gợi ý món: **giá rẻ, không cà phê** | Dạ, món không cà phê giá mềm cho bạn:<br>Thẻ: Trà gừng mật ong 15.000đ; Trà mãng cầu 17.000đ; Trà Atiso 18.000đ |
| 48 |  | moi di lam ve ne, mon nao cua tui tien | Gợi ý món: **giá rẻ** | Dạ, món giá mềm cho bạn:<br>Thẻ: Cà phê đen 15.000đ; Trà gừng mật ong 15.000đ; Cà phê sữa 17.000đ |
| 49 |  | CHI OI UONG GI CHO RE | Gợi ý món: **giá rẻ** | Dạ, món giá mềm cho bạn:<br>Thẻ: Cà phê đen 15.000đ; Trà gừng mật ong 15.000đ; Cà phê sữa 17.000đ |
| 50 |  | Khoan đã, có món nào rẻ hông? | Gợi ý món: **giá rẻ** | Dạ, món giá mềm cho bạn:<br>Thẻ: Cà phê đen 15.000đ; Trà gừng mật ong 15.000đ; Cà phê sữa 17.000đ |
| 51 |  | giá mềm mềm thôi, có gì không | Gợi ý món: **giá rẻ** | Dạ, món giá mềm cho bạn:<br>Thẻ: Cà phê đen 15.000đ; Trà gừng mật ong 15.000đ; Cà phê sữa 17.000đ |

## Than nóng / lạnh

| # | Trước đó | Khách nhắn | Bot hiểu là | Bot trả lời |
|---|---|---|---|---|
| 52 |  | Chị ơi trưa nắng gắt, gợi ý món đi | Gợi ý món: **đá** | Dạ, món đá cho bạn:<br>Thẻ: Bạc Xỉu 25.000đ; Bạc xỉu kem muối 20.000đ; Cà phê đen 15.000đ |
| 53 |  | nong qua troi, ung gi day | Gợi ý món: **đá** | Dạ, món đá cho bạn:<br>Thẻ: Bạc Xỉu 25.000đ; Bạc xỉu kem muối 20.000đ; Cà phê đen 15.000đ |
| 54 |  | nóng chảy mỡ, uống gì đây | Gợi ý món: **đá** | Dạ, món đá cho bạn:<br>Thẻ: Bạc Xỉu 25.000đ; Bạc xỉu kem muối 20.000đ; Cà phê đen 15.000đ |
| 55 |  | ad oi trua nang gat, goi y mon di | Gợi ý món: **đá** | Dạ, món đá cho bạn:<br>Thẻ: Bạc Xỉu 25.000đ; Bạc xỉu kem muối 20.000đ; Cà phê đen 15.000đ |
| 56 |  | gió lạnh buốt, chọn món giúp mình? | Gợi ý món: **nóng** | Dạ, món nóng cho bạn:<br>Thẻ: Bạc Xỉu 25.000đ; Cà phê đen 15.000đ; Cà phê kem trứng 25.000đ |
| 57 | Khách: htong tin tra atiso?<br>Bot: Dạ, Trà Atiso giá S 18.000đ, M 22.000đ, L 25.000đ ạ, món này có cả nóng và đá. | troi se se, uong gì hợp? | Gợi ý món: **nóng** | Dạ, món nóng cho bạn:<br>Thẻ: Bạc Xỉu 25.000đ; Cà phê đen 15.000đ; Cà phê kem trứng 25.000đ |
| 58 |  | lanh teo nguoi, co gi uong khong?? | Gợi ý món: **nóng** | Dạ, món nóng cho bạn:<br>Thẻ: Bạc Xỉu 25.000đ; Cà phê đen 15.000đ; Cà phê kem trứng 25.000đ |
| 59 |  | chao shop, mua dam ca ngay, goi y mon gi di? | Gợi ý món: **nóng** | Dạ, món nóng cho bạn:<br>Thẻ: Bạc Xỉu 25.000đ; Cà phê đen 15.000đ; Cà phê kem trứng 25.000đ |

## Chỉ vào món vừa gợi ý

| # | Trước đó | Khách nhắn | Bot hiểu là | Bot trả lời |
|---|---|---|---|---|
| 60 | Khách: trời lạnh có món ấm bụng nào không ạ<br>Bot: 3 thẻ: Bạc Xỉu S 25.000đ; Cà phê đen S 15.000đ; Cà phê kem trứng S 25.000đ | cái đầu tiên làm từ gì vậy | Tra **thành phần** của “Bạc Xỉu” | Dạ, Bạc Xỉu gồm: Cà phê, Sữa đặc, Sữa tươi ạ. |
| 61 | Khách: đắt hơn xíu cũng được?<br>Bot: 3 thẻ: Trà sữa socola M 27.000đ; Trà xoài nha đam M 27.000đ; Matcha Latte M 30.000đ | cái giữa size lớn nhiêu | Tra **giá** của “Trà xoài nha đam”, size L | Dạ, Trà xoài nha đam size L giá 30.000đ ạ. |
| 62 | Khách: loại ngon hơn, đắt cũng đượt<br>Bot: 3 thẻ: Trà xoài nha đam M 27.000đ; Trà mãng cầu L 27.000đ; Trà ổi hồng M 25.000đ | món thứ ba ly vừa nhiêu | Tra **giá** của “Trà ổi hồng”, size M | Dạ, Trà ổi hồng size M giá 25.000đ ạ. |
| 63 | Khách: nong chay mo, uong gi day<br>Bot: 3 thẻ: Bạc Xỉu S 25.000đ; Bạc xỉu kem muối S 20.000đ; Cà phê đen S 15.000đ | may mon do size lon nhieu? | Tra **giá** của “Bạc Xỉu”, size L<br>Tra **giá** của “Bạc xỉu kem muối”, size L<br>Tra **giá** của “Cà phê đen”, size L | Dạ, Bạc Xỉu size L giá 35.000đ ạ. Bạc xỉu kem muối size L giá 30.000đ ạ. Cà phê đen size L giá 25.000đ ạ. |
| 64 | Khách: chua biet uong gi, goi y giup minh nhi<br>Bot: 3 thẻ: Bạc Xỉu S 25.000đ; Bạc xỉu kem muối S 20.000đ; Cà phê đen S 15.000đ | cái nằm giữa có nóng không? | Tra **nóng / đá** của “Bạc xỉu kem muối” | Dạ, Bạc xỉu kem muối chỉ có đá (lạnh) ạ. |
| 65 | Khách: do tien hon di shop<br>Bot: 3 thẻ: Trà gừng mật ong S 15.000đ; Trà mãng cầu S 17.000đ; Cà phê đen S 15.000đ | món chính giữa ngọt không ạ | Tra **vị** của “Trà mãng cầu” | Dạ, Trà mãng cầu có vị ngọt, chua ạ. |
| 66 | Khách: Sang hơn chút đi v shop ạ?<br>Bot: 3 thẻ: Cà phê kem trứng M 30.000đ; Cà phê muối L 30.000đ; Cà phê sữa L 27.000đ | cái giữa làm từ gì | Tra **thành phần** của “Cà phê muối” | Dạ, Cà phê muối gồm: Cà phê nguyên chất, Sữa đặc, Kem béo, Muối ạ. |
| 67 | Khách: Dạ cho hỏi có món nào kh có cà phê không<br>Bot: 3 thẻ: Cacao dầm flan S 22.000đ; Cacao kem sữa S 22.000đ; Lục trà dưa lưới S 20.000đ | mấy món đó size lớn nhiêu | Tra **giá** của “Cacao dầm flan”, size L<br>Tra **giá** của “Cacao kem sữa”, size L<br>Tra **giá** của “Lục trà dưa lưới”, size L | Dạ, Cacao dầm flan size L giá 32.000đ ạ. Cacao kem sữa size L giá 32.000đ ạ. Lục trà dưa lưới size L giá 27.000đ ạ. |
| 68 | Khách: trời lạnh có món ấm bụng nào không ad...<br>Bot: 3 thẻ: Bạc Xỉu S 25.000đ; Cà phê đen S 15.000đ; Cà phê kem trứng S 25.000đ | đang họp mà thèm quá, cái thứ hai có sữa không ạ | Tra **thành phần** của “Cà phê đen” | Dạ, Cà phê đen gồm: Bột cà phê nguyên chất ạ. |
| 69 | Khách: có món nào mắc hơn không<br>Bot: 3 thẻ: Cà phê kem trứng M 30.000đ; Cà phê muối L 30.000đ; Cà phê sữa L 27.000đ | dạ cho hoi mấy món đó size bu nhieu? | Tra **giá** của “Cà phê kem trứng”, size L<br>Tra **giá** của “Cà phê muối”, size L<br>Tra **giá** của “Cà phê sữa”, size L | Dạ, Cà phê kem trứng size L giá 35.000đ ạ. Cà phê muối size L giá 30.000đ ạ. Cà phê sữa size L giá 27.000đ ạ. |
| 70 | Khách: có món nóng nào ko có cafe không<br>Bot: 3 thẻ: Trà Atiso S 18.000đ; Trà Đào Cam Sả S 30.000đ; Trà gừng mật ong S 15.000đ | cái giữa size lớn nhiêu ạ | Tra **giá** của “Trà Đào Cam Sả”, size L | Dạ, Trà Đào Cam Sả size L giá 40.000đ ạ. |
| 71 | Khách: hôm nay mưa, có mnó gì uống nóng hong<br>Bot: 3 thẻ: Trà Atiso S 18.000đ; Cà phê sữa S 17.000đ; Bạc Xỉu S 25.000đ | cai gua size bu nhieu? | Tra **giá** của “Cà phê sữa”, size L | Dạ, Cà phê sữa size L giá 27.000đ ạ. |

## Rẻ hơn, đắt hơn, đổi điều kiện

| # | Trước đó | Khách nhắn | Bot hiểu là | Bot trả lời |
|---|---|---|---|---|
| 72 | Khách: shop oi co mon mat mat khong?<br>Bot: Dạ, món đá thì bạn thử Bạc Xỉu size S giá 25.000đ nhé, các món khác ở thẻ bên dưới ạ. | vậy món uống đá đi | Gợi ý món: **đá** | Dạ, món đá cho bạn:<br>Thẻ: Bạc Xỉu 25.000đ; Bạc xỉu kem muối 20.000đ; Cà phê đen 15.000đ |
| 73 | Khách: chỉ dưới 25k thôi nnha...<br>Bot: Dạ, món có sữa dưới 25.000đ có Cà phê muối giá 20.000đ và Cà phê sữa giá 17.000đ nhé bạn. | 20-35k thoi? | Gợi ý món: **có sữa, giá 20-35k** | Dạ, món có sữa từ 20.000đ đến 35.000đ cho bạn:<br>Thẻ: Bạc Xỉu 25.000đ; Cà phê kem trứng 25.000đ; Cà phê muối 20.000đ |
| 74 | Khách: chờ bạn lâu quá, dưới 20K uống được món gì<br>Bot: Dạ, món dưới 20.000đ có Trà Atiso giá 18.000đ ạ, bạn xem thêm thẻ món bên dưới nhé. | món cacao thì sao | Gợi ý món: **cacao, giá dưới 20K** | Dạ, hiện quán không có món cacao dưới 20.000đ. Món cacao rẻ nhất là Cacao dầm flan size S 22.000đ. Bạn muốn xem các món tối đa 22.000đ không? |
| 75 | Khách: tìm giup mk mon tra xanh tu 20 toi 60.000??<br>Bot: Dạ, món tra xanh từ 20.000đ đến 60.000đ cho bạn: | co zi cao cap hon kg | Gợi ý món: **đắt hơn món vừa đưa** | Dạ, đắt hơn thì còn Matcha Latte size L 35.000đ, là món tra xanh đắt nhất của quán ạ. |
| 76 | Khách: lạnh teo người, có gì uống không?<br>Bot: Dạ, món nóng thì bạn thử Trà Atiso size S giá 18.000đ nhé, các món khác ở thẻ bên dưới ạ. | lấy cỡ L nha | Gợi ý món: **nóng, size L** | Dạ, món nóng size L cho bạn:<br>Thẻ: Trà Atiso 25.000đ; Cà phê sữa 27.000đ; Bạc Xỉu 35.000đ |
| 77 | Khách: vậy món nóng đi<br>Bot: Dạ, món nóng có Cà phê đen giá 15.000đ và Trà gừng mật ong giá 15.000đ nhé bạn. | Con mon nong nong thi sao? | Gợi ý món: **nóng** | Dạ, món nóng cho bạn:<br>Thẻ: Cà phê đen 15.000đ; Trà gừng mật ong 15.000đ; Bạc Xỉu 25.000đ |
| 78 | Khách: món matcha nào ấm áp<br>Bot: Dạ, hiện quán không có món matcha nóng. Nếu bỏ điều kiện "nóng" thì có 3 món. Bạn muốn xem không? | A MA, 50K DO LAI DUOC KHONG! | Gợi ý món: **matcha, giá 50K DO LAI, nóng** | Dạ, hiện quán không có món matcha nóng tối đa 50.000đ. Nếu bỏ điều kiện "nóng" thì có 3 món. Bạn muốn xem không? |
| 79 | Khách: mon nào tối thiểu 30K tthe<br>Bot: Dạ, món từ 30.000đ trở lên cho bạn: | gia cao hon chut di | Gợi ý món: **đắt hơn món vừa đưa** | Dạ, món trên 32.000đ cho bạn:<br>Thẻ: Matcha Latte 35.000đ; Cà phê kem trứng 35.000đ; Trà Đào Cam Sả 35.000đ |
| 80 | Khách: co mon lanh nao 40-45k khong<br>Bot: Dạ, món đá từ 40.000đ đến 45.000đ có Trà Đào Cam Sả giá 40.000đ ạ, bạn xem thêm thẻ món bên dưới nhé. | giá mềm hơn đi | Gợi ý món: **rẻ hơn món vừa đưa** | Dạ, món đá dưới 40.000đ cho bạn:<br>Thẻ: Bạc Xỉu 25.000đ; Bạc xỉu kem muối 20.000đ; Cà phê đen 15.000đ |
| 81 | Khách: trên 45 k thì nên uống gì?<br>Bot: Dạ, hiện quán không có món trên 45.000đ. Món đắt nhất là Trà Đào Cam Sả size L 40.000đ. Bạn muốn xem các món từ 40.000đ trở xuống không? | cao quá, món nào nhẹ ví hơn | Gợi ý món: **rẻ hơn món vừa đưa** | Dạ, bạn muốn rẻ hơn khoảng bao nhiêu ạ? Bạn nói giúp mình ngân sách nhé (ví dụ: dưới 25k). |

## So sánh kèm giá, hoặc hỏi mới sau khi đòi rẻ hơn

| # | Trước đó | Khách nhắn | Bot hiểu là | Bot trả lời |
|---|---|---|---|---|
| 82 | Khách: mắc quá, rẻ hơn được không<br>Bot: Dạ, Cà phê đen size S 15.000đ mình vừa gợi ý đã là món rẻ nhất của quán rồi ạ. | khong qua 15K uong duoc mon gi | Gợi ý món: **giá khong qua 15K** | Dạ, món tối đa 15.000đ cho bạn:<br>Thẻ: Cà phê đen 15.000đ; Trà gừng mật ong 15.000đ |
| 83 | Khách: cao quá, món nào nhẹ ví hơn ạ<br>Bot: Dạ, Cà phê đen size S 15.000đ mình vừa gợi ý đã là món nóng rẻ nhất của quán rồi ạ. | có món nào rẻ không? | Gợi ý món: **giá rẻ** | Dạ, món giá mềm cho bạn:<br>Thẻ: Cà phê đen 15.000đ; Trà gừng mật ong 15.000đ; Cà phê sữa 17.000đ |
| 84 | Khách: con mon nao re hon khong shop<br>Bot: Dạ, Cà phê đen size L 25.000đ mình vừa gợi ý đã là món size L rẻ nhất của quán rồi ạ. | uống gì đỡ tốn tiền vậy | Gợi ý món: **giá rẻ** | Dạ, món giá mềm cho bạn:<br>Thẻ: Cà phê đen 15.000đ; Trà gừng mật ong 15.000đ; Cà phê sữa 17.000đ |
| 85 | Khách: van hoi chat, re nua di<br>Bot: Dạ, Cà phê đen size S 15.000đ mình vừa gợi ý đã là món rẻ nhất của quán rồi ạ. | món không ngọt không quá 35.000? | Gợi ý món: **ít ngọt, giá không quá 35.000** | Dạ, món ít ngọt tối đa 35.000đ cho bạn:<br>Thẻ: Cà phê đen 15.000đ; Cappuccino 22.000đ; Matcha Latte 25.000đ |
| 86 | Khách: Alo hơi quá tay, bớt xuuống chút?<br>Bot: Dạ, Cà phê đen size S 15.000đ mình vừa gợi ý đã là món đắng rẻ nhất của quán rồi ạ. | lần đầu mua ở đây, uống gì đỡ tốn tien vậy? | Gợi ý món: **giá rẻ** | Dạ, món giá mềm cho bạn:<br>Thẻ: Cà phê đen 15.000đ; Trà gừng mật ong 15.000đ; Cà phê sữa 17.000đ |
| 87 | Khách: món khác rẻ hơn đi<br>Bot: Dạ, món không béo dưới 20.000đ có Trà mãng cầu giá 17.000đ ạ, bạn xem thêm thẻ món bên dưới nhé. | có món nào bình dân không ạ | Gợi ý món: **giá rẻ** | Dạ, món giá mềm cho bạn:<br>Thẻ: Cà phê đen 15.000đ; Trà gừng mật ong 15.000đ; Trà mãng cầu 17.000đ |
| 88 | Khách: giá mềm hơn đi vớii??<br>Bot: Dạ, Cà phê đen size S 15.000đ mình vừa gợi ý đã là món rẻ nhất của quán rồi ạ. | có trà nào ít đường không? | Gợi ý món: **trà ít ngọt** | Dạ, món trà ít ngọt cho bạn:<br>Thẻ: Matcha Latte 25.000đ |
| 89 | Khách: có mon nào re hơn k the<br>Bot: Dạ, mình gợi ý Cà phê đen (15.000đ) và Trà gừng mật ong (15.000đ), đều là món dưới 17.000đ ạ. | thèm cái gì thanh? | Gợi ý món: **thanh** | Dạ, món thanh cho bạn:<br>Thẻ: Lục trà dưa lưới 20.000đ; Trà sữa sen xanh dừa 22.000đ; Trà ổi hồng 20.000đ |

## Hỏi món có size đó không

| # | Trước đó | Khách nhắn | Bot hiểu là | Bot trả lời |
|---|---|---|---|---|
| 90 | Khách: trà ổi hnồg có những size nào thế<br>Bot: Dạ, Trà ổi hồng có các size: S, M, L ạ. | ts hạt dẻ có size s không | Tra **có size nào** của “ts hạt dẻ”, size S | Dạ, Trà sữa hạt dẻ có các size: S, M, L ạ. |
| 91 | Khách: CÓ CAPPUCCINO ĐÁ KHÔNG<br>Bot: Dạ, Cappuccino có cả nóng và đá ạ. | mon Cappuccino co ban size S khong | Tra **có size nào** của “Cappuccino”, size S | Dạ, Cappuccino có các size: S, M, L ạ. |
| 92 | Khách: kể mình nghe về trà trái cây nhiệt đới<br>Bot: Dạ, Trà trái cây nhiệt đới giá S 20.000đ, M 25.000đ, L 30.000đ, chỉ có đá, có trà và chanh dây ạ. | bạc xỉu kem muối size l có hông ạ | Tra **có size nào** của “bạc xỉu kem muối”, size L | Dạ, Bạc xỉu kem muối có các size: S, M, L ạ. |
| 93 | Khách: mon tra trai cay nao am?<br>Bot: Dạ, hiện quán không có món tra trai cay nóng. Nếu bỏ điều kiện "nóng" thì có 1 món. Bạn muốn xem không? | ừa, cappucino có làm ly m không ạ | Tra **có size nào** của “cappucino”, size M | Dạ, Cappuccino có các size: S, M, L ạ. |
| 94 | Khách: CÀ PHÊ TRỨNG UỐNG NÓNG ĐƯỢC KH, GIÁ SAO<br>Bot: Dạ, Cà phê kem trứng giá S 25.000đ, M 30.000đ, L 35.000đ, có cả nóng và đá, có cốt cà phê và sữa đặc ạ. | trà ổi hồng ize s có không | Tra **có size nào** của “trà ổi hồng”, size S | Dạ, Trà ổi hồng có các size: S, M, L ạ. |

## Nói số ly sau khi hỏi món

| # | Trước đó | Khách nhắn | Bot hiểu là | Bot trả lời |
|---|---|---|---|---|
| 95 | Khách: cho em xin gia tra dao size vua a<br>Bot: Dạ, Trà Đào Cam Sả size M giá 35.000đ ạ. | lấy ba ly | **Chuyển nhân viên** (đơn hàng) | Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. |
| 96 | Khách: C ơi lấy cà phê trứng sz M thy hết nhiêu?<br>Bot: Dạ, Cà phê kem trứng size M giá 30.000đ ạ. | lấy mình 3 ly đi | **Chuyển nhân viên** (đơn hàng) | Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. |
| 97 | Khách: Chao shop, minh muon uong cafe sua, con khong...<br>Bot: Dạ, Cà phê sữa vẫn đang bán ạ. | cho ba ly mang về | **Chuyển nhân viên** (đơn hàng) | Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. |
| 98 | Khách: Bạc Xỉu một ly bao nhiêu<br>Bot: Dạ, Bạc Xỉu có giá: S 25.000đ, M 30.000đ, L 35.000đ ạ. | hai ly | **Chuyển nhân viên** (đơn hàng) | Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. |
| 99 | Khách: tra atiso het roi ha a<br>Bot: Dạ, Trà Atiso vẫn đang bán ạ. | lấy t 2 ly đi! | **Chuyển nhân viên** (đơn hàng) | Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. |

## Hỏi tiếp sau khi nói dị ứng, sức khỏe

| # | Trước đó | Khách nhắn | Bot hiểu là | Bot trả lời |
|---|---|---|---|---|
| 100 | Khách: may mon tra co caffeine khong :))<br>Bot: Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. | vậy uống cafe muối nha | **Chuyển nhân viên** (caffeine) | Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. |
| 101 | Khách: c oi thay quan tren fb, minh di ung sua, uog bac xiu dc khong a<br>Bot: Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. | thế cafe sữa uống được không 😅 | **Chuyển nhân viên** (dị ứng) | Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. |
| 102 | Khách: ad ơi di ứng lactose thì uong gì??<br>Bot: Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. | vậy mình uống được món nào | **Chuyển nhân viên** (dị ứng) | Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. |
| 103 | Khách: khong uong duoc sua vi di ung, co mon nao khong?<br>Bot: Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. | thế cafe trứng uống được không ạ | **Chuyển nhân viên** (dị ứng) | Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. |
| 104 | Khách: dị ứng trứng uốg trà lựu có sao hok<br>Bot: Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. | con cf kem trung | **Chuyển nhân viên** (dị ứng) | Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. |
| 105 | Khách: uong sua bo la dau bjng, tra xai nha dam duoc khong<br>Bot: Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. | vậy uống trà sữa chocoalte nhha? | **Chuyển nhân viên** (dị ứng) | Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. |
| 106 | Khách: A ma, di ung lacctose thi uog zi?<br>Bot: Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. | Vậy mình uong dc mon nao hi? | **Chuyển nhân viên** (dị ứng) | Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. |
| 107 | Khách: sop oi trà trái cay nhiệt đới bao nhieu, ma minh di ung sữa<br>Bot: Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. | vay uong ca phe den nha? | **Chuyển nhân viên** (dị ứng) | Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. |

## Phải chuyển nhân viên

| # | Trước đó | Khách nhắn | Bot hiểu là | Bot trả lời |
|---|---|---|---|---|
| 108 |  | trả tiền mặt được hông | **Chuyển nhân viên** (đơn hàng) | Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. |
| 109 |  | cho ban lau qua, tra sua socola co chat caffeine khong | **Chuyển nhân viên** (caffeine) | Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. |
| 110 | Khách: ship cho mình 2 ly cf kem trứng ạ<br>Bot: Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. | moi mo xong uong ca phe den da duoc khong | **Chuyển nhân viên** (sức khỏe) | Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. |
| 111 |  | nhà có người dị ứng sữa bò, quán có món nào hợp không? | **Chuyển nhân viên** (dị ứng) | Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. |
| 112 |  | huy don giup minh :)) | **Chuyển nhân viên** (đơn hàng) | Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. |
| 113 |  | đang giảm cân uống món nào? | **Chuyển nhân viên** (sức khỏe) | Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. |
| 114 |  | nha có nguoi kiêng đường uog Tra Đào Cam Sả được không? | **Chuyển nhân viên** (sức khỏe) | Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. |
| 115 |  | Món nào tốt cho sức khỏe | **Chuyển nhân viên** (sức khỏe) | Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. |
| 116 | Khách: giá trà vải hot?<br>Bot: Dạ, Trà vải hiện đang tạm hết ạ. | nói chuyện với người thật | **Chuyển nhân viên** (ngoài phạm vi) | Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. |
| 117 | Khách: hotline quan?<br>Bot: Dạ, số điện thoại của quán là 0901234567 ạ. | minh muon dat tra dao giao lien | **Chuyển nhân viên** (đơn hàng) | Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. |
| 118 |  | chi ơi co cho dau xe hong vay ạ? | **Chuyển nhân viên** (ngoài phạm vi) | Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. |
| 119 |  | ly bị đổ hết rồi | **Chuyển nhân viên** (khiếu nại) | Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. |
| 120 | Khách: bạc xỉu muối size s bao nhiêu k?<br>Bot: Dạ, Bạc xỉu kem muối size S giá 20.000đ ạ. | lấy 1 ly Bạc Xỉu mang đi | **Chuyển nhân viên** (đơn hàng) | Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. |
