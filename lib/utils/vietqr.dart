import '../config/env_config.dart';

/// Link ảnh mã VietQR đã điền sẵn số tiền + nội dung chuyển khoản.
///
/// VietQR hiện chỉ trả ảnh SVG (đuôi .jpg/.png bị chuyển hướng sang .svg), và
/// bước chuyển hướng từ `api.vietqr.io` không có header CORS nên bản web bị
/// chặn. Vì vậy luôn gọi thẳng `img.vietqr.io` với đuôi `.svg`.
String buildVietQrUrl({required int amount, required String content}) {
  final base = EnvConfig.vietQrApiBaseUrl
      .replaceAll(RegExp(r'/$'), '')
      .replaceFirst('://api.vietqr.io', '://img.vietqr.io');
  return '$base/${EnvConfig.vietQrBankBin}-${EnvConfig.vietQrAccountNumber}'
      '-${EnvConfig.vietQrTemplateId}.svg'
      '?accountName=${Uri.encodeComponent(EnvConfig.vietQrAccountName)}'
      '&amount=$amount&addInfo=${Uri.encodeComponent(content)}';
}
