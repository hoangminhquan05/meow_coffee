import 'dart:async';

import 'package:cloud_firestore/cloud_firestore.dart' hide Order;
import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:provider/provider.dart';

import '../../core/enums.dart';
import '../../core/firestore_paths.dart';
import '../../models/chat.dart';
import '../../models/order.dart';
import '../../models/product.dart';
import '../../providers/customer_cart_provider.dart';
import '../../providers/session_provider.dart';
import '../../services/chat_service.dart';
import '../../services/online_order_service.dart';
import '../../services/order_service.dart';
import '../../services/route_service.dart';
import '../../services/tracking_service.dart';
import '../../theme/app_theme.dart';
import '../../utils/formatters.dart';
import '../../utils/vietqr.dart';
import '../../widgets/chat_buttons.dart';
import '../../widgets/map_location_picker.dart' show osmTileLayer, mapAttribution;
import '../../widgets/meow_ui.dart';
import '../../widgets/reason_sheet.dart';
import '../../widgets/vietqr_image.dart';
import '../staff/online_orders_screen.dart' show timeAgo;
import 'my_orders_screen.dart' show StatusChip, statusColor;

/// Chi tiết đơn online của khách (bước 5): các bước trạng thái, mã VietQR +
/// đếm ngược, hủy khi quán chưa xác nhận (O15), đặt lại.
class CustomerOrderDetailScreen extends StatefulWidget {
  final String orderId;

  const CustomerOrderDetailScreen({super.key, required this.orderId});

  @override
  State<CustomerOrderDetailScreen> createState() => _CustomerOrderDetailScreenState();
}

class _CustomerOrderDetailScreenState extends State<CustomerOrderDetailScreen> {
  // Broadcast vì có 2 nơi nghe: StreamBuilder và bộ theo dõi đổi trạng thái.
  late final Stream<Order?> _stream =
      OrderService.watchOrder(widget.orderId).asBroadcastStream();
  late final StreamSubscription<Order?> _paidWatcher;
  Timer? _ticker;
  bool _busy = false;
  OrderStatus? _lastStatus;

  @override
  void initState() {
    super.initState();
    // Tiền về (SePay) → đơn đổi từ "Chờ thanh toán" sang "Chờ xác nhận": báo khách.
    _paidWatcher = _stream.listen((o) {
      if (o == null) return;
      final prev = _lastStatus;
      _lastStatus = o.status;
      if (!mounted || prev == null || prev == o.status) return;
      if (prev == OrderStatus.awaitingPayment && o.status == OrderStatus.pending) {
        _toast('Thanh toán thành công – chờ quán xác nhận đơn');
      } else if (prev == OrderStatus.awaitingPayment && o.status == OrderStatus.cancelled) {
        _toast('Đơn đã hủy vì quá hạn thanh toán');
      }
    });
    // Cập nhật đồng hồ đếm ngược thanh toán.
    _ticker = Timer.periodic(const Duration(seconds: 1), (_) {
      if (mounted) setState(() {});
    });
  }

  @override
  void dispose() {
    _paidWatcher.cancel();
    _ticker?.cancel();
    super.dispose();
  }

