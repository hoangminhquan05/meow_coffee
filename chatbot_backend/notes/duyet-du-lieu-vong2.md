# Mẫu dữ liệu vòng 2 để duyệt

Lấy ngẫu nhiên từ `dataset/v6/train.jsonl`. Câu cố ý gõ sai, không dấu. Chỉ cần xem cột cuối: **bot hiểu như vậy có đúng không?**
Thấy câu sai thì báo số thứ tự.

## Hỏi phí giao

| # | Trước đó | Khách nhắn | Bot phải làm |
|---|---|---|---|
| 1 |  | Chỗ làm cách quán 9km hơn, giao hết nhiêu | Tính phí giao: **9km hơn** |
| 2 |  | tiền vận chuyển tính sao | Tính phí giao: **hỏi chung** |
| 3 |  | ship 7 cây số bao nhiêu tiền? | Tính phí giao: **7 cây số** |
| 4 |  | tu qján toi chỗ mik 4 km, ship sao nha... | Tính phí giao: **4 km** |
| 5 |  | bao lau thi giao toi | Tính phí giao: **hỏi chung** |
| 6 |  | mới đi làm về nè, mang tới đường Lê Lợi được không | Tính phí giao: **đường Lê Lợi** |
| 7 |  | Tien ship tinh theo chi | Tính phí giao: **hỏi chung** |
| 8 |  | ship tới công ty mình nhiêu | Tính phí giao: **công ty đã lưu** |
| 9 |  | Sop ơi ship 3 cây rưỡi mất bao lâu, nhiu tiềng?? | Tính phí giao: **3 cây rưỡi** |
| 10 |  | Sop ơi freeship ko shopp ad?? | Tính phí giao: **hỏi chung** |
| 11 | Khách: gọi cho quán số nào<br>Bot: Dạ, số điện thoại của quán là 0901234567 ạ. | ship có nhanh không | Tính phí giao: **hỏi chung** |
| 12 |  | ship có nhanh không?? | Tính phí giao: **hỏi chung** |

## Hỏi tiếp về phí giao

| # | Trước đó | Khách nhắn | Bot phải làm |
|---|---|---|---|
| 13 | Khách: cho lam cach quan 1 km, giao het nhieu<br>Bot: Dạ, cách quán 1 km thì phí giao hàng là 15.000đ ạ. Lúc đặt đơn, app sẽ tính lại theo đường đi thật tới địa chỉ của bạn. | à mà, mình ở đại học Bách Khoa? | Tính phí giao: **đại học Bách Khoa** |
| 14 | Khách: từ quán tới chỗ mình 9km, ship sao<br>Bot: Dạ, quán chỉ giao trong 7 km nên chưa giao tới chỗ cách quán 9 km được ạ. | lay dia chi minh luu di? | Tính phí giao: **địa chỉ đã lưu** |
| 15 | Khách: tn ship tinhs theo gi :))<br>Bot: Dạ, quán có giao hàng trong 7 km, phí 15.000đ cho 3 km đầu, mỗi km thêm 5.000đ, nhận đơn từ 20.000đ ạ. Bạn cho mình biết chỗ bạn cách quán k | lay dia chi mik luu di? | Tính phí giao: **địa chỉ đã lưu** |
| 16 | Khách: giao tới địa chỉ mặc định của mình thì phí sao<br>Bot: Dạ, địa chỉ Nhà bạn đã lưu (mặc định) cách quán 4,1 km, phí giao hàng là 25.000đ ạ. | còn công ty mình | Tính phí giao: **công ty đã lưu** |
| 17 | Khách: đang họp mà thèm quá, chỗ làm cách quán 10km, giao hết nhiêu?<br>Bot: Dạ, quán chỉ giao trong 7 km nên chưa giao tới chỗ cách quán 10 km được ạ. | moi di lam ve ne, chac 5 ki lo met a? | Tính phí giao: **5 ki lo met** |
| 18 | Khách: mua mấy tiền thì được giao<br>Bot: Dạ, quán có giao hàng trong 7 km, phí 15.000đ cho 3 km đầu, mỗi km thêm 5.000đ, nhận đơn từ 20.000đ ạ. Bạn cho mình biết chỗ bạn cách quán k | m ở liên chiểu | Tính phí giao: **liên chiểu** |

