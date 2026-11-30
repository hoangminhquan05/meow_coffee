import 'package:flutter/material.dart';

import '../theme/app_theme.dart';

/// Banner dự phòng khi chưa có banner nào đang hiện hoặc ảnh banner tải lỗi.
///
/// Không mang nội dung khuyến mãi (trước đây dùng ảnh "Đồng giá 20K" nên khách
/// có thể thấy chương trình đã hết hạn). Nền tím thương hiệu + tên quán, tự co
/// theo khung (trang chủ, danh sách quản lý banner).
class BannerFallback extends StatelessWidget {
  const BannerFallback({super.key});

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: const BoxDecoration(gradient: AppColors.brandGradient),
      child: Stack(
        fit: StackFit.expand,
        children: [
          // Hai vòng tròn mờ trang trí, giống thẻ hồ sơ.
          Positioned(
            right: -30,
            top: -40,
            child: _circle(140),
          ),
          Positioned(
            left: -20,
            bottom: -50,
            child: _circle(110),
          ),
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 12),
            child: FittedBox(
              fit: BoxFit.scaleDown,
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Container(
                    width: 56,
                    height: 56,
                    decoration: BoxDecoration(
                      color: Colors.white.withValues(alpha: 0.18),
                      shape: BoxShape.circle,
                    ),
                    child: const Icon(
                      Icons.coffee,
                      color: Colors.white,
                      size: 30,
                    ),
                  ),
                  const SizedBox(width: 14),
                  const Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        'Meow Coffee',
                        style: TextStyle(
                          color: Colors.white,
                          fontSize: 26,
                          fontWeight: FontWeight.w800,
                          letterSpacing: -0.5,
                        ),
                      ),
                      SizedBox(height: 2),
                      Text(
                        'Hương vị nguyên bản đậm đà',
                        style: TextStyle(
                          color: Colors.white70,
                          fontSize: 14,
                        ),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }

  static Widget _circle(double size) => Container(
        width: size,
        height: size,
        decoration: BoxDecoration(
          color: Colors.white.withValues(alpha: 0.08),
          shape: BoxShape.circle,
        ),
      );
}
