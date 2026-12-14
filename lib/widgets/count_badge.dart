import 'dart:async';

import 'package:flutter/material.dart';

import '../theme/app_theme.dart';

/// Số đỏ nhỏ (tin chưa đọc, việc cần xử lý). 0 → ẩn.
class CountBadge extends StatelessWidget {
  final int count;

  /// Bỏ trống → chỉ hiện số, không gắn lên gì.
  final Widget? child;

  const CountBadge({super.key, required this.count, this.child});

  @override
  Widget build(BuildContext context) => Badge(
        isLabelVisible: count > 0,
        backgroundColor: AppColors.danger,
        label: Text(count > 99 ? '99+' : '$count'),
        child: child,
      );
}

/// [CountBadge] lấy số realtime từ [watch] (gọi một lần khi hiện).
/// Chưa tải xong hoặc lỗi → không hiện số.
class LiveCountBadge extends StatefulWidget {
  final Stream<int> Function() watch;
  final Widget? child;

  const LiveCountBadge({super.key, required this.watch, this.child});

  @override
  State<LiveCountBadge> createState() => _LiveCountBadgeState();
}

class _LiveCountBadgeState extends State<LiveCountBadge> {
  late final StreamSubscription<int> _sub;
  int _count = 0;

  @override
  void initState() {
    super.initState();
    _sub = widget.watch().listen(
      (n) => setState(() => _count = n),
      onError: (Object e) {
        debugPrint('LiveCountBadge error: $e');
        setState(() => _count = 0);
      },
    );
  }

  @override
  void dispose() {
    _sub.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => CountBadge(count: _count, child: widget.child);
}
