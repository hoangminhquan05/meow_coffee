import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../core/enums.dart';
import '../models/order.dart';
import '../providers/shop_settings_provider.dart';
import '../theme/app_theme.dart';
import '../utils/formatters.dart';
import 'meow_ui.dart';

/// Nội dung hóa đơn của một đơn (L7) – dùng ở dialog sau thanh toán
/// và màn chi tiết đơn.
class OrderReceiptView extends StatelessWidget {
  final Order order;

  const OrderReceiptView({super.key, required this.order});

  static const _meta = TextStyle(fontSize: 13, color: AppColors.muted);

  @override
  Widget build(BuildContext context) {
    // Tên/địa chỉ/hotline lấy từ Cài đặt quán.
    final shop = context.watch<ShopSettingsProvider>().settings;
    return Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(
          shop.name,
          textAlign: TextAlign.center,
          style: const TextStyle(
            fontSize: 16,
            fontWeight: FontWeight.w800,
            color: AppColors.brand,
          ),
        ),
        const SizedBox(height: 2),
        Text(
          [
            if (shop.address.isNotEmpty) shop.address,
            if (shop.phone.isNotEmpty) 'Hotline: ${shop.phone}',
          ].join('\n'),
          textAlign: TextAlign.center,
          style: const TextStyle(
              fontSize: 12, color: AppColors.muted, height: 1.4),
        ),
        const SizedBox(height: 12),
        // Mã đơn to, dễ đọc khi gọi khách lấy món.
        Container(
          padding: const EdgeInsets.symmetric(vertical: 10),
          decoration: BoxDecoration(
            color: order.isCancelled ? AppColors.dangerSoft : AppColors.soft,
            borderRadius: BorderRadius.circular(12),
          ),
          child: Column(
            children: [
              Text(
                order.isCancelled ? 'Mã đơn · Đã hủy' : 'Mã đơn',
                style: TextStyle(
                  fontSize: 12,
                  fontWeight: FontWeight.w600,
                  color: order.isCancelled ? AppColors.danger : AppColors.muted,
                ),
              ),
              Text(
                order.orderCode,
                style: TextStyle(
                  fontSize: 22,
                  fontWeight: FontWeight.w800,
                  color: order.isCancelled ? AppColors.danger : AppColors.brand,
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 12),
        Text('Loại đơn: ${order.fulfillmentLabel}', style: _meta),
        Text('Thu ngân: ${order.seller?.name ?? ''}', style: _meta),
        Text('Thời gian: ${formatDateTime(order.createdAt)}', style: _meta),
        const Padding(
          padding: EdgeInsets.symmetric(vertical: 10),
          child: Divider(height: 1, color: AppColors.border),
        ),
        for (final item in order.items)
          MeowOrderLine(
            name: item.displayName,
            quantity: item.quantity,
            note: item.note,
            total: formatMoney(item.lineTotal),
          ),
        if (order.note.isNotEmpty) ...[
          const SizedBox(height: 4),
          Text(
            'Ghi chú đơn: ${order.note}',
            style: const TextStyle(
              fontSize: 13,
              fontStyle: FontStyle.italic,
              color: AppColors.inkSlate,
            ),
          ),
        ],
        const Padding(
          padding: EdgeInsets.symmetric(vertical: 10),
          child: Divider(height: 1, color: AppColors.border),
        ),
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            const Text(
              'Tổng cộng',
              style: TextStyle(
                fontSize: 14,
                fontWeight: FontWeight.w700,
                color: AppColors.ink,
              ),
            ),
            Text(
              formatMoney(order.total),
              style: const TextStyle(
                fontSize: 18,
                fontWeight: FontWeight.w800,
                color: AppColors.brand,
              ),
            ),
          ],
        ),
        const SizedBox(height: 4),
        Text('Thanh toán: ${order.paymentMethod.label}', style: _meta),
        if (order.paymentMethod == PaymentMethod.vietqr &&
            order.paymentRef != null)
          Text('Nội dung CK: ${order.paymentRef}', style: _meta),
        if (order.isCancelled) ...[
          const SizedBox(height: 10),
          MeowNotice(
            'Đã hủy bởi ${order.cancelledBy?.name ?? ''} lúc '
            '${formatDateTime(order.cancelledAt)}\n'
            'Lý do: ${order.cancelReason ?? ''}',
          ),
        ],
      ],
    );
  }
}
