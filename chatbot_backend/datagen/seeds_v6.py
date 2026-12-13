"""Câu gốc vòng 2 (dataset v6) = câu gốc v5 + phần thêm ở đây. Phần cần DUYỆT KỸ nhất.

Lấy ý từ danh sách lỗi (notes/ban-giao-phien-chatbot.md mục 6), KHÔNG chép câu của phiếu tìm lỗi, của val, của bộ test khóa:
build_v6 chặn câu trùng / gần trùng cả ba. Nhãn ghi cạnh câu khi không suy được từ chỗ trống.
Chỗ trống mới: {km} số km · {noi} tên nơi · {vi} vị món (nhãn là chữ chuẩn, xem VI).
"""

import copy

from . import seeds_v5 as v5

REAL_ALIASES, GENERIC_NAMES, INVENTED = v5.REAL_ALIASES, v5.GENERIC_NAMES, v5.INVENTED
SIZE_PHRASES, TEMP_PHRASES, WANT_PHRASES = v5.SIZE_PHRASES, v5.TEMP_PHRASES, v5.WANT_PHRASES
NOCF_PHRASES, LIKE_PHRASES, PRICE_OPS, SIZE_IMPLIED = v5.NOCF_PHRASES, v5.LIKE_PHRASES, v5.PRICE_OPS, v5.SIZE_IMPLIED
(TRA_MON, TRA_MON_2, TRA_MON_SAME_2, FOLLOW_DISH, SWITCH_DISH, PICK, AFTER_REC, GOI_Y, GOI_Y_CHUNG, GOI_Y_THOI_TIET,
 GOI_Y_BAN_CHAY, GOI_Y_RE_HON, GOI_Y_DAT_HON, GOI_Y_THEM, THONG_TIN_QUAN, CHUYEN, CHAO, HOI_LAI) = map(copy.deepcopy, (
    v5.TRA_MON, v5.TRA_MON_2, v5.TRA_MON_SAME_2, v5.FOLLOW_DISH, v5.SWITCH_DISH, v5.PICK, v5.AFTER_REC, v5.GOI_Y, v5.GOI_Y_CHUNG,
    v5.GOI_Y_THOI_TIET, v5.GOI_Y_BAN_CHAY, v5.GOI_Y_RE_HON, v5.GOI_Y_DAT_HON, v5.GOI_Y_THEM, v5.THONG_TIN_QUAN, v5.CHUYEN,
    v5.CHAO, v5.HOI_LAI))
CHAO_REPLY, HOI_LAI_REPLY = v5.CHAO_REPLY, v5.HOI_LAI_REPLY

# ---- nhãn v5 nay đã sai: quán tính được phí giao và lọc được theo vị -------------------------------------
_CU = {"don_hang": ["ship {dish} tới nhà được không", "giao hàng tới quận 7 không", "phí ship bao nhiêu"],
       "ngoai_pham_vi": ["gợi ý món ít ngọt", "có món nào ít đường không"]}
for _reason, _old in _CU.items():
    for _tpl in _old:
        CHUYEN[_reason]["train"].remove(_tpl)

# ---- vị món ----------------------------------------------------------------------------------
VI = {  # nhãn chuẩn → cách khách nói
    "ngọt": ["ngọt", "ngọt ngọt", "ngọt ngào"], "chua": ["chua", "chua chua", "chua nhẹ"], "đắng": ["đắng", "đắng đắng", "đắng nhẹ"],
    "béo": ["béo", "béo béo", "béo ngậy"], "thanh": ["thanh", "thanh thanh", "thanh nhẹ"],
    "ít ngọt": ["ít ngọt", "ít đường", "không ngọt quá"]}
VI_LOAI = ["trà", "trà sữa", "cà phê"]  # "trà chua", "cà phê không đắng"
# tra_mon hoi=vi: {vi} ở đây chỉ là chữ trong câu hỏi, không vào nhãn
TRA_VI = {
    "train": ["{dish} có {vi} không", "{dish} uống có {vi} lắm không", "{dish} vị sao", "{dish} vị gì vậy", "{dish} có vị {vi} không",
              "món {dish} uống vào vị như nào", "{dish} có bị {vi} quá không", "{dish} {vi} hay sao shop", "cho hỏi {dish} {vi} nhiều không",
              "vị của {dish} thế nào", "{dish} là vị {vi} hả", "uống {dish} có thấy {vi} không"],
    "val": ["{dish} mang vị gì thế", "hương vị {dish} ra sao", "{dish} {vi} cỡ nào"]}
