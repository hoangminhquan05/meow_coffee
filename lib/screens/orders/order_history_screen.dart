import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/enums.dart';
import '../../models/order.dart';
import '../../providers/session_provider.dart';
import '../../services/order_service.dart';
import '../../services/user_names.dart';
import '../../services/report_snapshot.dart';
import '../../services/revenue_stats.dart';
import '../../theme/app_theme.dart';
import '../../utils/formatters.dart';
import '../../widgets/date_range_bar.dart';
import '../../widgets/meow_ui.dart';

class OrderHistoryArgs {
  final DayRange initialRange;
  final OrderFilter filter;
  final ReportSnapshot? snapshot;
  final String? ownerId;
  final UserRole? ownerRole;
  const OrderHistoryArgs({
    required this.initialRange,
    this.filter = const OrderFilter(),
    this.snapshot,
    this.ownerId,
    this.ownerRole,
  });
}

class OrderHistoryScreen extends StatefulWidget {
  final OrderHistoryArgs? args;
  const OrderHistoryScreen({super.key, this.args});
  @override
  State<OrderHistoryScreen> createState() => _OrderHistoryScreenState();
}

class _OrderHistoryScreenState extends State<OrderHistoryScreen> {
  late DayRange _range;
  OrderStatus? _status;
  PaymentMethod? _method;
  OrderChannel? _channel;
  String? _sellerId;
  String _sellerName = '';
  CancelGroup? _cancellation;
  IncidentGroup? _incident;
  bool _progress = false, _needsCheck = false;
  ReportSnapshot? _snapshot;
  Stream<List<Order>>? _stream;
  String? _streamKey, _sessionKey;
  final _requests = ReportRequest();
  bool _refreshing = false;
  String? _refreshError;
  final Map<String, String> _currentNames = {};
  final Set<String> _namesRequested = {};

  @override
  void initState() {
    super.initState();
    final a = widget.args;
    _range = a?.initialRange ?? DayRange.today();
    final f = a?.filter ?? const OrderFilter();
    _channel = f.channel;
    _sellerId = f.handlerId;
    _status = f.status;
    _method = f.method;
    _cancellation = f.cancellation;
    _incident = f.incident;
    _progress = f.onlyInProgress;
    _needsCheck = f.onlyNeedsCheck;
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final session = context.watch<SessionProvider>();
    final key = '${session.uid}|${session.user?.role}';
    if (_sessionKey != key) {
      _requests.invalidate();
      _snapshot =
          _sessionKey == null &&
              widget.args?.ownerId == session.uid &&
              widget.args?.ownerRole == session.user?.role
          ? widget.args?.snapshot
          : null;
      if (_sessionKey != null) {
        _sellerId = null;
        _sellerName = '';
      }
      _sessionKey = key;
      _streamKey = null;
      _stream = null;
      _currentNames.clear();
      _namesRequested.clear();
      _refreshing = false;
      _refreshError = null;
    }
  }

  @override
  void dispose() {
    _requests.invalidate();
    super.dispose();
  }

  void _loadCurrentNames(Iterable<String> ids) {
    final missing = ids.where((id) => _namesRequested.add(id)).toList();
    if (missing.isEmpty) return;
    final key = _sessionKey;
    UserNames.fetch(missing).then((names) {
      if (mounted && key == _sessionKey && names.isNotEmpty) {
        setState(() => _currentNames.addAll(names));
      }
    });
  }

  Stream<List<Order>> _ordersStream(SessionProvider session) {
    final key =
        '${session.uid}|${session.isAdmin}|${_range.from}|${_range.to}|${_snapshot?.loadedAt}';
    if (_stream == null || _streamKey != key) {
      _streamKey = key;
      _stream = _snapshot != null
          ? Stream.value(_snapshot!.orders)
          : !session.isSeller
          ? Stream.value(const <Order>[])
          : session.isAdmin
          ? OrderService.watchOrders(from: _range.from, to: _range.to)
          : Stream.fromFuture(
              OrderService.fetchOrders(
                from: _range.from,
                to: _range.to,
                sellerId: session.uid,
              ).then((result) => result.orders),
            );
    }
    return _stream!;
  }