  void _toast(String m) =>
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(m)));

  Future<void> _cancel(Order order) async {
    final reason = await showReasonSheet(
      context,
      title: 'Lý do hủy đơn',
      reasons: customerCancelReasons,
      confirmLabel: 'Xác nhận hủy đơn',
      cancelLabel: 'Không hủy',
    );
    if (reason == null || !mounted) return;
    setState(() => _busy = true);
    try {
      await OnlineOrderService.cancel(order.id, reason);
      _toast('Đã hủy đơn ${order.orderCode}');
    } on OnlineOrderError catch (e) {
      _toast(e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  /// Thêm lại các món của đơn vào giỏ theo giá hiện tại; báo món không còn bán.
  Future<void> _reorder(Order order) async {
    final cart = context.read<CustomerCartProvider>();
    setState(() => _busy = true);
    try {
      final ids = order.items.map((i) => i.productId).toSet().toList();
      final col = FirebaseFirestore.instance.collection(FsCollections.products);
      final docs = await Future.wait(ids.map((id) => col.doc(id).get()));
      final products = {
        for (final d in docs)
          if (d.exists) d.id: Product.fromDoc(d),
      };
      final skipped = <String>[];
      var added = 0;
      for (final item in order.items) {
        final p = products[item.productId];
        if (p == null ||
            !p.isAvailable ||
            !p.prices.containsKey(item.size) ||
            !p.serves(item.temperature)) {
          skipped.add(item.displayName);
          continue;
        }
        cart.add(
          p,
          size: item.size,
          quantity: item.quantity,
          note: item.note,
          temperature: item.temperature,
        );
        added++;
      }
      if (!mounted) return;
      if (added == 0) {
        _toast('Các món trong đơn đều không còn bán');
        return;
      }
      _toast(skipped.isEmpty
          ? 'Đã thêm $added món vào giỏ'
          : 'Đã thêm $added món. Không còn bán: ${skipped.join(', ')}');
      Navigator.pushNamed(context, '/online_cart');
    } catch (e) {
      _toast(e is StateError ? e.message : 'Lỗi đặt lại: $e');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: const MeowHeader(title: 'Chi tiết đơn'),
      body: StreamBuilder<Order?>(
        stream: _stream,
        builder: (context, snap) {
          if (snap.hasError) {
            return Center(
              child: Text('Lỗi tải đơn: ${snap.error}',
                  style: const TextStyle(color: AppColors.danger)),
            );
          }
          if (!snap.hasData && snap.connectionState == ConnectionState.waiting) {
            return const Center(child: CircularProgressIndicator(color: AppColors.brand));
          }
          final order = snap.data;
          if (order == null) return const Center(child: Text('Không tìm thấy đơn'));

          return ListView(
            padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
            children: [
              MeowCard(
                padding: const EdgeInsets.all(16),
                child: Row(
                  children: [
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const Text('Mã đơn',
                              style: TextStyle(fontSize: 12, color: AppColors.muted)),
                          Text(order.orderCode,
                              style: const TextStyle(
                                  fontSize: 16,
                                  fontWeight: FontWeight.w800,
                                  color: AppColors.brand)),
                          Text('Đặt lúc ${formatDateTime(order.createdAt)}',
                              style: const TextStyle(fontSize: 12, color: AppColors.muted)),
                        ],
                      ),
                    ),
                    StatusChip(status: order.status),
                  ],
                ),
              ),
              const SizedBox(height: 12),
              if (order.status == OrderStatus.awaitingPayment) ...[
                _VietQrPanel(order: order),
                const SizedBox(height: 12),
              ],
              if (order.status == OrderStatus.cancelled) ...[
                _CancelledBox(order: order),
                const SizedBox(height: 12),
              ],
              if (order.refund?.required == true) ...[
                RefundNotice(
                  refund: order.refund!,
                  // Khách gửi số tài khoản qua chat Meow Coffee (O32).
                  onSendBankInfo: () => ChatNav.shopAsCustomer(
                    context,
                    attach: OrderCard.of(order),
                    draft: ChatService.refundDraft(order),
                  ),
                ),
                const SizedBox(height: 12),
              ],
              _Timeline(order: order),
              const SizedBox(height: 12),
              if (order.status == OrderStatus.delivering) ...[
                _ShipperMapCard(key: ValueKey('map-${order.id}'), order: order),
                const SizedBox(height: 12),
              ],
              _DeliveryCard(order: order),
              const SizedBox(height: 12),
              _ChatButtons(order: order),
              const SizedBox(height: 12),
              _ItemsCard(order: order),
              const SizedBox(height: 16),
              if (order.status.customerCanCancel)
                MeowSecondaryButton(
                  label: _busy ? 'Đang hủy…' : 'Hủy đơn',
                  icon: Icons.cancel_outlined,
                  textColor: AppColors.danger,
                  backgroundColor: AppColors.dangerSoft,
                  borderColor: const Color(0xFFFECDD3),
                  onPressed: _busy ? null : () => _cancel(order),
                )
              else if (order.status.isActive)
                const MeowCard(
                  child: Text(
                    'Quán đã xác nhận đơn. Muốn hủy hoặc đổi món, vui lòng nhắn Meow Coffee.',
                    textAlign: TextAlign.center,
                    style: TextStyle(fontSize: 13, color: AppColors.muted),
                  ),
                )
              else
                MeowPrimaryButton(
                  label: 'Đặt lại',
                  icon: Icons.replay_rounded,
                  isLoading: _busy,
                  onPressed: _busy ? null : () => _reorder(order),
                ),
            ],
          );
        },
      ),
    );
  }
}