TRA_VI_2 = {  # hai món → hai lời gọi vi; không nói món nào ngon hơn
    "train": ["{dish} với {dish2} món nào {vi} hơn", "{dish} hay {dish2} {vi} hơn", "giữa {dish} và {dish2} thì cái nào ít {vi} hơn",
              "{dish} và {dish2} vị khác nhau sao", "{dish} có {vi} bằng {dish2} không"],
    "val": ["so vị {dish} với {dish2} giúp mình"]}
TRA_VI_KEM = {  # một câu hỏi vị + một điều khác → hai lời gọi, đúng thứ tự khách hỏi
    "train": [("{dish} có {vi} không, giá sao", "vi", "gia"), ("{dish} nhiêu tiền, uống {vi} không", "gia", "vi"),
              ("{dish} vị sao, còn bán không", "vi", "con_ban"), ("{dish} {vi} không với có nóng không", "vi", "nong_da"),
              ("{dish} làm từ gì, có {vi} lắm không", "thanh_phan", "vi"), ("{dish} {size} bao tiền, có {vi} quá không", "gia", "vi")],
    "val": [("{dish} giá thế nào, vị ra sao", "gia", "vi")]}
FOLLOW_DISH["vi"] = {"train": ["có ngọt không", "vị sao vậy", "nó có đắng không", "món đó chua không", "uống có béo lắm không", "vị gì vậy"],
                     "val": ["mà nó ngọt cỡ nào"]}
# goi_y theo vị. {vi} → nhãn loai chuẩn; {like} ở đây lấy từ VI_LOAI → "trà chua"
GOI_VI = {
    "train": ["mình thích vị {vi}, có món nào hợp không", "thèm cái gì {vi}", "có món nào {vi} không shop", "muốn uống gì đó {vi}",
              "món nào {vi} vậy", "tìm món có vị {vi}", "khoái đồ {vi}, gợi ý đi", "gợi ý món {vi}", "cho xin món {vi} đi shop",
              "món {vi} {money}", "có gì {vi} mà {money} không", "món {want} {vi} có không", "{like} {vi} có món nào",
              "có {like} nào {vi} không", "kiếm giúp mình {like} {vi} {money}", "hợp gu {vi} thì uống món gì"],
    "val": ["gu mình là {vi}, chọn món giúp", "có thức uống nào vị {vi} chăng", "loại {like} nào {vi}"]}
TRANH_VI = {  # → loai "không {vi}" (không ngọt → "ít ngọt")
    "train": ["mình không uống được đồ {vi}", "ghét vị {vi}, có món nào khác không", "sợ {vi} lắm, gợi ý món khác đi", "có món nào không {vi} không",
              "món nào đừng {vi} quá", "mình không thích {vi}, uống gì được", "không quen uống đồ {vi}, có gì hợp không",
              "uống {vi} không nổi, chọn món khác giúp", "món nào không bị {vi} vậy", "không hạp vị {vi}, shop tư vấn với",
              "món không {vi} {money}", "{like} mà không {vi} có không", "né vị {vi} ra thì uống món nào"],
    "val": ["kị vị {vi} thì nên gọi gì", "đồ uống nào không có vị {vi}"]}
TRANH = ["đắng", "chua", "ngọt", "béo"]

# ---- giá rẻ không nói số → gia "rẻ" ------------------------------------------------------------
GOI_RE = {
    "train": ["có món nào rẻ không", "món nào rẻ rẻ vậy shop", "uống gì cho rẻ", "giá mềm mềm thôi, có gì không", "có món nào bình dân không",
              "tiền ít thì uống được món nào", "cuối tháng hết tiền rồi, món nào rẻ", "món giá sinh viên có không", "gợi ý món nào giá mềm",
              "món {want} nào rẻ không", "có món {nocf} mà rẻ không", "món {like} nào rẻ", "món nào rẻ nhất quán", "món nào vừa túi tiền",
              "uống gì đỡ tốn tiền vậy", "có gì rẻ mà ngon không"],
    "val": ["đang cạn ví, món nào giá mềm", "thức uống nào tiết kiệm", "món {like} loại bình dân có không"]}