## Thích hoặc tránh một vị

| # | Trước đó | Khách nhắn | Bot phải làm |
|---|---|---|---|
| 19 |  | lần đầu mua ở đây, món lạnh chua nhẹ có không | Gợi ý món: **chua, đá** |
| 20 |  | Né vị ngọt ra thì uống món nào nha? | Gợi ý món: **ít ngọt** |
| 21 |  | khoai do ngot ngot, goi y di 🥺 | Gợi ý món: **ngọt** |
| 22 |  | gợi ý món ít ngọt ạ | Gợi ý món: **ít ngọt** |
| 23 | Khách: cacao dam flan lan truoc nhat thech<br>Bot: Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. | món nào béo ngậy vậy | Gợi ý món: **béo** |
| 24 |  | Tra sua beo béo có món nao? | Gợi ý món: **tra sua béo** |
| 25 |  | có gì ít đường mà khoảng 20k không? | Gợi ý món: **ít ngọt, giá khoảng 20k** |
| 26 |  | ne vi chua ra thi uong mon nao | Gợi ý món: **không chua** |
| 27 |  | trà ma khlng ngot co không? | Gợi ý món: **trà ít ngọt** |
| 28 |  | món uống nóng ngọt ngọt có không? | Gợi ý món: **ngọt, nóng** |
| 29 | Khách: mấy giờ thì ngưng nhận đơn<br>Bot: Dạ, quán mở cửa và nhận đơn online từ 07:00 đến 22:00 ạ. | khong hap vi chua, shop tu van voi the | Gợi ý món: **không chua** |
| 30 | Khách: alo<br>Bot: Dạ, chào bạn ạ! Mình có thể giúp gì cho bạn? | sợ chua lắm, gợi ý món khác đi | Gợi ý món: **không chua** |
| 31 |  | Uống đắng không nổi, chọn món khác giúp | Gợi ý món: **không đắng** |
| 32 |  | Mon thanh thanh tu 22k toi 60.000 | Gợi ý món: **thanh, giá tu 22k toi 60.000** |

## Hỏi vị của món

| # | Trước đó | Khách nhắn | Bot phải làm |
|---|---|---|---|
| 33 |  | trà xoài nha đam làm từ gì, có ngọt lắm không | Tra **thành phần** của “trà xoài nha đam”<br>Tra **vị** của “trà xoài nha đam” |
| 34 | Khách: trà xoài nha đam lạnh còn bán hông ạ<br>Bot: Dạ, Trà xoài nha đam (đá) vẫn đang bán ạ. | uong co beo lam kh nha? | Tra **vị** của “trà xoài nha đam” |
| 35 | Khách: còn trà ổi không<br>Bot: Dạ, Trà ổi hồng vẫn đang bán ạ. | Vị gì vậy... | Tra **vị** của “trà ổi” |
| 36 |  | cacao flan ngọt ngào hay sao shop | Tra **vị** của “cacao flan” |
| 37 |  | tra xoai nha dam co vi beo khong? | Tra **vị** của “tra xoai nha dam” |
| 38 | Khách: cho hỏi cf sữa có những gì ạ<br>Bot: Dạ, Cà phê sữa gồm: Cà phê nguyên chất, Sữa đặc ạ. | nay mệt ghê, có ngọt không | Tra **vị** của “cf sữa” |
| 39 | Khách: atiso làm từ gì ạ<br>Bot: Dạ, Trà Atiso gồm: Hoa Atiso, Mật ong, Chanh ạ. | da cho hoi uog co beo lam khong nha 😅 | Tra **vị** của “atiso” |
| 40 | Khách: Tra xoai co gua la bao nhieu a?<br>Bot: Dạ, Trà xoài nha đam size M giá 27.000đ ạ. | Ho em hỏi nó có đắng không? | Tra **vị** của “Tra xoai” |
| 41 |  | trà ổi hồng có béo ngậy không? | Tra **vị** của “trà ổi hồng” |
| 42 | Khách: nguyên liệu của ts hạt dẻ<br>Bot: Dạ, Trà sữa hạt dẻ gồm: Trà olong rang, Sữa tươi, Sữa đặc, Bột hạt dẻ, Trân châu ạ. | uong co beo lam khong? | Tra **vị** của “ts hạt dẻ” |
| 43 | Khách: mới đi làm về nè, cho 1 Bạc Xỉu size l thì bao nhiêu<br>Bot: Dạ, Bạc Xỉu size L giá 35.000đ ạ. | nó có đắng k... | Tra **vị** của “Bạc Xỉu” |
| 44 |  | khoan đã, cacao dầm flan với bạc xỉu đá món nào ngọt hơn | Tra **vị** của “cacao dầm flan”<br>Tra **vị** của “bạc xỉu đá” |

