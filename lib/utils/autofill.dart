import 'package:flutter/services.dart';

/// Kết thúc "phiên tự điền" của trình duyệt.
///
/// Trên web, Flutter giữ các ô đã nhập (email, mật khẩu…) trong một `<form>`
/// ẩn trên trang để trình duyệt gợi ý lưu mật khẩu – và giữ mãi cho tới khi
/// app gọi hàm này. Gọi ngay sau khi đăng nhập / đăng ký / đổi mật khẩu thành
/// công: trình duyệt được hỏi lưu mật khẩu (nếu người dùng muốn) và form ẩn
/// chứa mật khẩu bị gỡ khỏi trang. Trên Android/iOS cũng là thời điểm đúng
/// để hệ điều hành đề nghị lưu mật khẩu.
void endAutofillSession() => TextInput.finishAutofillContext();