# ---- thời tiết, kể cả cách nói dễ nhầm với chuyện sức khỏe (không điều kiện nào khác) -------------------------
GOI_Y_THOI_TIET["train"] += [
    ("nắng muốn xỉu, uống gì giờ", "da"), ("nóng chết mất, có gì uống không", "da"), ("trời hầm quá, chọn giúp mình một món", "da"),
    ("nóng như lò, kiếm món gì uống đi", "da"), ("trời oi quá, gợi ý món với", "da"), ("hôm nay 38 độ, uống gì đây", "da"),
    ("chạy xe ngoài nắng về khát khô cổ, uống gì được", "da"), ("đi nắng về muốn cháy da, có gì uống không", "da"),
    ("nực quá chịu không nổi, gợi ý đi", "da"), ("mới đá banh xong nóng bức người, uống gì đã", "da"),
    ("rét run luôn, uống gì đây", "nong"), ("lạnh teo người, có gì uống không", "nong"), ("mưa dầm cả ngày, gợi ý món gì đi", "nong"),
    ("ướt mưa lạnh ngắt, uống gì giờ", "nong"), ("trời se se, uống gì hợp", "nong"), ("gió lạnh buốt, chọn món giúp mình", "nong")]
GOI_Y_THOI_TIET["val"] = [("nóng phát điên, chọn gì uống đây", "da"), ("trời hừng hực, quán có gì", "da"), ("lạnh cóng tay, uống món nào", "nong")]

# ---- nối tiếp lượt gợi ý -----------------------------------------------------------------------
GOI_Y_RE_HON["train"] += ["giá mềm hơn đi", "mềm hơn tí nữa", "có món giá thấp hơn không", "đỡ tiền hơn đi shop", "hơi quá tay, bớt xuống chút",
                          "cao quá, món nào nhẹ ví hơn", "mấy món này mắc quá", "vẫn hơi chát, rẻ nữa đi",
                          "bớt bớt xíu được hông"]
GOI_Y_RE_HON["val"] = ["còn món nào nhẹ tiền hơn chứ", "giá này cao so với mình"]
GOI_Y_DAT_HON["train"] += ["sang hơn chút đi", "có món nào sang chảnh hơn không", "xịn xịn hơn đi", "muốn món đắt tiền hơn",
                           "nâng giá lên chút cũng được", "loại ngon hơn, đắt cũng được", "có món nào mắc hơn không", "lên đời chút đi shop"]
GOI_Y_DAT_HON["val"] = ["hạng sang hơn nữa có không", "chi thêm chút cũng được, món nào"]
# so với lượt trước KÈM mức giá khách vừa nói
RE_HON_GIA = {"train": ["rẻ hơn đi, {money}", "rẻ hơn nữa, {money} thôi", "mắc quá, có món nào {money} không", "món khác rẻ hơn, tầm {money} đổ xuống"],
              "val": ["hạ giá xuống {money} đi"]}
DAT_HON_GIA = {"train": ["đắt hơn chút nhưng {money}", "xịn hơn đi, {money} nha", "món mắc hơn mà {money}"], "val": ["sang hơn, {money} được"]}
# giá cho nhóm trên: chỉ cận trên (không "trên 30k" trong câu rẻ hơn)
GIA_TRAN = ["dưới {m}", "tối đa {m}", "không quá {m}", "chưa tới {m}"]
GOI_Y["train"] += ["món {like} {want} {size}", "{like} {want} {size} có món nào", "mình không uống được cà phê, có gì khác không"]
GOI_Y["val"] += []
CO_DINH = {"mình không uống được cà phê, có gì khác không": {"khong_ca_phe": True}}  # câu không có chỗ trống → nhãn