class _VietQrPanel extends StatelessWidget {
  final Order order;

  const _VietQrPanel({required this.order});

  @override
  Widget build(BuildContext context) {
    final expires = order.paymentExpiresAt;
    final left = expires?.difference(DateTime.now());
    final expired = left != null && left.isNegative;
    String mmss(Duration d) =>
        '${d.inMinutes.toString().padLeft(2, '0')}:${(d.inSeconds % 60).toString().padLeft(2, '0')}';
    // Thiếu cấu hình VietQR trong .env → báo rõ thay vì sập màn.
    String? qrUrl;
    String? qrError;
    try {
      qrUrl = buildVietQrUrl(amount: order.total, content: order.transferContent);
    } on StateError catch (e) {
      qrError = e.message;
    }

    return MeowCard(
      padding: const EdgeInsets.all(16),
      borderColor: AppColors.warning,
      child: Column(
        children: [
          const Text('Quét mã để thanh toán', style: meowSectionStyle),
          const SizedBox(height: 4),
          Text(
            expired
                ? 'Đã hết hạn thanh toán – đơn sẽ tự hủy'
                : left == null
                    ? ''
                    : 'Còn ${mmss(left)} để chuyển khoản',
            style: TextStyle(
              fontWeight: FontWeight.w700,
              color: expired ? AppColors.danger : AppColors.warning,
            ),
          ),
          if (!expired) ...[
            const SizedBox(height: 10),
            SizedBox(
              width: 220,
              height: 220,
              child: qrUrl == null
                  ? Center(
                      child: Text(qrError ?? 'Không tạo được mã QR',
                          textAlign: TextAlign.center,
                          style: const TextStyle(color: AppColors.danger)),
                    )
                  : VietQrImage(url: qrUrl),
            ),
            const SizedBox(height: 8),
            Text(formatMoney(order.total),
                style: const TextStyle(
                    fontSize: 18, fontWeight: FontWeight.w800, color: AppColors.brand)),
            SelectableText('Nội dung: ${order.transferContent}',
                style: const TextStyle(fontWeight: FontWeight.w600)),
            const SizedBox(height: 6),
            const Text(
              'Giữ nguyên số tiền và nội dung khi chuyển khoản. Đơn tự chuyển sang '
              '"Chờ xác nhận" khi quán nhận được tiền.',
              textAlign: TextAlign.center,
              style: TextStyle(fontSize: 12, color: AppColors.muted),
            ),
          ],
        ],
      ),
    );
  }
}

class _CancelledBox extends StatelessWidget {
  final Order order;

  const _CancelledBox({required this.order});

  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(
          color: AppColors.dangerSoft,
          borderRadius: BorderRadius.circular(12),
        ),
        child: Text(
          'Đơn đã hủy lúc ${formatDateTime(order.cancelledAt)}'
          '${order.cancelReason != null ? '\nLý do: ${order.cancelReason}' : ''}',
          style: const TextStyle(color: AppColors.danger, height: 1.4),
        ),
      );
}