  Future<void> _refresh() async {
    final session = context.read<SessionProvider>();
    if (!session.isSeller) return;
    final request = _requests.begin();
    setState(() {
      _refreshing = true;
      _refreshError = null;
    });
    try {
      final result = await OrderService.fetchOrders(
        from: _range.from,
        to: _range.to,
        sellerId: session.isAdmin ? null : session.uid,
      );
      if (!mounted || !_requests.accepts(request)) return;
      setState(() {
        _snapshot = result;
        _stream = null;
        _streamKey = null;
        _refreshing = false;
      });
    } catch (e) {
      if (mounted && _requests.accepts(request)) {
        setState(() {
          _refreshError = 'Không làm mới được dữ liệu: $e';
          _refreshing = false;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final session = context.watch<SessionProvider>();
    return Scaffold(
      appBar: const MeowHeader(title: 'Lịch sử đơn hàng'),
      body: StreamBuilder<List<Order>>(
        key: ValueKey(
          '$_sessionKey|${_range.from}|${_range.to}|${_snapshot?.loadedAt}',
        ),
        stream: _ordersStream(session),
        builder: (context, snapshot) {
          final all = snapshot.data ?? const <Order>[];
          final sellers = sellerChoices(all, _currentNames);
          if (_sellerId != null) {
            sellers.putIfAbsent(
              _sellerId!,
              () => _sellerName.isEmpty ? _sellerId! : _sellerName,
            );
          }
          if (session.isAdmin) _loadCurrentNames(sellers.keys);
          final filter = OrderFilter(
            channel: _channel,
            handlerId: session.isAdmin ? _sellerId : null,
            status: _status,
            method: _method,
            cancellation: _cancellation,
            incident: _incident,
            onlyInProgress: _progress,
            onlyNeedsCheck: _needsCheck,
          );
          final orders = all.where((o) => filter.matches(o)).toList();
          final group =
              _cancellation?.label ??
              _incident?.label ??
              (_progress
                  ? 'Đang xử lý'
                  : _needsCheck
                  ? 'Dữ liệu cần kiểm tra'
                  : null);
          return RefreshIndicator(
            onRefresh: _refresh,
            child: ListView(
              physics: const AlwaysScrollableScrollPhysics(),
              padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
              children: [
                if (session.isSeller && !session.isAdmin) ...[
                  const MeowNotice(
                    'Đơn online được tính khi xác nhận bằng bản cập nhật mới; lịch sử cũ có thể chưa đầy đủ.',
                    warning: true,
                  ),
                  const SizedBox(height: 12),
                ],
                MeowCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      DateRangeBar(
                        value: _range,
                        maxDays: 92,
                        onChanged: (r) => setState(() {
                          _requests.invalidate();
                          _refreshing = false;
                          _refreshError = null;
                          _range = r;
                          _snapshot = null;
                          _stream = null;
                        }),
                      ),
                      if (_snapshot != null)
                        Text(
                          'Dữ liệu báo cáo lúc ${formatDateTime(_snapshot!.loadedAt)} · Kéo xuống để làm mới',
                          style: const TextStyle(
                            fontSize: 12,
                            color: AppColors.muted,
                          ),
                        ),
                      if (group != null)
                        Align(
                          alignment: Alignment.centerLeft,
                          child: InputChip(
                            label: Text(group),
                            onDeleted: () => setState(() {
                              _cancellation = null;
                              _incident = null;
                              _progress = false;
                              _needsCheck = false;
                            }),
                          ),
                        ),
                      const SizedBox(height: 10),
                      Wrap(
                        spacing: 8,
                        runSpacing: 8,
                        children: [
                          _DropdownChip<OrderStatus?>(
                            label: 'Trạng thái',
                            value: _status,
                            items: {
                              null: 'Tất cả',
                              for (final s in OrderStatus.values) s: s.label,
                            },
                            onChanged: (v) => setState(() => _status = v),
                          ),
                          _DropdownChip<PaymentMethod?>(
                            label: 'Thanh toán',
                            value: _method,
                            items: {
                              null: 'Tất cả',
                              for (final m in PaymentMethod.values) m: m.label,
                            },
                            onChanged: (v) => setState(() => _method = v),
                          ),
                          if (session.isAdmin) ...[
                            _DropdownChip<OrderChannel?>(
                              label: 'Kênh',
                              value: _channel,
                              items: {
                                null: 'Tất cả',
                                for (final c in OrderChannel.values) c: c.label,
                              },
                              onChanged: (v) => setState(() => _channel = v),
                            ),
                            _DropdownChip<String?>(
                              label: 'Nhân viên',
                              value: _sellerId,
                              items: {null: 'Tất cả', ...sellers},
                              onChanged: (v) => setState(() {
                                _sellerId = v;
                                _sellerName = sellers[v] ?? '';
                              }),
                            ),
                          ],
                        ],
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 12),
                if (_refreshing) const LinearProgressIndicator(),
                if (_refreshError != null) ...[
                  MeowNotice('$_refreshError — dữ liệu cũ vẫn được giữ'),
                  const SizedBox(height: 12),
                ],
                if (snapshot.hasError)
                  MeowNotice('Lỗi tải đơn: ${snapshot.error}')
                else if (!snapshot.hasData)
                  const Padding(
                    padding: EdgeInsets.all(24),
                    child: Center(child: CircularProgressIndicator()),
                  )
                else ...[
                  if (orders.isEmpty)
                    const MeowEmptyState.inList(
                      icon: Icons.receipt_long_outlined,
                      title: 'Không có đơn nào',
                    )
                  else
                    Padding(
                      padding: const EdgeInsets.only(bottom: 8),
                      child: Text(
                        '${orders.length} đơn',
                        style: meowSectionStyle,
                      ),
                    ),
                  for (final o in orders) ...[
                    if (_needsCheck)
                      Text(
                        '${o.orderCode.isEmpty ? o.id : o.orderCode}: ${checkReasons(o).join(', ')}',
                        style: const TextStyle(
                          fontSize: 12,
                          color: AppColors.danger,
                        ),
                      ),
                    OrderListTile(
                      order: o,
                      showSeller: session.isAdmin,
                      currentNames: _currentNames,
                      onReturn: _refresh,
                    ),
                    const SizedBox(height: 10),
                  ],
                ],
              ],
            ),
          );
        },
      ),
    );
  }
}

/// Một dòng đơn: mã, giờ, loại đơn/bàn, tổng tiền, trạng thái.
class OrderListTile extends StatelessWidget {
  final Order order;
  final bool showSeller;
  final Map<String, String> currentNames;
  final Future<void> Function()? onReturn;

  const OrderListTile({
    super.key,
    required this.order,
    this.showSeller = false,
    this.currentNames = const {},
    this.onReturn,
  });

  @override
  Widget build(BuildContext context) {
    final cancelled = order.isCancelled;
    return MeowCard(
      padding: const EdgeInsets.all(14),
      onTap: !order.hasValidCore
          ? null
          : () async {
              await Navigator.pushNamed(
                context,
                order.isOnline ? '/online_order' : '/order_detail',
                arguments: order.id,
              );
              await onReturn?.call();
            },
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Wrap(
                  spacing: 8,
                  runSpacing: 4,
                  children: [
                    Text(
                      order.orderCode,
                      style: TextStyle(
                        fontSize: 14,
                        fontWeight: FontWeight.w800,
                        color: cancelled ? AppColors.muted : AppColors.ink,
                        decoration: cancelled
                            ? TextDecoration.lineThrough
                            : null,
                      ),
                    ),
                    if (!cancelled && order.isOnline && order.status.isActive)
                      Text(
                        order.status.label,
                        style: const TextStyle(
                          fontSize: 12,
                          fontWeight: FontWeight.w700,
                          color: AppColors.brand,
                        ),
                      ),
                    if (cancelled)
                      Container(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 6,
                          vertical: 2,
                        ),
                        decoration: BoxDecoration(
                          color: AppColors.dangerSoft,
                          borderRadius: BorderRadius.circular(999),
                        ),
                        child: const Text(
                          'Đã hủy',
                          style: TextStyle(
                            fontSize: 11,
                            fontWeight: FontWeight.w700,
                            color: AppColors.danger,
                          ),
                        ),
                      ),
                  ],
                ),
                const SizedBox(height: 3),
                Text(
                  '${formatDateTime(order.createdAt)} · ${order.fulfillmentLabel}',
                  style: const TextStyle(fontSize: 12, color: AppColors.muted),
                ),
                Text(
                  [
                    '${order.totalItems} món',
                    order.dataIssues.contains('payment_method')
                        ? 'Chưa rõ thanh toán'
                        : order.paymentMethod.label,
                    if (showSeller && order.responsiblePerson != null)
                      'NV: ${currentNames[order.responsiblePerson!.id] ?? order.responsiblePerson!.name}',
                    if (showSeller && order.isOnline && order.customer != null)
                      'Khách: ${order.customer!.name}',
                  ].join(' · '),
                  style: const TextStyle(fontSize: 12, color: AppColors.muted),
                ),
              ],
            ),
          ),
          Text(
            order.hasValidTotal ? formatMoney(order.total) : 'Chưa rõ tổng',
            style: TextStyle(
              fontSize: 14,
              fontWeight: FontWeight.w800,
              color: cancelled ? AppColors.muted : AppColors.brand,
            ),
          ),
          const Icon(Icons.chevron_right_rounded, color: AppColors.mutedLight),
        ],
      ),
    );
  }
}