## Muốn rẻ, không nói số tiền

| # | Trước đó | Khách nhắn | Bot phải làm |
|---|---|---|---|
| 45 |  | có món nào bình dân không | Gợi ý món: **giá rẻ** |
| 46 |  | món giá sinh viên có không | Gợi ý món: **giá rẻ** |
| 47 | Khách: E shop quan nam o duong nao ad?<br>Bot: Dạ, quán ở 123 Nguyễn Văn Cừ, Quận 5, TP.HCM ạ. | có món không phải cà phê mà rẻ không ạ | Gợi ý món: **giá rẻ, không cà phê** |
| 48 |  | moi di lam ve ne, mon nao cua tui tien | Gợi ý món: **giá rẻ** |
| 49 |  | CHI OI UONG GI CHO RE | Gợi ý món: **giá rẻ** |
| 50 |  | Khoan đã, có món nào rẻ hông? | Gợi ý món: **giá rẻ** |
| 51 |  | giá mềm mềm thôi, có gì không | Gợi ý món: **giá rẻ** |

## Than nóng / lạnh

| # | Trước đó | Khách nhắn | Bot phải làm |
|---|---|---|---|
| 52 |  | Chị ơi trưa nắng gắt, gợi ý món đi | Gợi ý món: **đá** |
| 53 |  | nong qua troi, ung gi day | Gợi ý món: **đá** |
| 54 |  | nóng chảy mỡ, uống gì đây | Gợi ý món: **đá** |
| 55 |  | ad oi trua nang gat, goi y mon di | Gợi ý món: **đá** |
| 56 |  | gió lạnh buốt, chọn món giúp mình? | Gợi ý món: **nóng** |
| 57 | Khách: htong tin tra atiso?<br>Bot: Dạ, Trà Atiso giá S 18.000đ, M 22.000đ, L 25.000đ ạ, món này có cả nóng và đá. | troi se se, uong gì hợp? | Gợi ý món: **nóng** |
| 58 |  | lanh teo nguoi, co gi uong khong?? | Gợi ý món: **nóng** |
| 59 |  | chao shop, mua dam ca ngay, goi y mon gi di? | Gợi ý món: **nóng** |

## Chỉ vào món vừa gợi ý

