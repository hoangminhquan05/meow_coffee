import 'dart:io';

import 'package:flutter/services.dart';
import 'package:path_provider/path_provider.dart';

const _downloadsChannel = MethodChannel('com.example.meow_coffee/downloads');

/// Android: lưu vào Downloads qua MainActivity.
/// iOS: lưu vào Documents của app. Info.plist bật UIFileSharingEnabled +
/// LSSupportsOpeningDocumentsInPlace nên file hiện trong app Tệp
/// (Trên iPhone › Meow Coffee). iOS không có sẵn thư mục Downloads của app:
/// ghi thẳng vào đó báo PathNotFoundException (iPhone thật 15/12/2026).
/// Nơi khác (hoặc Android lưu không được): thư mục Downloads, không có thì
/// Documents của app; thư mục chưa có thì tạo.
/// Trả về chỗ đã lưu để báo cho người dùng.
Future<String> saveDownload(
  Uint8List bytes, {
  required String fileName,
  required String mimeType,
}) async {
  if (Platform.isAndroid) {
    final savedPath = await _downloadsChannel.invokeMethod<String>(
      'saveToDownloads',
      {'fileName': fileName, 'mimeType': mimeType, 'bytes': bytes},
    );
    if (savedPath != null && savedPath.isNotEmpty) return savedPath;
  }
  if (Platform.isIOS) {
    final dir = await getApplicationDocumentsDirectory();
    await File('${dir.path}/$fileName').writeAsBytes(bytes);
    return '$fileName (app Tệp › Trên iPhone › Meow Coffee)';
  }
  final dir = await getDownloadsDirectory() ?? await getApplicationDocumentsDirectory();
  await dir.create(recursive: true);
  final file = File('${dir.path}/$fileName');
  await file.writeAsBytes(bytes);
  return file.path;
}
