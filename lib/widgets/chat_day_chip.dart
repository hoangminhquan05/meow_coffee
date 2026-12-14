import 'package:flutter/material.dart';

import '../theme/app_theme.dart';

/// Nhãn ngày giữa các tin (Hôm nay / Hôm qua / dd/MM/yyyy), dùng cho chat shop, chat đơn và trợ lý AI.
class ChatDayChip extends StatelessWidget {
  final String label;

  const ChatDayChip({super.key, required this.label});

  @override
  Widget build(BuildContext context) => Center(
        child: Container(
          margin: const EdgeInsets.symmetric(vertical: 10),
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 3),
          decoration: BoxDecoration(
            color: AppColors.border,
            borderRadius: BorderRadius.circular(999),
          ),
          child: Text(label, style: const TextStyle(fontSize: 11.5, color: AppColors.muted)),
        ),
      );
}
