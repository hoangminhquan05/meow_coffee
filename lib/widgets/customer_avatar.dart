import 'package:cached_network_image/cached_network_image.dart';
import 'package:flutter/material.dart';

import '../models/chat.dart';
import '../theme/app_theme.dart';

/// Ảnh đại diện của khách trong chat; chưa có ảnh thì hiện chữ cái đầu của tên.
class CustomerAvatar extends StatelessWidget {
  final String url;
  final String name;
  final double radius;

  const CustomerAvatar({
    super.key,
    required this.url,
    required this.name,
    this.radius = 24,
  });

  @override
  Widget build(BuildContext context) {
    final letter = Center(
      child: Text(
        name.isEmpty ? 'K' : name.characters.first.toUpperCase(),
        style: const TextStyle(
          fontSize: 16,
          fontWeight: FontWeight.w700,
          color: AppColors.brand,
        ),
      ),
    );
    return Container(
      width: radius * 2,
      height: radius * 2,
      clipBehavior: Clip.antiAlias,
      decoration: const BoxDecoration(
        color: AppColors.soft,
        shape: BoxShape.circle,
      ),
      // Khách tự ghi đường dẫn này nên chỉ tải ảnh từ kho ảnh của app.
      child: url.startsWith('https://res.cloudinary.com/')
          ? CachedNetworkImage(
              imageUrl: chatThumbUrl(url, width: 160),
              fit: BoxFit.cover,
              placeholder: (_, _) => letter,
              errorWidget: (_, _, _) => letter,
            )
          : letter,
    );
  }
}
