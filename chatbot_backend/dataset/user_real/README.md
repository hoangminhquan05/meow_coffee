# Câu hỏi của người dùng thật

Mục tiêu: khoảng 60 câu gõ tự nhiên từ 3–5 người (4 người × 16 câu = 64).

13/12/2026: thêm phần 4 (câu 14–16: hỏi theo vị, phí giao hàng) vào cả hai phiếu, trước khi gửi cho ai.

## Chia đôi theo người — đã bốc thăm trước khi thu (12/12/2026, seed 20261212)

| Mã người | Phiếu | Thư mục | Dùng để |
|---|---|---|---|
| N1 | A | `khoa/N1.txt` | **Test khóa** người dùng thật |
| N4 | B | `khoa/N4.txt` | **Test khóa** |
| N2 | A | `tim_loi/N2.txt` | Tìm lỗi, sửa dataset |
| N3 | B | `tim_loi/N3.txt` | Tìm lỗi, sửa dataset |
| N5 (nếu có) | A | `khoa/N5.txt` | **Test khóa** |

Gán mã cho người theo thứ tự bạn định nhờ, **trước khi** đọc câu trả lời. Không đổi mã sau khi đã nhận câu.
Chỉ có 3 người thì dùng N1, N2, N3 (khóa chỉ còn 16 câu, hơi ít) → nên cố đủ 4 người.

## Cách thu

1. Gửi nguyên nội dung `phieu-A.txt` hoặc `phieu-B.txt` qua Zalo / Messenger. Nhờ họ gõ trên điện thoại.
2. Không giải thích thêm, không gợi ý cách hỏi, không sửa lỗi gõ.
3. Chép nguyên văn câu trả lời vào file `<mã>.txt` ở thư mục trong bảng, mỗi dòng `số. câu`.
4. Không ghi tên, số điện thoại, địa chỉ; lỡ có trong câu thì thay bằng `[ẩn]`.

## Quy tắc với thư mục `khoa/`

- Câu trả lời (cả hai thư mục) bị `.gitignore` chặn, không lên GitHub.
- Không mở, không tìm kiếm, không đưa vào prompt khi sửa dataset — áp dụng cho cả Claude.
- Nhãn đúng của câu khóa do bạn gắn, hoặc gắn sau khi dataset và model đã chốt.
- Mỗi model chỉ chấm một lần; kết quả không dùng để sửa dataset. Dùng để sửa rồi thì nó hết là test khóa.
- Script sinh dữ liệu chỉ được dùng câu khóa để kiểm tra trùng và chỉ in số lượng, không in nội dung câu.

## Phiếu do AI đóng vai (13/12/2026)

`AI-N2.txt`, `AI-N3.txt`, `AI-N3-kho.txt` (trong `tim_loi/`) và `AI-N4.txt`, `AI-N4-kho.txt` (trong `khoa/`) do subagent Claude gõ theo vai người dùng, chỉ được đưa nội dung phiếu.
**Không phải câu của người dùng thật**: không gọi như vậy trong báo cáo, điểm luôn báo riêng với câu người thật (`N1.txt`…). Hai file trong `khoa/` Claude chưa đọc.
Bản `-kho`: cùng phiếu B, yêu cầu gõ khó như khách thật (sai chính tả, tiếng địa phương, nói vòng, gộp ý); báo điểm thành dòng riêng.
Có người thật gõ thì lưu vào `N2.txt`, `N3.txt`, `N4.txt` như bảng trên.

## Cách chấm bài khóa

`.venv\Scripts\python.exe scripts\run_sheets.py --model <model>` hỏi bot hết phiếu trong `khoa/`, rồi ghi `khoa/cham_<model>.html`.
Người dùng tự mở trang này để chấm (không đưa nội dung cho Claude), bấm "Chép kết quả" để lấy số điểm và số thứ tự câu sai.
Script không in nội dung câu ra màn hình và không cho một model chạy lần hai.
