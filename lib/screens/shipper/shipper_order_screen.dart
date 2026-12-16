import 'dart:async';

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/enums.dart';
import '../../models/chat.dart';
import '../../models/order.dart';
import '../../models/shipper_status.dart';
import '../../providers/session_provider.dart';
import '../../providers/shop_settings_provider.dart';
import '../../services/online_order_service.dart';
import '../../services/shipper_order_service.dart';
import '../../services/shipper_service.dart';
import '../../theme/app_theme.dart';
import '../../utils/formatters.dart';
import '../../utils/launchers.dart';
import '../../widgets/chat_buttons.dart';
import '../../widgets/delivery_route_map.dart';
import '../../widgets/meow_ui.dart';
import '../../widgets/reason_sheet.dart';
import '../online/my_orders_screen.dart' show StatusChip;

/// Chi tiết đơn shipper đang giữ: Gọi, Chỉ đường, Đã lấy hàng, Đã đến nơi,
/// Đã giao (xác nhận đã thu tiền), Giao không thành công (O29).
/// Bản đồ vẽ đường đi xe máy ngay trong app (chưa lấy hàng: qua quán rồi tới
/// khách); nút "Chỉ đường" vẫn mở Google Maps để dẫn đường bằng giọng nói.
class ShipperOrderScreen extends StatefulWidget {
  final String orderId;

  const ShipperOrderScreen({super.key, required this.orderId});

  @override
  State<ShipperOrderScreen> createState() => _ShipperOrderScreenState();
}

class _ShipperOrderScreenState extends State<ShipperOrderScreen> {
  late final Stream<Order?> _stream = ShipperOrderService.watchOrder(widget.orderId);