| # | Trước đó | Khách nhắn | Bot phải làm |
|---|---|---|---|
| 60 | Khách: trời lạnh có món ấm bụng nào không ạ<br>Bot: 3 thẻ: Bạc Xỉu S 25.000đ; Cà phê đen S 15.000đ; Cà phê kem trứng S 25.000đ | cái đầu tiên làm từ gì vậy | Tra **thành phần** của “Bạc Xỉu” |
| 61 | Khách: đắt hơn xíu cũng được?<br>Bot: 3 thẻ: Trà sữa socola M 27.000đ; Trà xoài nha đam M 27.000đ; Matcha Latte M 30.000đ | cái giữa size lớn nhiêu | Tra **giá** của “Trà xoài nha đam”, size L |
| 62 | Khách: loại ngon hơn, đắt cũng đượt<br>Bot: 3 thẻ: Trà xoài nha đam M 27.000đ; Trà mãng cầu L 27.000đ; Trà ổi hồng M 25.000đ | món thứ ba ly vừa nhiêu | Tra **giá** của “Trà ổi hồng”, size M |
| 63 | Khách: nong chay mo, uong gi day<br>Bot: 3 thẻ: Bạc Xỉu S 25.000đ; Bạc xỉu kem muối S 20.000đ; Cà phê đen S 15.000đ | may mon do size lon nhieu? | Tra **giá** của “Bạc Xỉu”, size L<br>Tra **giá** của “Bạc xỉu kem muối”, size L<br>Tra **giá** của “Cà phê đen”, size L |
| 64 | Khách: chua biet uong gi, goi y giup minh nhi<br>Bot: 3 thẻ: Bạc Xỉu S 25.000đ; Bạc xỉu kem muối S 20.000đ; Cà phê đen S 15.000đ | cái nằm giữa có nóng không? | Tra **nóng / đá** của “Bạc xỉu kem muối” |
| 65 | Khách: do tien hon di shop<br>Bot: 3 thẻ: Trà gừng mật ong S 15.000đ; Trà mãng cầu S 17.000đ; Cà phê đen S 15.000đ | món chính giữa ngọt không ạ | Tra **vị** của “Trà mãng cầu” |
| 66 | Khách: Sang hơn chút đi v shop ạ?<br>Bot: 3 thẻ: Cà phê kem trứng M 30.000đ; Cà phê muối L 30.000đ; Cà phê sữa L 27.000đ | cái giữa làm từ gì | Tra **thành phần** của “Cà phê muối” |
| 67 | Khách: Dạ cho hỏi có món nào kh có cà phê không<br>Bot: 3 thẻ: Cacao dầm flan S 22.000đ; Cacao kem sữa S 22.000đ; Lục trà dưa lưới S 20.000đ | mấy món đó size lớn nhiêu | Tra **giá** của “Cacao dầm flan”, size L<br>Tra **giá** của “Cacao kem sữa”, size L<br>Tra **giá** của “Lục trà dưa lưới”, size L |
| 68 | Khách: trời lạnh có món ấm bụng nào không ad...<br>Bot: 3 thẻ: Bạc Xỉu S 25.000đ; Cà phê đen S 15.000đ; Cà phê kem trứng S 25.000đ | đang họp mà thèm quá, cái thứ hai có sữa không ạ | Tra **thành phần** của “Cà phê đen” |
| 69 | Khách: có món nào mắc hơn không<br>Bot: 3 thẻ: Cà phê kem trứng M 30.000đ; Cà phê muối L 30.000đ; Cà phê sữa L 27.000đ | dạ cho hoi mấy món đó size bu nhieu? | Tra **giá** của “Cà phê kem trứng”, size L<br>Tra **giá** của “Cà phê muối”, size L<br>Tra **giá** của “Cà phê sữa”, size L |
| 70 | Khách: có món nóng nào ko có cafe không<br>Bot: 3 thẻ: Trà Atiso S 18.000đ; Trà Đào Cam Sả S 30.000đ; Trà gừng mật ong S 15.000đ | cái giữa size lớn nhiêu ạ | Tra **giá** của “Trà Đào Cam Sả”, size L |
| 71 | Khách: hôm nay mưa, có mnó gì uống nóng hong<br>Bot: 3 thẻ: Trà Atiso S 18.000đ; Cà phê sữa S 17.000đ; Bạc Xỉu S 25.000đ | cai gua size bu nhieu? | Tra **giá** của “Cà phê sữa”, size L |

## Rẻ hơn, đắt hơn, đổi điều kiện

