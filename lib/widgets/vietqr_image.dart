import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_svg/flutter_svg.dart';
import 'package:http/http.dart' as http;

import '../theme/app_theme.dart';

/// Ảnh mã VietQR (SVG). Tự tải + giữ trong bộ nhớ theo URL, lỗi thì có nút "Thử lại".
class VietQrImage extends StatefulWidget {
  final String url;
  final double size;

  /// Gọi một lần khi ảnh đã tải xong (ví dụ để mở nút "Đã nhận tiền").
  final VoidCallback? onLoaded;

  const VietQrImage({super.key, required this.url, this.size = 220, this.onLoaded});

  @override
  State<VietQrImage> createState() => _VietQrImageState();
}

class _VietQrImageState extends State<VietQrImage> {
  static final Map<String, Uint8List> _cache = {};
  late Future<Uint8List> _future;

  @override
  void initState() {
    super.initState();
    _future = _load();
  }

  @override
  void didUpdateWidget(covariant VietQrImage old) {
    super.didUpdateWidget(old);
    if (old.url != widget.url) _future = _load();
  }

  Future<Uint8List> _load() async {
    final cached = _cache[widget.url];
    if (cached != null) return _notify(cached);
    final res = await http.get(Uri.parse(widget.url)).timeout(const Duration(seconds: 15));
    final type = res.headers['content-type'] ?? '';
    if (res.statusCode != 200 || !type.contains('svg')) {
      throw StateError('VietQR trả về ${res.statusCode} ($type)');
    }
    return _notify(_cache[widget.url] = res.bodyBytes);
  }

  Uint8List _notify(Uint8List bytes) {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) widget.onLoaded?.call();
    });
    return bytes;
  }

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width: widget.size,
      height: widget.size,
      child: FutureBuilder<Uint8List>(
        future: _future,
        builder: (context, snap) {
          if (snap.hasData) {
            return SvgPicture.memory(snap.data!, fit: BoxFit.contain);
          }
          if (snap.hasError) {
            return Column(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                const Icon(Icons.wifi_off_rounded, size: 40, color: AppColors.danger),
                const SizedBox(height: 8),
                const Text('Không tải được mã QR', style: TextStyle(color: AppColors.danger)),
                TextButton(
                  onPressed: () => setState(() => _future = _load()),
                  child: const Text('Thử lại'),
                ),
              ],
            );
          }
          return const Center(child: CircularProgressIndicator(color: AppColors.brand));
        },
      ),
    );
  }
}