  /// Vị trí của chính shipper (app gửi 30 giây một lần khi đang trong ca) → điểm đầu đường đi.
  late final Stream<ShipperStatus?> _me = () {
    final uid = context.read<SessionProvider>().uid;
    return uid.isEmpty ? Stream<ShipperStatus?>.value(null) : ShipperService.watchMine(uid);
  }();
  Timer? _ticker;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    // Đếm lùi thời gian chờ trước khi được báo giao thất bại.
    _ticker = Timer.periodic(const Duration(seconds: 15), (_) {
      if (mounted) setState(() {});
    });
  }

  @override
  void dispose() {
    _ticker?.cancel();
    super.dispose();
  }

  void _toast(String m) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(m)));
  }

  Future<void> _run(Future<void> Function() action, {String? done}) async {
    if (_busy) return;
    setState(() => _busy = true);
    try {
      await action();
      if (done != null) _toast(done);
    } on OnlineOrderError catch (e) {
      _toast(e.message);
    } catch (e) {
      _toast('Lỗi: $e');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _call(Order o) async {
    final phone = o.delivery?.receiverPhone ?? '';
    if (phone.isEmpty) return _toast('Đơn không có số điện thoại');
    final opened = await openDialer(phone);
    if (!opened) _toast('Không mở được trình gọi điện');
    // Ghi số lần gọi (điều kiện báo giao thất bại).
    try {
      await ShipperOrderService.called(o.id);
    } on OnlineOrderError catch (e) {
      _toast(e.message);
    }
  }

  Future<void> _delivered(Order o) async {
    final collect = o.amountToCollect;
    final ok = await showMeowConfirmDialog(
      context,
      title: collect > 0 ? 'Đã thu ${formatMoney(collect)}?' : 'Xác nhận đã giao',
      message: collect > 0
          ? 'Xác nhận bạn đã nhận đủ ${formatMoney(collect)} tiền mặt của khách. '
              'Số tiền này được cộng vào tiền COD bạn đang giữ.'
          : 'Đơn đã thanh toán trước, không thu thêm tiền.',
      confirmLabel: collect > 0 ? 'Đã thu ${formatMoney(collect)}' : 'Đã giao',
      isDanger: false,
      icon: Icons.check_circle_outline_rounded,
    );
    if (!ok || !mounted) return;
    await _run(() => ShipperOrderService.delivered(o.id, collected: collect > 0),
        done: 'Đã giao xong ${o.orderCode}');
    if (mounted) Navigator.of(context).maybePop();
  }

  Future<void> _failed(Order o) async {
    final reason = await showReasonSheet(
      context,
      title: 'Giao không thành công',
      reasons: ShipperOrderService.failReasons,
      confirmLabel: 'Báo giao thất bại',
      message: 'Mang đơn về quán. Quán sẽ quyết định giao lại hoặc hủy đơn.',
    );
    if (reason == null || !mounted) return;
    await _run(
      () => ShipperOrderService.failed(o.id, reason),
      done: 'Đã báo giao thất bại',
    );
    if (mounted) Navigator.of(context).maybePop();
  }

  @override
  Widget build(BuildContext context) {
    final uid = context.read<SessionProvider>().uid;
    final fail = context.watch<ShopSettingsProvider>().settings.deliveryFailure;
    return Scaffold(
      appBar: const MeowHeader(title: 'Chi tiết đơn giao'),
      body: StreamBuilder<Order?>(
        stream: _stream,
        builder: (context, snap) {
          if (snap.hasError) {
            return const MeowEmptyState(
              icon: Icons.lock_outline_rounded,
              title: 'Đơn này không còn do bạn giao',
            );
          }
          if (!snap.hasData) {
            return const Center(child: CircularProgressIndicator(color: AppColors.brand));
          }
          final o = snap.data;
          if (o == null) {
            return const MeowEmptyState(
              icon: Icons.receipt_long_outlined,
              title: 'Không tìm thấy đơn',
            );
          }
          final mine = o.delivery?.shipper?.id == uid;
          // Đơn đã giao xong (mở từ tab Lịch sử): chỉ xem.
          final done = o.status == OrderStatus.completed;
          final d = o.delivery;
          final collect = o.amountToCollect;
          final now = DateTime.now();
          final calls = d?.callAttempts.length ?? 0;
          final waitLeft = ShipperOrderService.minutesLeft(d?.arrivedAt, fail.waitMinutes, now);
          final canFail = d?.arrivedAt != null && waitLeft == 0 && calls >= fail.minCallAttempts;

          return ListView(
            padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
            children: [
              MeowCard(
                child: Row(
                  children: [
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const Text('Mã đơn',
                              style: TextStyle(fontSize: 12, color: AppColors.muted)),
                          Text(o.orderCode,
                              style: const TextStyle(
                                  fontSize: 16,
                                  fontWeight: FontWeight.w800,
                                  color: AppColors.brand)),
                        ],
                      ),
                    ),
                    StatusChip(status: o.status),
                  ],
                ),
              ),
              if (!mine) ...[
                const SizedBox(height: 12),
                const MeowNotice('Đơn này đã được quán chuyển cho shipper khác.', warning: true),
              ],
              const SizedBox(height: 12),
              MeowCard(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(d?.receiverName ?? '', style: meowSectionStyle),
                    Text(d?.receiverPhone ?? '', style: const TextStyle(color: AppColors.muted)),
                    const SizedBox(height: 8),
                    Text(d?.addressText ?? '', style: const TextStyle(height: 1.35)),
                    if ((d?.note ?? '').isNotEmpty)
                      Text('Ghi chú địa chỉ: ${d!.note}',
                          style: const TextStyle(color: AppColors.muted, height: 1.35)),
                    if (o.note.isNotEmpty)
                      Text('Ghi chú đơn: ${o.note}',
                          style: const TextStyle(color: AppColors.muted, height: 1.35)),
                    const SizedBox(height: 12),
                    Row(
                      children: [
                        Expanded(
                          child: MeowPrimaryButton(
                            label: calls > 0 ? 'Gọi ($calls)' : 'Gọi',
                            icon: Icons.call_rounded,
                            solidColor: AppColors.success,
                            onPressed: mine &&
                                    (o.status == OrderStatus.delivering ||
                                        o.status == OrderStatus.ready)
                                ? () => _call(o)
                                : null,
                          ),
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          child: MeowSecondaryButton(
                            label: 'Chỉ đường',
                            icon: Icons.directions_rounded,
                            onPressed: done || d?.location == null
                                ? null
                                : () => openDirections(d!.location!),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 8),
                    SizedBox(
                      width: double.infinity,
                      child: ChatActionButton(
                        label: orderChatOpen(o) ? 'Nhắn khách' : 'Xem tin nhắn với khách',
                        chat: ChatRef.order(o.id),
                        onPressed: mine ? () => ChatNav.orderChat(context, o) : null,
                      ),
                    ),
                  ],
                ),
              ),
              if (d?.location != null) ...[
                const SizedBox(height: 12),
                StreamBuilder<ShipperStatus?>(
                  stream: _me,
                  builder: (context, me) => DeliveryRouteMap(
                    customer: d!.location!,
                    shop: context.watch<ShopSettingsProvider>().settings.location,
                    shipper: mine && !done ? me.data?.location : null,
                    viaShop: o.status == OrderStatus.ready && d.pickedUpAt == null,
                    showRoute: mine &&
                        (o.status == OrderStatus.ready || o.status == OrderStatus.delivering),
                  ),
                ),
              ],
              const SizedBox(height: 12),
              MeowCard(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('Món', style: meowSectionStyle),
                    const SizedBox(height: 4),
                    for (final i in o.items)
                      MeowOrderLine(
                        name: i.displayName,
                        quantity: i.quantity,
                        note: i.note,
                        total: formatMoney(i.lineTotal),
                      ),
                    const Divider(height: 20),
                    for (final f in o.extraFees)
                      Text('${f.label}: ${formatMoney(f.amount)}'),
                    Text('Tổng đơn: ${formatMoney(o.total)}'),
                    const SizedBox(height: 4),
                    if (done) ...[
                      Text(
                        o.codAmount > 0
                            ? 'Đã thu của khách: ${formatMoney(o.codAmount)}'
                            : 'Đã thanh toán trước – không thu tiền',
                        style: TextStyle(
                          fontWeight: FontWeight.w800,
                          fontSize: 16,
                          color: o.codAmount > 0 ? AppColors.warning : AppColors.success,
                        ),
                      ),
                      if (o.codAmount > 0)
                        Text(
                          o.codSettled ? 'Đã nộp tiền cho quán' : 'Chưa nộp tiền cho quán',
                          style: TextStyle(
                            fontWeight: FontWeight.w700,
                            color: o.codSettled ? AppColors.success : AppColors.warning,
                          ),
                        ),
                    ] else
                      Text(
                        collect > 0
                            ? 'Thu của khách: ${formatMoney(collect)}'
                            : 'Đã thanh toán trước – không thu tiền',
                        style: TextStyle(
                          fontWeight: FontWeight.w800,
                          fontSize: 16,
                          color: collect > 0 ? AppColors.warning : AppColors.success,
                        ),
                      ),
                  ],
                ),
              ),
              if (done) ...[
                const SizedBox(height: 12),
                MeowCard(
                  padding: const EdgeInsets.all(16),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Text('Thời gian', style: meowSectionStyle),
                      const SizedBox(height: 6),
                      for (final (label, at) in [
                        ('Nhận đơn', d?.assignedAt),
                        ('Lấy hàng', d?.pickedUpAt),
                        ('Đến nơi', d?.arrivedAt),
                        ('Giao xong', d?.deliveredAt),
                      ])
                        if (at != null)
                          Padding(
                            padding: const EdgeInsets.symmetric(vertical: 2),
                            child: Row(
                              children: [
                                Expanded(child: Text(label)),
                                Text(formatDateTime(at),
                                    style: const TextStyle(color: AppColors.muted)),
                              ],
                            ),
                          ),
                      if (calls > 0)
                        Text('Đã gọi khách $calls lần',
                            style: const TextStyle(color: AppColors.muted)),
                    ],
                  ),
                ),
              ],
              const SizedBox(height: 16),
              if (mine && o.status == OrderStatus.ready)
                MeowPrimaryButton(
                  label: 'Đã lấy hàng',
                  icon: Icons.inventory_2_outlined,
                  isLoading: _busy,
                  onPressed: _busy
                      ? null
                      : () => _run(() => ShipperOrderService.pickedUp(o.id), done: 'Bắt đầu giao'),
                ),
              if (mine && o.status == OrderStatus.delivering)
                MeowCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      if (d?.arrivedAt == null)
                        MeowSecondaryButton(
                          label: 'Đã đến nơi',
                          icon: Icons.flag_outlined,
                          onPressed: _busy ? null : () => _run(() => ShipperOrderService.arrived(o.id)),
                        )
                      else
                        Text('Đến nơi lúc ${formatDateTime(d!.arrivedAt).split(' ').last}',
                            textAlign: TextAlign.center,
                            style: const TextStyle(color: AppColors.muted)),
                      const SizedBox(height: 10),
                      MeowPrimaryButton(
                        label: collect > 0 ? 'Đã giao · thu ${formatMoney(collect)}' : 'Đã giao',
                        icon: Icons.check_circle_rounded,
                        isLoading: _busy,
                        // Phải bấm "Đã đến nơi" trước (Worker cũng chặn).
                        onPressed: _busy || d?.arrivedAt == null ? null : () => _delivered(o),
                      ),
                      const SizedBox(height: 10),
                      MeowSecondaryButton(
                        label: 'Giao không thành công',
                        icon: Icons.report_gmailerrorred_rounded,
                        textColor: AppColors.danger,
                        backgroundColor: AppColors.dangerSoft,
                        borderColor: const Color(0xFFFECDD3),
                        onPressed: canFail && !_busy ? () => _failed(o) : null,
                      ),
                      if (!canFail)
                        Padding(
                          padding: const EdgeInsets.only(top: 6),
                          child: Text(
                            d?.arrivedAt == null
                                ? 'Bấm "Đã đến nơi" khi tới địa chỉ khách.'
                                : 'Báo giao thất bại được sau khi ${[
                                    if (waitLeft > 0) 'chờ thêm $waitLeft phút',
                                    if (calls < fail.minCallAttempts)
                                      'gọi khách thêm ${fail.minCallAttempts - calls} lần',
                                  ].join(' và ')}.',
                            textAlign: TextAlign.center,
                            style: const TextStyle(fontSize: 12, color: AppColors.muted),
                          ),
                        ),
                    ],
                  ),
                ),
            ],
          );
        },
      ),
    );
  }
}