/// Thông tin hoàn tiền cho đơn đã trả trước (dùng cho cả khách và NV).
/// Có `onSendBankInfo` (màn của khách) → nút gửi số tài khoản qua chat.
class RefundNotice extends StatelessWidget {
  final OrderRefund refund;
  final VoidCallback? onSendBankInfo;

  const RefundNotice({super.key, required this.refund, this.onSendBankInfo});

  @override
  Widget build(BuildContext context) {
    final done = refund.done;
    final ask = !done && onSendBankInfo != null;
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: done ? const Color(0xFFECFDF5) : const Color(0xFFFFF7ED),
        borderRadius: BorderRadius.circular(12),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(
            done
                ? 'Quán đã hoàn ${formatMoney(refund.amount)} lúc ${formatDateTime(refund.doneAt)}'
                : ask
                    ? 'Quán sẽ hoàn ${formatMoney(refund.amount)} cho bạn. '
                        'Bạn gửi số tài khoản nhận tiền cho Meow Coffee qua chat nhé.'
                    : 'Quán sẽ hoàn ${formatMoney(refund.amount)} cho khách. '
                        'Khách gửi số tài khoản qua chat Meow Coffee.',
            style: TextStyle(
              height: 1.4,
              fontWeight: FontWeight.w600,
              color: done ? AppColors.success : AppColors.warning,
            ),
          ),
          if (ask) ...[
            const SizedBox(height: 10),
            MeowSecondaryButton(
              label: 'Gửi số tài khoản nhận hoàn tiền',
              icon: Icons.account_balance_outlined,
              height: 44,
              onPressed: onSendBankInfo,
            ),
          ],
        ],
      ),
    );
  }
}

/// Nhắn Meow Coffee (kèm thẻ đơn) / nhắn shipper của đơn.
class _ChatButtons extends StatelessWidget {
  final Order order;

  const _ChatButtons({required this.order});

  @override
  Widget build(BuildContext context) {
    final uid = context.select<SessionProvider, String>((s) => s.uid);
    final hasShipper = order.delivery?.shipper != null;
    return Row(
      children: [
        Expanded(
          child: ChatActionButton(
            label: 'Nhắn Meow Coffee',
            chat: ChatRef.shop(uid),
            onPressed: () => ChatNav.shopAsCustomer(context, attach: OrderCard.of(order)),
          ),
        ),
        if (hasShipper) ...[
          const SizedBox(width: 10),
          Expanded(
            child: ChatActionButton(
              label: orderChatOpen(order) ? 'Nhắn shipper' : 'Tin nhắn shipper',
              chat: ChatRef.order(order.id),
              onPressed: () => ChatNav.orderChat(context, order),
            ),
          ),
        ],
      ],
    );
  }
}

/// Các bước của đơn online; bước hiện tại tô màu, bước đã qua có giờ.
class _Timeline extends StatelessWidget {
  final Order order;

  const _Timeline({required this.order});

  @override
  Widget build(BuildContext context) {
    const flow = [
      OrderStatus.awaitingPayment,
      OrderStatus.pending,
      OrderStatus.confirmed,
      OrderStatus.preparing,
      OrderStatus.ready,
      OrderStatus.delivering,
      OrderStatus.completed,
    ];
    // Đơn đã hủy: chỉ các bước đã qua rồi tới "Đã hủy".
    final steps = order.isCancelled
        ? [...flow.where((s) => order.timeOf(s) != null), OrderStatus.cancelled]
        : order.paymentMethod == PaymentMethod.vietqr
        ? flow
        : flow.sublist(1);
    final reachedIndex = steps.lastIndexWhere((s) => order.timeOf(s) != null);
    final currentIndex = steps.indexOf(order.status);

    return MeowCard(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text('Tiến trình', style: meowSectionStyle),
          const SizedBox(height: 10),
          for (var i = 0; i < steps.length; i++)
            _StepRow(
              label: steps[i].label,
              time: steps[i] == OrderStatus.cancelled
                  ? order.cancelledAt
                  : order.timeOf(steps[i]),
              done: i <= reachedIndex,
              current: i == currentIndex,
              icon: steps[i] == OrderStatus.cancelled
                  ? Icons.cancel_rounded
                  : Icons.check_circle_rounded,
              color: statusColor(steps[i]),
              isLast: i == steps.length - 1,
            ),
          if (order.status == OrderStatus.deliveryFailed)
            const Text('Giao không thành công – quán sẽ liên hệ bạn',
                style: TextStyle(color: AppColors.danger, fontWeight: FontWeight.w600)),
        ],
      ),
    );
  }
}