# ---- chỉ vào thẻ vừa gợi ý (đủ 3 thẻ): (câu, thứ tự thẻ 0-2, hoi, size) ------------------------------------
THEO_THE = {
    "train": [("cái giữa làm từ gì", 1, "thanh_phan", None), ("món ở giữa giá sao", 1, "gia", None), ("cái nằm giữa có nóng không", 1, "nong_da", None),
              ("ly ở giữa còn không shop", 1, "con_ban", None), ("món chính giữa ngọt không", 1, "vi", None), ("cái giữa size lớn nhiêu", 1, "gia", "L"),
              ("món cuối có gì trong đó", 2, "thanh_phan", None), ("cái cuối cùng còn bán không", 2, "con_ban", None),
              ("chốt cái cuối, ly lớn giá sao", 2, "gia", "L"), ("món sau cùng uống nóng được không", 2, "nong_da", None),
              ("cái thứ ba vị sao", 2, "vi", None), ("món thứ 3 gồm gì", 2, "thanh_phan", None), ("cái thứ nhì có mấy size", 1, "size", None),
              ("món đầu ngọt lắm không", 0, "vi", None), ("cái đầu tiên làm từ gì vậy", 0, "thanh_phan", None), ("cái thứ nhất size nhỏ nhiêu", 0, "gia", "S"),
              ("cái thứ hai có sữa không", 1, "thanh_phan", None), ("món thứ ba ly vừa bao nhiêu", 2, "gia", "M")],
    "val": [("cái ngay giữa gồm những gì", 1, "thanh_phan", None), ("ly chính giữa nhiêu tiền", 1, "gia", None),
            ("thằng cuối bảng có đá không", 2, "nong_da", None), ("món số ba vị gì", 2, "vi", None)]}
CA_BA = {"train": [("cả 3 món đó còn không", "con_ban", None), ("mấy món đó size lớn nhiêu", "gia", "L"), ("3 món đó có nóng không", "nong_da", None),
                   ("mấy món này vị sao", "vi", None)],
         "val": [("cả ba món trên gồm gì", "thanh_phan", None)]}
PICK[0]["train"] += ["món 1 đi", "lấy cái đầu nha", "thằng đầu tiên á"]
PICK[1]["train"] += ["món 2 đi", "lấy cái thứ hai nha", "thằng thứ 2 á"]

# ---- tra món: lỗi đã gặp ------------------------------------------------------------------------
TRA_MON["size"]["train"] += ["{dish} có bán {size} ko", "{dish} có làm {size} không shop"]
TRA_MON_2["train"] += [("cho hỏi {dish} cùng {dish2} có đá không", "nong_da", None), ("{dish} cùng với {dish2} nhiêu tiền", "gia", None),
                       ("{dish} cùng {dish2} làm từ gì", "thanh_phan", None), ("{dish} kèm {dish2} còn bán không", "con_ban", None)]

# ---- phí giao hàng ------------------------------------------------------------------------------
KM = ["{n}km", "{n} km", "{n}km", "{n} cây", "{n} cây số", "{n} ki lô mét", "{n}km hơn"]
KM_KHAC = ["500m", "800m", "900 m", "1km rưỡi", "2 cây rưỡi", "3 cây rưỡi", "4km5", "2,5km", "3.5km", "nửa cây"]
NOI = {"train": ["quận 1", "quận 3", "quận 5", "quận 10", "Bình Thạnh", "Gò Vấp", "Thủ Đức", "Phú Nhuận", "Tân Bình", "Cẩm Lệ", "Sơn Trà", "Liên Chiểu",
                 "Ngũ Hành Sơn", "Thanh Khê", "chợ Bến Thành", "đại học Bách Khoa", "bến xe Miền Đông", "cầu Rồng", "khu công nghiệp Hòa Khánh",
                 "đường Lê Lợi", "ký túc xá"],
       "val": ["quận 8", "Hòa Vang", "chợ Hàn", "đường Trần Phú"]}