class _DropdownChip<T> extends StatelessWidget {
  final String label;
  final T value;
  final Map<T, String> items;
  final ValueChanged<T> onChanged;

  const _DropdownChip({
    required this.label,
    required this.value,
    required this.items,
    required this.onChanged,
  });

  @override
  Widget build(BuildContext context) {
    final active = value != null;
    final entries = items.entries.toList();
    // Menu trả về vị trí mục (int), không trả thẳng giá trị: mục "Tất cả" có
    // giá trị null, mà PopupMenuButton coi kết quả null là bấm ra ngoài (hủy)
    // nên không gọi onSelected → không chọn lại "Tất cả" được.
    return PopupMenuButton<int>(
      onSelected: (i) => onChanged(entries[i].key),
      itemBuilder: (_) => [
        for (var i = 0; i < entries.length; i++)
          PopupMenuItem<int>(value: i, child: Text(entries[i].value)),
      ],
      child: Chip(
        backgroundColor: active ? AppColors.soft : AppColors.surface,
        side: BorderSide(color: active ? AppColors.brand : AppColors.border),
        materialTapTargetSize: MaterialTapTargetSize.shrinkWrap,
        padding: const EdgeInsets.fromLTRB(8, 8, 2, 8),
        label: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Flexible(
              child: Text(
                active ? '$label: ${items[value]}' : label,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(
                  fontSize: 13,
                  fontWeight: FontWeight.w600,
                  color: active ? AppColors.brand : AppColors.ink,
                ),
              ),
            ),
            const Icon(
              Icons.arrow_drop_down_rounded,
              size: 20,
              color: AppColors.muted,
            ),
          ],
        ),
      ),
    );
  }
}