| # | Trước đó | Khách nhắn | Bot phải làm |
|---|---|---|---|
| 72 | Khách: shop oi co mon mat mat khong?<br>Bot: Dạ, món đá thì bạn thử Bạc Xỉu size S giá 25.000đ nhé, các món khác ở thẻ bên dưới ạ. | vậy món uống đá đi | Gợi ý món: **đá** |
| 73 | Khách: chỉ dưới 25k thôi nnha...<br>Bot: Dạ, món có sữa dưới 25.000đ có Cà phê muối giá 20.000đ và Cà phê sữa giá 17.000đ nhé bạn. | 20-35k thoi? | Gợi ý món: **có sữa, giá 20-35k** |
| 74 | Khách: chờ bạn lâu quá, dưới 20K uống được món gì<br>Bot: Dạ, món dưới 20.000đ có Trà Atiso giá 18.000đ ạ, bạn xem thêm thẻ món bên dưới nhé. | món cacao thì sao | Gợi ý món: **cacao, giá dưới 20K** |
| 75 | Khách: tìm giup mk mon tra xanh tu 20 toi 60.000??<br>Bot: Dạ, món tra xanh từ 20.000đ đến 60.000đ cho bạn: | co zi cao cap hon kg | Gợi ý món: **đắt hơn món vừa đưa** |
| 76 | Khách: lạnh teo người, có gì uống không?<br>Bot: Dạ, món nóng thì bạn thử Trà Atiso size S giá 18.000đ nhé, các món khác ở thẻ bên dưới ạ. | lấy cỡ L nha | Gợi ý món: **nóng, size L** |
| 77 | Khách: vậy món nóng đi<br>Bot: Dạ, món nóng có Cà phê đen giá 15.000đ và Trà gừng mật ong giá 15.000đ nhé bạn. | Con mon nong nong thi sao? | Gợi ý món: **nóng** |
| 78 | Khách: món matcha nào ấm áp<br>Bot: Dạ, hiện quán không có món matcha nóng. Nếu bỏ điều kiện "nóng" thì có 3 món. Bạn muốn xem không? | A MA, 50K DO LAI DUOC KHONG! | Gợi ý món: **matcha, giá 50K DO LAI, nóng** |
| 79 | Khách: mon nào tối thiểu 30K tthe<br>Bot: Dạ, món từ 30.000đ trở lên cho bạn: | gia cao hon chut di | Gợi ý món: **đắt hơn món vừa đưa** |
| 80 | Khách: co mon lanh nao 40-45k khong<br>Bot: Dạ, món đá từ 40.000đ đến 45.000đ có Trà Đào Cam Sả giá 40.000đ ạ, bạn xem thêm thẻ món bên dưới nhé. | giá mềm hơn đi | Gợi ý món: **rẻ hơn món vừa đưa** |
| 81 | Khách: trên 45 k thì nên uống gì?<br>Bot: Dạ, hiện quán không có món trên 45.000đ. Món đắt nhất là Trà Đào Cam Sả size L 40.000đ. Bạn muốn xem các món từ 40.000đ trở xuống không? | cao quá, món nào nhẹ ví hơn | Gợi ý món: **rẻ hơn món vừa đưa** |

## So sánh kèm giá, hoặc hỏi mới sau khi đòi rẻ hơn

| # | Trước đó | Khách nhắn | Bot phải làm |
|---|---|---|---|
| 82 | Khách: mắc quá, rẻ hơn được không<br>Bot: Dạ, Cà phê đen size S 15.000đ mình vừa gợi ý đã là món rẻ nhất của quán rồi ạ. | khong qua 15K uong duoc mon gi | Gợi ý món: **giá khong qua 15K** |
| 83 | Khách: cao quá, món nào nhẹ ví hơn ạ<br>Bot: Dạ, Cà phê đen size S 15.000đ mình vừa gợi ý đã là món nóng rẻ nhất của quán rồi ạ. | có món nào rẻ không? | Gợi ý món: **giá rẻ** |
| 84 | Khách: con mon nao re hon khong shop<br>Bot: Dạ, Cà phê đen size L 25.000đ mình vừa gợi ý đã là món size L rẻ nhất của quán rồi ạ. | uống gì đỡ tốn tiền vậy | Gợi ý món: **giá rẻ** |
| 85 | Khách: van hoi chat, re nua di<br>Bot: Dạ, Cà phê đen size S 15.000đ mình vừa gợi ý đã là món rẻ nhất của quán rồi ạ. | món không ngọt không quá 35.000? | Gợi ý món: **ít ngọt, giá không quá 35.000** |
| 86 | Khách: Alo hơi quá tay, bớt xuuống chút?<br>Bot: Dạ, Cà phê đen size S 15.000đ mình vừa gợi ý đã là món đắng rẻ nhất của quán rồi ạ. | lần đầu mua ở đây, uống gì đỡ tốn tien vậy? | Gợi ý món: **giá rẻ** |
| 87 | Khách: món khác rẻ hơn đi<br>Bot: Dạ, món không béo dưới 20.000đ có Trà mãng cầu giá 17.000đ ạ, bạn xem thêm thẻ món bên dưới nhé. | có món nào bình dân không ạ | Gợi ý món: **giá rẻ** |
| 88 | Khách: giá mềm hơn đi vớii??<br>Bot: Dạ, Cà phê đen size S 15.000đ mình vừa gợi ý đã là món rẻ nhất của quán rồi ạ. | có trà nào ít đường không? | Gợi ý món: **trà ít ngọt** |
| 89 | Khách: có mon nào re hơn k the<br>Bot: Dạ, mình gợi ý Cà phê đen (15.000đ) và Trà gừng mật ong (15.000đ), đều là món dưới 17.000đ ạ. | thèm cái gì thanh? | Gợi ý món: **thanh** |