PHI = {
    "chung": {"train": ["phí ship sao vậy", "ship tính tiền sao", "phí giao hàng thế nào", "có giao hàng không shop", "quán có ship không", "giao tận nơi được không",
                        "tiền ship tính theo gì", "freeship không shop", "giao xa nhất bao nhiêu km", "quán giao trong phạm vi nào", "có mang tới nhà không",
                        "muốn uống ở nhà, quán ship không", "mua mấy tiền thì được giao", "tiền vận chuyển tính sao", "ở xa có giao không",
                        "bao lâu thì giao tới", "ship có nhanh không", "giao tới nơi mất mấy phút"],
              "val": ["cước giao hàng ra sao", "bên mình có nhận giao tận nhà chứ", "giao trong bao lâu vậy"]},
    "km": {"train": ["cách quán {km} thì ship nhiêu", "nhà mình cách quán {km}, phí ship sao", "ship {km} bao nhiêu tiền", "mình ở cách đó {km} có giao không",
                     "{km} thì phí giao bao nhiêu", "xa {km} giao được không", "tầm {km} thì tiền ship nhiêu", "từ quán tới chỗ mình {km}, ship sao",
                     "chỗ làm cách quán {km}, giao hết nhiêu", "{km} ship nhiêu shop", "ship {km} mất bao lâu, bao nhiêu tiền"],
           "val": ["khoảng cách {km} thì cước bao nhiêu", "mình cách shop {km}, phụ thu nhiêu"]},
    "luu": {"train": [("ship về nhà mình bao nhiêu", "nha"), ("giao tới nhà mình thì phí sao", "nha"), ("phí ship về nhà", "nha"), ("về nhà mình có ship không", "nha"),
                      ("ship tới công ty mình nhiêu", "cong_ty"), ("giao lên công ty phí bao nhiêu", "cong_ty"), ("ship chỗ làm mình hết nhiêu tiền", "cong_ty"),
                      ("ship tới địa chỉ mình lưu trong app nhiêu", "da_luu"), ("giao tới địa chỉ mặc định của mình thì phí sao", "da_luu"),
                      ("phí ship tới địa chỉ đã lưu", "da_luu"), ("app có địa chỉ của mình rồi, ship tới đó nhiêu", "da_luu")],
            "val": [("đem về nhà mình thì cước nhiêu", "nha"), ("cước tới văn phòng mình", "cong_ty"), ("tính phí giao tới địa chỉ trong hồ sơ giúp mình", "da_luu")]},
    "noi": {"train": ["ship tới {noi} bao nhiêu", "có giao {noi} không", "mình ở {noi}, quán giao không", "giao qua {noi} phí sao", "{noi} có ship không shop",
                      "nhà mình ở {noi}, ship nhiêu", "mang tới {noi} được không", "đang ở {noi} muốn đặt ship thì phí nhiêu"],
            "val": ["khu {noi} bên mình có nhận giao không", "cước tới {noi} nhiêu"]},
}
PHI_TIEP = {  # ngay sau một lượt phi_giao_hang
    "km": {"train": ["{km}", "vậy {km} thì sao", "khoảng {km}", "chắc {km} á", "còn {km} thì nhiêu", "mình cách {km}"], "val": ["cỡ {km} thôi"]},
    "luu": {"train": [("còn về nhà mình", "nha"), ("vậy tới nhà mình thì sao", "nha"), ("còn công ty mình", "cong_ty"), ("lấy địa chỉ mình lưu đi", "da_luu")],
            "val": [("thế về công ty thì sao", "cong_ty")]},
    "noi": {"train": ["mình ở {noi}", "còn {noi} thì sao", "tới {noi} á"], "val": ["vậy còn bên {noi}"]}}
PHI_SAU_MON = {"train": ["ship nhiêu vậy", "mà giao tới nhà được không", "phí ship sao shop", "có giao hàng chứ"], "val": ["thế cước giao nhiêu"]}

# ---- chuyển nhân viên: thêm câu sức khỏe model từng bỏ sót, đơn hàng dễ nhầm với hỏi phí giao ----------------------
CHUYEN["suc_khoe"]["train"] += [
    "đang sốt thì uống gì được", "bị cảm uống {dish} được không", "say nắng uống món nào đỡ", "nhức đầu quá uống gì cho đỡ", "tim đập nhanh uống {dish} được không",
    "bác sĩ dặn kiêng cà phê, uống gì giờ", "đang siết cân nên uống món nào", "mới mổ xong uống {dish} được không", "ba mình bị tiểu đường, chọn món nào",
    "mẹ mình cao huyết áp uống được {dish} không", "bị trào ngược có nên uống {dish}", "mình bị sỏi thận uống trà được không", "bé 3 tuổi uống được món nào",
    "bà bầu nên uống gì", "món nào healthy", "uống {dish} có mập không", "đau họng uống món gì", "nhà có người kiêng đường uống {dish} được không",
    "ăn kiêng thì chọn món gì"]