class _StepRow extends StatelessWidget {
  final String label;
  final DateTime? time;
  final bool done;
  final bool current;
  final Color color;
  final IconData icon;
  final bool isLast;

  const _StepRow({
    required this.label,
    required this.time,
    required this.done,
    required this.current,
    required this.color,
    required this.icon,
    required this.isLast,
  });

  @override
  Widget build(BuildContext context) {
    final active = done || current;
    return IntrinsicHeight(
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Column(
            children: [
              Icon(
                active ? icon : Icons.radio_button_unchecked,
                size: 20,
                color: active ? (current ? color : AppColors.success) : AppColors.borderSubtle,
              ),
              if (!isLast)
                Expanded(
                  child: Container(
                    width: 2,
                    color: done ? AppColors.success : AppColors.border,
                  ),
                ),
            ],
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Padding(
              padding: EdgeInsets.only(bottom: isLast ? 0 : 14),
              child: Row(
                children: [
                  Expanded(
                    child: Text(label,
                        style: TextStyle(
                          fontWeight: current ? FontWeight.w800 : FontWeight.w500,
                          color: active ? AppColors.ink : AppColors.mutedLight,
                        )),
                  ),
                  if (time != null)
                    Text(formatDateTime(time).split(' ').last,
                        style: const TextStyle(fontSize: 12, color: AppColors.muted)),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

/// Bản đồ vị trí shipper khi đơn đang giao (O26). Vị trí do app shipper gửi
/// mỗi 30 giây khi đang mở app (`order_tracking/{orderId}`).
/// Có thêm đường đi xe máy từ shipper tới địa chỉ giao và quãng đường / thời
/// gian còn lại (RouteService, Valhalla). Vị trí đã cũ (mất tín hiệu) hoặc
/// không tìm được đường thì chỉ hiện hai ghim như trước.
class _ShipperMapCard extends StatefulWidget {
  final Order order;

  const _ShipperMapCard({super.key, required this.order});

  @override
  State<_ShipperMapCard> createState() => _ShipperMapCardState();
}

class _ShipperMapCardState extends State<_ShipperMapCard> {
  final _map = MapController();
  late final StreamSubscription<ShipperLocation?> _sub;
  ShipperLocation? _loc;
  bool _error = false;
  bool _mapReady = false;
  bool _fitted = false;
  int _fitRetries = 0;
  DeliveryRoute? _route;
  String _routeKey = '';

  @override
  void initState() {
    super.initState();
    _sub = TrackingService.watch(widget.order.id).listen(
      (l) {
        if (!mounted) return;
        setState(() {
          _loc = l;
          _error = false;
        });
        _fitBoth();
        _loadRoute();
      },
      onError: (Object e) {
        debugPrint('tracking error: $e');
        if (mounted) setState(() => _error = true);
      },
    );
  }

  @override
  void dispose() {
    _sub.cancel();
    super.dispose();
  }

  /// Đường shipper → khách. Shipper đi chưa quá ~100 m thì dùng lại đường cũ
  /// (RouteService nhớ theo tọa độ làm tròn), không hỏi lại máy chủ.
  void _loadRoute() {
    final dest = widget.order.delivery?.location;
    final loc = _loc;
    if (dest == null || loc == null || loc.isStale(DateTime.now())) {
      if (_route != null || _routeKey.isNotEmpty) setState(() => _route = null);
      _routeKey = '';
      return;
    }
    final stops = [loc.location, dest];
    final key = RouteService.keyOf(stops);
    if (key == _routeKey) return;
    _routeKey = key;
    RouteService.instance.route(stops).then((r) {
      if (mounted && key == _routeKey) setState(() => _route = r);
    });
  }

  /// Lần đầu có cả vị trí shipper lẫn địa chỉ giao → canh bản đồ thấy cả 2.
  /// Sau đó để khách tự kéo/zoom, không giật về.
  void _fitBoth() {
    final dest = widget.order.delivery?.location;
    final loc = _loc?.location;
    if (_fitted || !_mapReady || dest == null || loc == null) return;
    // Thẻ bản đồ chèn vào giữa lúc đơn đổi sang "Đang giao" có thể chưa được
    // đo kích thước (flutter_map để size = âm vô cùng). Canh lúc đó cho camera
    // NaN → không tải ô bản đồ nào, bản đồ trắng. Chờ frame sau rồi canh.
    final size = _map.camera.nonRotatedSize;
    if (!size.isFinite || size.width <= 0 || size.height <= 0) {
      if (_fitRetries++ < 30) {
        WidgetsBinding.instance.addPostFrameCallback((_) {
          if (mounted) _fitBoth();
        });
        WidgetsBinding.instance.scheduleFrame();
      }
      return;
    }
    _fitted = true;
    _map.fitCamera(CameraFit.coordinates(
      coordinates: [loc, dest],
      padding: const EdgeInsets.all(48),
      maxZoom: 17,
    ));
  }

  @override
  Widget build(BuildContext context) {
    final dest = widget.order.delivery?.location;
    final loc = _loc;
    final stale = loc != null && loc.isStale(DateTime.now());
    final center = dest ?? loc?.location;
    final route = stale ? null : _route;
    return MeowCard(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const Text('Shipper đang đến', style: meowSectionStyle),
          const SizedBox(height: 4),
          Text(
            _error
                ? 'Không tải được vị trí shipper'
                : loc == null
                    ? 'Đang chờ vị trí của shipper…'
                    : stale
                        ? 'Mất tín hiệu từ ${timeAgo(loc.at)} – vị trí có thể đã cũ'
                        : route != null
                            ? 'Còn ${route.summary} xe máy · cập nhật ${timeAgo(loc.at)}'
                            : 'Cập nhật ${timeAgo(loc.at)}',
            style: TextStyle(
              fontSize: 13,
              color: stale || _error ? AppColors.danger : AppColors.muted,
            ),
          ),
          if (center != null) ...[
            const SizedBox(height: 10),
            ClipRRect(
              borderRadius: BorderRadius.circular(12),
              child: SizedBox(
                height: 220,
                child: FlutterMap(
                  mapController: _map,
                  options: MapOptions(
                    initialCenter: center,
                    initialZoom: 15,
                    onMapReady: () {
                      _mapReady = true;
                      _fitBoth();
                    },
                  ),
                  children: [
                    osmTileLayer(),
                    if (route != null)
                      PolylineLayer(polylines: [
                        Polyline(
                          points: route.points,
                          strokeWidth: 5,
                          color: AppColors.brand,
                          borderStrokeWidth: 2,
                          borderColor: Colors.white,
                        ),
                      ]),
                    MarkerLayer(
                      markers: [
                        if (dest != null)
                          Marker(
                            point: dest,
                            width: 40,
                            height: 40,
                            alignment: Alignment.topCenter,
                            child: const Icon(Icons.location_on,
                                size: 40, color: AppColors.danger),
                          ),
                        if (loc != null)
                          Marker(
                            point: loc.location,
                            width: 40,
                            height: 40,
                            child: Icon(Icons.delivery_dining_rounded,
                                size: 34,
                                color: stale ? AppColors.muted : AppColors.success),
                          ),
                      ],
                    ),
                    mapAttribution,
                  ],
                ),
              ),
            ),
            const SizedBox(height: 6),
            Text(
              'Ghim đỏ: địa chỉ giao · Xe xanh: shipper'
              '${route != null ? ' · Đường nâu: đường xe máy' : ''}',
              style: const TextStyle(fontSize: 12, color: AppColors.muted),
            ),
          ],
        ],
      ),
    );
  }
}

class _DeliveryCard extends StatelessWidget {
  final Order order;

  const _DeliveryCard({required this.order});

  @override
  Widget build(BuildContext context) {
    final d = order.delivery;
    return MeowCard(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text('Giao đến', style: meowSectionStyle),
          const SizedBox(height: 6),
          if (d != null) ...[
            Text('${d.receiverName} · ${d.receiverPhone}',
                style: const TextStyle(fontWeight: FontWeight.w700)),
            Text(d.addressText, style: const TextStyle(color: AppColors.muted)),
            if (d.note.isNotEmpty)
              Text('Ghi chú: ${d.note}',
                  style: const TextStyle(fontSize: 12, fontStyle: FontStyle.italic)),
            Text(
              'Quãng đường: ${d.distanceEstimated ? '~' : ''}'
              '${d.distanceKm.toStringAsFixed(1).replaceAll('.', ',')} km',
              style: const TextStyle(fontSize: 13, color: AppColors.muted),
            ),
            if (d.shipper != null)
              Text('Shipper: ${d.shipper!.name}',
                  style: const TextStyle(fontWeight: FontWeight.w600)),
          ],
        ],
      ),
    );
  }
}

class _ItemsCard extends StatelessWidget {
  final Order order;

  const _ItemsCard({required this.order});

  @override
  Widget build(BuildContext context) {
    final fee = order.delivery?.fee ?? 0;
    return MeowCard(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const Text('Món', style: meowSectionStyle),
          const SizedBox(height: 8),
          for (final i in order.items)
            MeowOrderLine(
              name: i.displayName,
              quantity: i.quantity,
              note: i.note,
              total: formatMoney(i.lineTotal),
            ),
          if (order.note.isNotEmpty)
            Text('Ghi chú đơn: ${order.note}',
                style: const TextStyle(fontSize: 13, fontStyle: FontStyle.italic)),
          for (final c in order.itemChanges)
            Text(
              'Quán đã bỏ ${c.displayName} × ${c.quantity} (−${formatMoney(c.amount)})'
              ' · ${c.reason}',
              style: const TextStyle(fontSize: 13, color: AppColors.danger),
            ),
          const Divider(),
          _row('Tạm tính', formatMoney(order.subtotal)),
          _row('Phí giao hàng', fee == 0 ? 'Miễn phí' : formatMoney(fee)),
          for (final f in order.extraFees) _row(f.label, formatMoney(f.amount)),
          _row('Tổng cộng', formatMoney(order.total), bold: true),
          const SizedBox(height: 4),
          Text(
            '${order.paymentMethod == PaymentMethod.cash ? 'Tiền mặt khi nhận hàng' : 'Chuyển khoản VietQR'}'
            ' · ${order.paymentStatus.label}',
            style: const TextStyle(fontSize: 13, color: AppColors.muted),
          ),
        ],
      ),
    );
  }

  Widget _row(String l, String v, {bool bold = false}) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 2),
        child: Row(
          children: [
            Expanded(
                child: Text(l,
                    style: TextStyle(fontWeight: bold ? FontWeight.w800 : FontWeight.w400))),
            Text(v,
                style: TextStyle(
                    fontWeight: bold ? FontWeight.w800 : FontWeight.w600,
                    fontSize: bold ? 16 : 14,
                    color: bold ? AppColors.brand : AppColors.ink)),
          ],
        ),
      );
}
