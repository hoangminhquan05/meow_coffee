import 'dart:async';

import 'package:flutter/material.dart';

import '../theme/app_theme.dart';

/// Banner báo trong app (đơn mới, tin nhắn mới) trượt từ trên xuống rồi tự ẩn.
///
/// Tách khỏi hàng đợi SnackBar ở đáy màn hình: báo động không còn chặn các
/// thông báo thao tác ("Đã giao xong…", lỗi…) và không đè lên nút chính / ô
/// nhập chat. Mỗi lúc chỉ một banner; banner mới thay banner cũ.
class InAppBanner {
  InAppBanner._();

  static OverlayEntry? _entry;
  static GlobalKey<_BannerViewState>? _key;

  static void show(
    OverlayState overlay, {
    required IconData icon,
    required String title,
    String? body,
    String actionLabel = 'Xem',
    VoidCallback? onOpen,
    Duration duration = const Duration(seconds: 6),
  }) {
    _removeNow();
    final key = GlobalKey<_BannerViewState>();
    final entry = OverlayEntry(
      builder: (_) => _BannerView(
        key: key,
        icon: icon,
        title: title,
        body: body,
        actionLabel: actionLabel,
        duration: duration,
        onOpen: onOpen == null
            ? null
            : () {
                hide();
                onOpen();
              },
        onGone: () {
          if (identical(_key, key)) _removeNow();
        },
      ),
    );
    _entry = entry;
    _key = key;
    overlay.insert(entry);
  }

  /// Ẩn banner đang hiện (có hiệu ứng trượt lên).
  static void hide() {
    final state = _key?.currentState;
    if (state != null) {
      state.dismiss();
    } else {
      _removeNow();
    }
  }

  static void _removeNow() {
    _entry?.remove();
    _entry = null;
    _key = null;
  }
}

class _BannerView extends StatefulWidget {
  final IconData icon;
  final String title;
  final String? body;
  final String actionLabel;
  final Duration duration;
  final VoidCallback? onOpen;
  final VoidCallback onGone;

  const _BannerView({
    super.key,
    required this.icon,
    required this.title,
    required this.body,
    required this.actionLabel,
    required this.duration,
    required this.onOpen,
    required this.onGone,
  });

  @override
  State<_BannerView> createState() => _BannerViewState();
}

class _BannerViewState extends State<_BannerView>
    with SingleTickerProviderStateMixin {
  late final AnimationController _anim = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 220),
    reverseDuration: const Duration(milliseconds: 180),
  );
  late final Animation<Offset> _slide = Tween(
    begin: const Offset(0, -1.2),
    end: Offset.zero,
  ).animate(CurvedAnimation(parent: _anim, curve: Curves.easeOutCubic));
  Timer? _timer;
  bool _leaving = false;

  @override
  void initState() {
    super.initState();
    _anim.forward();
    _timer = Timer(widget.duration, dismiss);
  }

  @override
  void dispose() {
    _timer?.cancel();
    _anim.dispose();
    super.dispose();
  }

  Future<void> dismiss() async {
    if (_leaving || !mounted) return;
    _leaving = true;
    _timer?.cancel();
    await _anim.reverse();
    widget.onGone();
  }

  @override
  Widget build(BuildContext context) {
    final body = widget.body;
    return Positioned(
      top: 0,
      left: 0,
      right: 0,
      child: SafeArea(
        bottom: false,
        child: SlideTransition(
          position: _slide,
          child: Align(
            alignment: Alignment.topCenter,
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 560),
              child: Padding(
                padding: const EdgeInsets.fromLTRB(12, 8, 12, 0),
                child: Dismissible(
                  key: const ValueKey('in-app-banner'),
                  direction: DismissDirection.up,
                  onDismissed: (_) {
                    _leaving = true;
                    _timer?.cancel();
                    widget.onGone();
                  },
                  child: Semantics(
                    liveRegion: true,
                    container: true,
                    child: Material(
                      color: AppColors.ink,
                      elevation: 8,
                      shadowColor: Colors.black38,
                      borderRadius: BorderRadius.circular(16),
                      clipBehavior: Clip.antiAlias,
                      child: InkWell(
                        onTap: widget.onOpen,
                        child: Padding(
                          padding: const EdgeInsets.fromLTRB(14, 12, 6, 12),
                          child: Row(
                            children: [
                              Container(
                                width: 36,
                                height: 36,
                                decoration: BoxDecoration(
                                  color: AppColors.brand,
                                  borderRadius: BorderRadius.circular(10),
                                ),
                                child: Icon(
                                  widget.icon,
                                  color: Colors.white,
                                  size: 20,
                                ),
                              ),
                              const SizedBox(width: 12),
                              Expanded(
                                child: Column(
                                  mainAxisSize: MainAxisSize.min,
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(
                                      widget.title,
                                      maxLines: 1,
                                      overflow: TextOverflow.ellipsis,
                                      style: const TextStyle(
                                        color: Colors.white,
                                        fontWeight: FontWeight.w800,
                                        fontSize: 14,
                                      ),
                                    ),
                                    if (body != null && body.isNotEmpty)
                                      Text(
                                        body,
                                        maxLines: 2,
                                        overflow: TextOverflow.ellipsis,
                                        style: const TextStyle(
                                          color: Color(0xFFD9D3E6),
                                          fontSize: 13,
                                          height: 1.3,
                                        ),
                                      ),
                                  ],
                                ),
                              ),
                              if (widget.onOpen != null)
                                TextButton(
                                  onPressed: widget.onOpen,
                                  style: TextButton.styleFrom(
                                    foregroundColor: AppColors.purple80,
                                  ),
                                  child: Text(
                                    widget.actionLabel,
                                    style: const TextStyle(
                                      fontWeight: FontWeight.w800,
                                    ),
                                  ),
                                ),
                              IconButton(
                                tooltip: 'Đóng',
                                onPressed: dismiss,
                                icon: const Icon(
                                  Icons.close_rounded,
                                  color: Color(0xFFB9B1C9),
                                  size: 18,
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                    ),
                  ),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