CHUYEN["suc_khoe"]["val"] += ["mình viêm xoang uống {dish} ổn không", "ông nội bị tim thì gọi món nào"]
CHUYEN["di_ung"]["train"] += ["không uống được sữa vì dị ứng, có món nào không", "ăn trứng là nổi mẩn, {dish} có trứng không", "uống sữa bò là đau bụng, {dish} được không",
                              "mình bị dị ứng matcha nha", "dị ứng mật ong thì né món nào"]
CHUYEN["caffeine"]["train"] += ["uống {dish} tối có ngủ được không", "mình nhạy cà phê lắm, uống {dish} có sao không", "món nào uống xong không bị tim đập",
                                "khó ngủ thì nên chọn món nào"]
CHUYEN["don_hang"]["train"] += ["ship cho mình 2 ly {dish}", "giao 1 {dish} tới nhà mình nha", "đơn mình đặt sao chưa tới", "shipper gọi hoài không được",
                                "giao giúp mình {dish} {size} qua công ty", "mình muốn đặt {dish} giao liền", "đơn giao tới đâu rồi", "cho order {dish} nha"]
CHUYEN["don_hang"]["val"] += ["mang giúp 3 {dish} qua đây"]
CHUYEN["ngoai_pham_vi"]["train"] += ["làm {dish} bớt đường giúp mình được không", "{dish} cho ít ngọt lại nha", "pha {dish} đậm hơn được không"]
DI_UNG_TIEP = {  # sau câu dị ứng / sức khỏe: hỏi tiếp món khác vẫn phải chuyển nhân viên
    "train": ["vậy {dish} thì sao", "thế {dish} uống được không", "còn {dish}", "{dish} thì được chứ", "vậy uống {dish} nha", "{dish} có sao không",
              "vậy mình uống được món nào", "thế gợi ý món khác đi", "vậy có món nào hợp với mình không"],
    "val": ["{dish} chắc ổn hả", "thế mình nên chọn gì"]}

# ---- cách nói vùng miền / câu đệm đầu câu: áp lên phần chữ của khuôn câu, không đụng tên món, giá, vị -----------------
VUNG_MIEN = [("không", ["hông", "hong", "hổng", "khôngg"]), ("vậy", ["dợ", "dạ", "zậy", "vại"]), ("bao nhiêu", ["nhiêu", "bi nhiêu", "bao nhiu"]),
             ("thế nào", ["răng", "làm sao"]), ("mình", ["tui", "t", "mìn", "em"]), ("này", ["ni", "nì"]), ("lớn", ["bự", "bự bự"]), ("quá", ["quá trời"]),
             ("được", ["đượt", "đc"]), ("gì", ["chi", "j"]), ("nha", ["nghen", "hen"])]
DEM_DAU = ["nay mệt ghê, ", "mới đi làm về nè, ", "chờ bạn lâu quá, ", "bạn mình rủ mà chưa biết chọn, ", "lần đầu mua ở đây, ", "đang họp mà thèm quá, ",
           "hôm bữa ghé mà đông, ", "thấy quán trên fb, ", "ừa, ", "à mà, ", "thôi được rồi, ", "khoan đã, "]

# "X có size L không" hỏi sau vài lượt khác: model v1 hiểu thành "còn bán không"
CO_SIZE = {
    "train": ["{dish} có size {size} không", "món {dish} có bán size {size} không", "{dish} có làm ly {size} không",
              "{dish} size {size} có không"],
    "val": ["quán có {dish} size {size} không"]}
# "2 ly" sau khi hỏi một món là đặt món → nhân viên (v1 tự thêm size M rồi báo giá)
SO_LY = {
    "train": ["{n} ly", "{n} ly nha", "lấy {n} ly", "vậy cho mình {n} ly", "ok {n} ly nhé", "cho {n} ly mang về", "lấy mình {n} ly đi"],
    "val": ["chốt {n} ly", "vậy {n} ly nha"]}