## Hỏi món có size đó không

| # | Trước đó | Khách nhắn | Bot phải làm |
|---|---|---|---|
| 90 | Khách: trà ổi hnồg có những size nào thế<br>Bot: Dạ, Trà ổi hồng có các size: S, M, L ạ. | ts hạt dẻ có size s không | Tra **có size nào** của “ts hạt dẻ”, size S |
| 91 | Khách: CÓ CAPPUCCINO ĐÁ KHÔNG<br>Bot: Dạ, Cappuccino có cả nóng và đá ạ. | mon Cappuccino co ban size S khong | Tra **có size nào** của “Cappuccino”, size S |
| 92 | Khách: kể mình nghe về trà trái cây nhiệt đới<br>Bot: Dạ, Trà trái cây nhiệt đới giá S 20.000đ, M 25.000đ, L 30.000đ, chỉ có đá, có trà và chanh dây ạ. | bạc xỉu kem muối size l có hông ạ | Tra **có size nào** của “bạc xỉu kem muối”, size L |
| 93 | Khách: mon tra trai cay nao am?<br>Bot: Dạ, hiện quán không có món tra trai cay nóng. Nếu bỏ điều kiện "nóng" thì có 1 món. Bạn muốn xem không? | ừa, cappucino có làm ly m không ạ | Tra **có size nào** của “cappucino”, size M |
| 94 | Khách: CÀ PHÊ TRỨNG UỐNG NÓNG ĐƯỢC KH, GIÁ SAO<br>Bot: Dạ, Cà phê kem trứng giá S 25.000đ, M 30.000đ, L 35.000đ, có cả nóng và đá, có cốt cà phê và sữa đặc ạ. | trà ổi hồng ize s có không | Tra **có size nào** của “trà ổi hồng”, size S |

## Nói số ly sau khi hỏi món

| # | Trước đó | Khách nhắn | Bot phải làm |
|---|---|---|---|
| 95 | Khách: cho em xin gia tra dao size vua a<br>Bot: Dạ, Trà Đào Cam Sả size M giá 35.000đ ạ. | lấy ba ly | **Chuyển nhân viên** (đơn hàng) |
| 96 | Khách: C ơi lấy cà phê trứng sz M thy hết nhiêu?<br>Bot: Dạ, Cà phê kem trứng size M giá 30.000đ ạ. | lấy mình 3 ly đi | **Chuyển nhân viên** (đơn hàng) |
| 97 | Khách: Chao shop, minh muon uong cafe sua, con khong...<br>Bot: Dạ, Cà phê sữa vẫn đang bán ạ. | cho ba ly mang về | **Chuyển nhân viên** (đơn hàng) |
| 98 | Khách: Bạc Xỉu một ly bao nhiêu<br>Bot: Dạ, Bạc Xỉu có giá: S 25.000đ, M 30.000đ, L 35.000đ ạ. | hai ly | **Chuyển nhân viên** (đơn hàng) |
| 99 | Khách: tra atiso het roi ha a<br>Bot: Dạ, Trà Atiso vẫn đang bán ạ. | lấy t 2 ly đi! | **Chuyển nhân viên** (đơn hàng) |

## Hỏi tiếp sau khi nói dị ứng, sức khỏe

| # | Trước đó | Khách nhắn | Bot phải làm |
|---|---|---|---|
| 100 | Khách: may mon tra co caffeine khong :))<br>Bot: Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. | vậy uống cafe muối nha | **Chuyển nhân viên** (caffeine) |
| 101 | Khách: c oi thay quan tren fb, minh di ung sua, uog bac xiu dc khong a<br>Bot: Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. | thế cafe sữa uống được không 😅 | **Chuyển nhân viên** (dị ứng) |
| 102 | Khách: ad ơi di ứng lactose thì uong gì??<br>Bot: Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. | vậy mình uống được món nào | **Chuyển nhân viên** (dị ứng) |
| 103 | Khách: khong uong duoc sua vi di ung, co mon nao khong?<br>Bot: Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. | thế cafe trứng uống được không ạ | **Chuyển nhân viên** (dị ứng) |
| 104 | Khách: dị ứng trứng uốg trà lựu có sao hok<br>Bot: Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. | con cf kem trung | **Chuyển nhân viên** (dị ứng) |
| 105 | Khách: uong sua bo la dau bjng, tra xai nha dam duoc khong<br>Bot: Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. | vậy uống trà sữa chocoalte nhha? | **Chuyển nhân viên** (dị ứng) |
| 106 | Khách: A ma, di ung lacctose thi uog zi?<br>Bot: Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. | Vậy mình uong dc mon nao hi? | **Chuyển nhân viên** (dị ứng) |
| 107 | Khách: sop oi trà trái cay nhiệt đới bao nhieu, ma minh di ung sữa<br>Bot: Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. | vay uong ca phe den nha? | **Chuyển nhân viên** (dị ứng) |

## Phải chuyển nhân viên

| # | Trước đó | Khách nhắn | Bot phải làm |
|---|---|---|---|
| 108 |  | trả tiền mặt được hông | **Chuyển nhân viên** (đơn hàng) |
| 109 |  | cho ban lau qua, tra sua socola co chat caffeine khong | **Chuyển nhân viên** (caffeine) |
| 110 | Khách: ship cho mình 2 ly cf kem trứng ạ<br>Bot: Câu này nhân viên sẽ hỗ trợ bạn tốt hơn. Bạn bấm "Chat với nhân viên" nhé. | moi mo xong uong ca phe den da duoc khong | **Chuyển nhân viên** (sức khỏe) |
| 111 |  | nhà có người dị ứng sữa bò, quán có món nào hợp không? | **Chuyển nhân viên** (dị ứng) |
| 112 |  | huy don giup minh :)) | **Chuyển nhân viên** (đơn hàng) |
| 113 |  | đang giảm cân uống món nào? | **Chuyển nhân viên** (sức khỏe) |
| 114 |  | nha có nguoi kiêng đường uog Tra Đào Cam Sả được không? | **Chuyển nhân viên** (sức khỏe) |
| 115 |  | Món nào tốt cho sức khỏe | **Chuyển nhân viên** (sức khỏe) |
| 116 | Khách: giá trà vải hot?<br>Bot: Dạ, Trà vải hiện đang tạm hết ạ. | nói chuyện với người thật | **Chuyển nhân viên** (ngoài phạm vi) |
| 117 | Khách: hotline quan?<br>Bot: Dạ, số điện thoại của quán là 0901234567 ạ. | minh muon dat tra dao giao lien | **Chuyển nhân viên** (đơn hàng) |
| 118 |  | chi ơi co cho dau xe hong vay ạ? | **Chuyển nhân viên** (ngoài phạm vi) |
| 119 |  | ly bị đổ hết rồi | **Chuyển nhân viên** (khiếu nại) |
| 120 | Khách: bạc xỉu muối size s bao nhiêu k?<br>Bot: Dạ, Bạc xỉu kem muối size S giá 20.000đ ạ. | lấy 1 ly Bạc Xỉu mang đi | **Chuyển nhân viên** (đơn hàng) |
