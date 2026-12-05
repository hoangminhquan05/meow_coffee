import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../models/order.dart';
import '../../models/shipper_failure.dart';
import '../../models/shipper_status.dart';
import '../../providers/session_provider.dart';
import '../../services/shipper_failure_service.dart';
import '../../services/shipper_order_service.dart';
import '../../services/shipper_service.dart';
import '../../theme/app_theme.dart';
import '../../utils/formatters.dart';
import '../../widgets/date_range_bar.dart';
import '../../widgets/meow_ui.dart';
import 'shift_offer_stats.dart';

/// Một dòng trong Lịch sử: đơn đã giao hoặc một lần giao thất bại.
sealed class HistoryItem {
  const HistoryItem();
  DateTime get at;
}

class DeliveredItem extends HistoryItem {
  final Order order;
  const DeliveredItem(this.order);

  @override
  DateTime get at => order.delivery?.deliveredAt ?? order.createdAt ?? DateTime(0);
}

class FailedItem extends HistoryItem {
  final ShipperFailure failure;
  const FailedItem(this.failure);

  @override
  DateTime get at => failure.at ?? DateTime(0);
}

/// Bộ lọc tab Lịch sử.
enum HistoryFilter {
  all('Tất cả'),
  delivered('Đã giao'),
  failed('Thất bại'),
  codUnsettled('COD chưa nộp'),
  codSettled('COD đã nộp');

  final String label;
  const HistoryFilter(this.label);

  bool matches(HistoryItem item) => switch (this) {
        HistoryFilter.all => true,
        HistoryFilter.delivered => item is DeliveredItem,
        HistoryFilter.failed => item is FailedItem,
        HistoryFilter.codUnsettled =>
          item is DeliveredItem && item.order.codAmount > 0 && !item.order.codSettled,
        HistoryFilter.codSettled =>
          item is DeliveredItem && item.order.codAmount > 0 && item.order.codSettled,
      };
}

/// Tổng hợp một nhóm dòng lịch sử (tính theo lượt giao thô, không theo số dòng gom).
class HistorySummary {
  final int delivered;
  final int failed;
  final int codTotal;

  const HistorySummary({required this.delivered, required this.failed, required this.codTotal});

  factory HistorySummary.of(Iterable<HistoryItem> items) {
    var delivered = 0, failed = 0, cod = 0;
    for (final i in items) {
      switch (i) {
        case DeliveredItem(:final order):
          delivered++;
          cod += order.codAmount;
        case FailedItem():
          failed++;
      }
    }
    return HistorySummary(delivered: delivered, failed: failed, codTotal: cod);
  }
}

/// Gom các sự kiện giao hàng (đã giao và/hoặc các lần thất bại) của cùng một
/// đơn trong một nhóm ngày.
class OrderHistoryGroup {
  final String orderKey;
  final String orderCode;
  final Order? delivered;
  final List<ShipperFailure> failures;

  OrderHistoryGroup({
    required this.orderKey,
    required this.orderCode,
    this.delivered,
    required List<ShipperFailure> failures,
  }) : failures = List.unmodifiable(failures);

  bool get hasDelivered => delivered != null;
  bool get hasFailures => failures.isNotEmpty;
  int get failedCount => failures.length;

  DateTime get latestAt {
    final dAt = delivered != null ? DeliveredItem(delivered!).at : null;
    final fAt = failures.isNotEmpty ? (failures.first.at ?? DateTime(0)) : null;
    if (dAt == null) return fAt ?? DateTime(0);
    if (fAt == null) return dAt;
    return dAt.isAfter(fAt) ? dAt : fAt;
  }

  Iterable<HistoryItem> get rawItems sync* {
    if (delivered != null) yield DeliveredItem(delivered!);
    for (final f in failures) {
      yield FailedItem(f);
    }
  }

  bool matchesFilter(HistoryFilter filter) => rawItems.any(filter.matches);
}

/// Gộp đơn đã giao và lần thất bại, mới nhất trước.
List<HistoryItem> mergeHistory(List<Order> delivered, List<ShipperFailure> failed) =>
    [for (final o in delivered) DeliveredItem(o), for (final f in failed) FailedItem(f)]
      ..sort((a, b) => b.at.compareTo(a.at));

/// Gom theo ngày (giữ thứ tự đầu vào: mới nhất trước).
Map<DateTime, List<HistoryItem>> groupByDay(List<HistoryItem> items) {
  final out = <DateTime, List<HistoryItem>>{};
  for (final i in items) {
    out.putIfAbsent(DateTime(i.at.year, i.at.month, i.at.day), () => []).add(i);
  }
  return out;
}

/// Gom danh sách sự kiện thành từng đơn theo `orderId` (không gom theo
/// `orderCode`), khử trùng bản ghi cùng `(orderId, attempt)`, giữ mới nhất trước.
List<OrderHistoryGroup> groupHistoryByOrder(Iterable<HistoryItem> items) {
  final buckets = <String, _OrderBucket>{};
  var fallbackSeq = 0;

  for (final item in items) {
    switch (item) {
      case DeliveredItem(:final order):
        final key = order.id.isNotEmpty ? order.id : 'delivered_fallback_${fallbackSeq++}';
        final b = buckets.putIfAbsent(key, () => _OrderBucket(key));
        b.delivered = order;
        if (order.orderCode.isNotEmpty) b.orderCode = order.orderCode;
      case FailedItem(:final failure):
        final key = failure.orderId.isNotEmpty
            ? failure.orderId
            : (failure.id.isNotEmpty
                ? 'failure_${failure.id}'
                : 'failure_fallback_${fallbackSeq++}');
        final b = buckets.putIfAbsent(key, () => _OrderBucket(key));
        final dedupKey = failure.orderId.isNotEmpty
            ? '${failure.orderId}_${failure.attempt}'
            : (failure.id.isNotEmpty
                ? failure.id
                : '${failure.attempt}_${failure.at?.microsecondsSinceEpoch ?? fallbackSeq++}');
        b.failuresByKey.putIfAbsent(dedupKey, () => failure);
        if (b.orderCode.isEmpty && failure.orderCode.isNotEmpty) {
          b.orderCode = failure.orderCode;
        }
    }
  }

  final groups = <OrderHistoryGroup>[];
  for (final b in buckets.values) {
    final sortedFailures = b.failuresByKey.values.toList()
      ..sort((a, b) {
        final cmp = (b.at ?? DateTime(0)).compareTo(a.at ?? DateTime(0));
        return cmp != 0 ? cmp : b.attempt.compareTo(a.attempt);
      });
    groups.add(
      OrderHistoryGroup(
        orderKey: b.key,
        orderCode: b.orderCode.isNotEmpty ? b.orderCode : b.key,
        delivered: b.delivered,
        failures: sortedFailures,
      ),
    );
  }
  groups.sort((a, b) => b.latestAt.compareTo(a.latestAt));
  return groups;
}

class _OrderBucket {
  final String key;
  String orderCode = '';
  Order? delivered;
  final Map<String, ShipperFailure> failuresByKey = {};

  _OrderBucket(this.key);
}

String _weekday(DateTime d) =>
    d.weekday == DateTime.sunday ? 'Chủ nhật' : 'Thứ ${d.weekday + 1}';

String _two(int n) => n.toString().padLeft(2, '0');

String _time(DateTime? t) => formatDateTime(t).split(' ').last;

/// Tab "Lịch sử" của shipper: đơn đã giao + lần giao thất bại theo khoảng
/// ngày. Chọn "Hôm nay" thì vẫn có số liệu ca như tab "Hôm nay" cũ.
class ShipperHistoryScreen extends StatefulWidget {
  const ShipperHistoryScreen({super.key});

  @override
  State<ShipperHistoryScreen> createState() => _ShipperHistoryScreenState();
}

class _ShipperHistoryScreenState extends State<ShipperHistoryScreen> {
  DayRange _range = DayRange.today();
  HistoryFilter _filter = HistoryFilter.all;
  Stream<List<Order>>? _done;
  Stream<List<ShipperFailure>>? _failed;
  DayRange? _streamRange;

  void _ensureStreams(String uid) {
    if (_streamRange == _range) return;
    _streamRange = _range;
    _done = ShipperOrderService.watchDone(uid, _range.from, _range.to);
    _failed = ShipperFailureService.watch(uid, _range.from, _range.to);
  }

  @override
  Widget build(BuildContext context) {
    final uid = context.read<SessionProvider>().uid;
    final isToday = _range == DayRange.today();
    _ensureStreams(uid);
    return Scaffold(
      backgroundColor: AppColors.bg,
      appBar: AppBar(
        title: const Text('Lịch Sử Giao Hàng'),
        automaticallyImplyLeading: false,
        backgroundColor: AppColors.bg,
      ),
      body: StreamBuilder<List<Order>>(
        stream: _done,
        builder: (context, doneSnap) => StreamBuilder<List<ShipperFailure>>(
          stream: _failed,
          builder: (context, failSnap) {
            final error = doneSnap.error ?? failSnap.error;
            final loading = !doneSnap.hasData || !failSnap.hasData;
            final failedList = failSnap.data ?? const <ShipperFailure>[];
            final all = mergeHistory(doneSnap.data ?? const [], failedList);
            final ledgerFailedToday = !loading && error == null ? failedList.length : null;
            return ListView(
              padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
              children: [
                DateRangeBar(value: _range, onChanged: (r) => setState(() => _range = r)),
                const SizedBox(height: 12),
                if (isToday)
                  _TodayStats(
                    uid: uid,
                    ledgerFailedCount: ledgerFailedToday,
                  )
                else
                  _RangeStats(summary: HistorySummary.of(all)),
                const SizedBox(height: 14),
                // Một hàng, vuốt ngang khi không đủ chỗ (thay vì xuống 2 dòng).
                SingleChildScrollView(
                  scrollDirection: Axis.horizontal,
                  clipBehavior: Clip.none,
                  child: Row(
                    children: [
                      for (final f in HistoryFilter.values)
                        Padding(
                          padding: const EdgeInsets.only(right: 6),
                          child: ChoiceChip(
                            label: Text(f.label),
                            selected: _filter == f,
                            selectedColor: AppColors.soft,
                            onSelected: (_) => setState(() => _filter = f),
                          ),
                        ),
                    ],
                  ),
                ),
                const SizedBox(height: 12),
                if (error != null)
                  Text('Không tải được danh sách: $error',
                      style: const TextStyle(color: AppColors.danger))
                else if (loading)
                  const Padding(
                    padding: EdgeInsets.all(24),
                    child: Center(child: CircularProgressIndicator(color: AppColors.brand)),
                  )
                else
                  ShipperHistoryGroups(
                    items: all,
                    filter: _filter,
                    isToday: isToday,
                  ),
              ],
            );
          },
        ),
      ),
    );
  }
}

/// Danh sách lịch sử đã gom theo đơn trong từng nhóm ngày (widget thuần dữ liệu
/// để dễ kiểm thử và tái sử dụng).
class ShipperHistoryGroups extends StatelessWidget {
  final List<HistoryItem> items;
  final HistoryFilter filter;
  final bool isToday;
  final void Function(Order order)? onOpenOrder;

  const ShipperHistoryGroups({
    super.key,
    required this.items,
    required this.filter,
    this.isToday = true,
    this.onOpenOrder,
  });

  @override
  Widget build(BuildContext context) {
    final daySections = <(DateTime, List<OrderHistoryGroup>)>[];
    for (final e in groupByDay(items).entries) {
      final groups = groupHistoryByOrder(e.value)
          .where((g) => g.matchesFilter(filter))
          .toList();
      if (groups.isNotEmpty) {
        daySections.add((e.key, groups));
      }
    }

    if (daySections.isEmpty) {
      return MeowCard(
        padding: const EdgeInsets.all(16),
        child: Text(
          items.isEmpty
              ? (isToday ? 'Chưa có đơn nào hôm nay.' : 'Không có đơn nào trong khoảng này.')
              : 'Không có đơn khớp bộ lọc.',
          style: const TextStyle(color: AppColors.muted),
        ),
      );
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        for (final (day, groups) in daySections) ...[
          _DayHeader(day: day, groups: groups),
          for (final g in groups)
            _OrderHistoryTile(
              group: g,
              onOpenOrder: onOpenOrder ??
                  (o) => Navigator.pushNamed(context, '/shipper_order', arguments: o.id),
            ),
          const SizedBox(height: 6),
        ],
      ],
    );
  }
}

/// Số liệu trong ngày (lấy từ trạng thái shipper do Worker ghi).
class _TodayStats extends StatelessWidget {
  final String uid;
  final int? ledgerFailedCount;

  const _TodayStats({
    required this.uid,
    this.ledgerFailedCount,
  });

  @override
  Widget build(BuildContext context) {
    final now = DateTime.now();
    return StreamBuilder<ShipperStatus>(
      stream: ShipperService.watchMine(uid),
      builder: (context, snap) {
        final s = snap.data ?? ShipperStatus.offShift;
        final failedToday = s.failedToday(now);
        final mismatch = snap.hasData &&
            !snap.hasError &&
            ledgerFailedCount != null &&
            failedToday != ledgerFailedCount;
        return Column(
          children: [
            Row(
              children: [
                _Stat(label: 'Đã giao', value: '${s.deliveredToday(now)}', color: AppColors.success),
                const SizedBox(width: 10),
                _Stat(label: 'Lần giao thất bại', value: '$failedToday', color: AppColors.danger),
                const SizedBox(width: 10),
                _Stat(label: 'COD đang giữ', value: formatMoney(s.codHolding), color: AppColors.warning),
              ],
            ),
            if (mismatch) ...[
              const SizedBox(height: 10),
              _WarningBanner(
                message: 'Sổ lịch sử hiện có $ledgerFailedCount lần, chưa khớp bộ đếm trong ngày '
                    '($failedToday lần). Dữ liệu có thể đang cập nhật; nếu kéo dài, quản trị viên '
                    'cần kiểm tra hoặc chạy migration dữ liệu cũ.',
              ),
            ],
            const SizedBox(height: 10),
            ShiftOfferStats(uid: uid, shiftId: s.onShift ? s.shiftId : ''),
          ],
        );
      },
    );
  }
}

class _WarningBanner extends StatelessWidget {
  final String message;

  const _WarningBanner({required this.message});

  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
        decoration: BoxDecoration(
          color: AppColors.warningSoft,
          borderRadius: BorderRadius.circular(14),
        ),
        child: Row(
          children: [
            const Icon(Icons.info_outline_rounded, size: 18, color: AppColors.warning),
            const SizedBox(width: 8),
            Expanded(
              child: Text(
                message,
                style: const TextStyle(fontSize: 12, color: AppColors.ink, height: 1.35),
              ),
            ),
          ],
        ),
      );
}

class _RangeStats extends StatelessWidget {
  final HistorySummary summary;

  const _RangeStats({required this.summary});

  @override
  Widget build(BuildContext context) => Row(
        children: [
          _Stat(label: 'Đã giao', value: '${summary.delivered}', color: AppColors.success),
          const SizedBox(width: 10),
          _Stat(label: 'Lần giao thất bại', value: '${summary.failed}', color: AppColors.danger),
          const SizedBox(width: 10),
          _Stat(label: 'COD đã thu', value: formatMoney(summary.codTotal), color: AppColors.warning),
        ],
      );
}

class _DayHeader extends StatelessWidget {
  final DateTime day;
  final List<OrderHistoryGroup> groups;

  const _DayHeader({required this.day, required this.groups});

  @override
  Widget build(BuildContext context) {
    var delivered = 0;
    var failedOrders = 0;
    var failedAttempts = 0;
    var codTotal = 0;
    for (final g in groups) {
      if (g.hasDelivered) {
        delivered++;
        codTotal += g.delivered!.codAmount;
      }
      if (g.hasFailures) {
        failedOrders++;
        failedAttempts += g.failedCount;
      }
    }
    return Padding(
      padding: const EdgeInsets.only(top: 4, bottom: 8),
      child: Text(
        [
          '${_weekday(day)}, ${_two(day.day)}/${_two(day.month)}'.toUpperCase(),
          if (delivered > 0) '$delivered đã giao',
          if (failedAttempts > 0) '$failedOrders đơn · $failedAttempts lần giao thất bại',
          if (codTotal > 0) 'thu ${formatMoney(codTotal)}',
        ].join(' · '),
        style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: Color(0xFF475569)),
      ),
    );
  }
}

class _OrderHistoryTile extends StatelessWidget {
  final OrderHistoryGroup group;
  final void Function(Order order) onOpenOrder;

  const _OrderHistoryTile({required this.group, required this.onOpenOrder});

  @override
  Widget build(BuildContext context) {
    final delivered = group.delivered;
    if (delivered != null) {
      final cod = delivered.codAmount > 0;
      return _Tile(
        icon: const Icon(Icons.check_circle_rounded, color: AppColors.success),
        title: group.orderCode,
        subtitle: delivered.delivery?.addressText ?? '',
        onTap: group.hasFailures
            ? () => _showOrderFailures(context, group, onOpenOrder: onOpenOrder)
            : () => onOpenOrder(delivered),
        trailing: [
          Text(_time(delivered.delivery?.deliveredAt),
              style: const TextStyle(fontSize: 12, color: AppColors.muted)),
          Text(cod ? 'Thu ${formatMoney(delivered.codAmount)}' : 'Trả trước',
              style: const TextStyle(fontWeight: FontWeight.w700)),
          if (cod)
            Text(delivered.codSettled ? 'Đã nộp' : 'Chưa nộp',
                style: TextStyle(
                  fontSize: 11.5,
                  fontWeight: FontWeight.w700,
                  color: delivered.codSettled ? AppColors.success : AppColors.warning,
                )),
          if (group.hasFailures)
            Text('Thất bại ${group.failedCount} lần',
                style: const TextStyle(
                  fontSize: 11.5,
                  fontWeight: FontWeight.w700,
                  color: AppColors.danger,
                )),
        ],
      );
    }

    final latest = group.failures.first;
    return _Tile(
      icon: const Icon(Icons.cancel_rounded, color: AppColors.danger),
      title: group.orderCode,
      subtitle: latest.reason,
      subtitleColor: AppColors.danger,
      onTap: () => _showOrderFailures(context, group, onOpenOrder: onOpenOrder),
      trailing: [
        Text('Lần gần nhất ${_time(latest.at)}',
            style: const TextStyle(fontSize: 12, color: AppColors.muted)),
        Text('Thất bại ${group.failedCount} lần',
            style: const TextStyle(fontWeight: FontWeight.w700, color: AppColors.danger)),
      ],
    );
  }
}

/// Chi tiết tất cả các lần giao thất bại của một đơn (mới nhất trước), kèm kết
/// quả giao thành công nếu sau đó shipper đã giao xong đơn này.
Future<void> _showOrderFailures(
  BuildContext context,
  OrderHistoryGroup group, {
  required void Function(Order order) onOpenOrder,
}) =>
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (ctx) {
        final maxHeight = MediaQuery.sizeOf(ctx).height * 0.8;
        final delivered = group.delivered;
        return SafeArea(
          child: ConstrainedBox(
            constraints: BoxConstraints(maxHeight: maxHeight),
            child: Padding(
              padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Expanded(
                        child: Text(group.orderCode,
                            style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w900)),
                      ),
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                        decoration: BoxDecoration(
                          color: AppColors.dangerSoft,
                          borderRadius: BorderRadius.circular(8),
                        ),
                        child: Text('${group.failedCount} lần giao thất bại',
                            style: const TextStyle(
                                fontSize: 12,
                                fontWeight: FontWeight.w700,
                                color: AppColors.danger)),
                      ),
                    ],
                  ),
                  if (delivered != null) ...[
                    const SizedBox(height: 10),
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
                      decoration: BoxDecoration(
                        color: AppColors.successSoft,
                        borderRadius: BorderRadius.circular(12),
                      ),
                      child: Row(
                        children: [
                          const Icon(Icons.check_circle_rounded,
                              size: 18, color: AppColors.success),
                          const SizedBox(width: 8),
                          Expanded(
                            child: Text(
                              'Đã giao thành công lúc '
                              '${formatDateTime(delivered.delivery?.deliveredAt)}',
                              style: const TextStyle(
                                fontSize: 12.5,
                                fontWeight: FontWeight.w700,
                                color: AppColors.success,
                              ),
                            ),
                          ),
                          TextButton(
                            onPressed: () {
                              Navigator.pop(ctx);
                              onOpenOrder(delivered);
                            },
                            child: const Text('Xem đơn hàng'),
                          ),
                        ],
                      ),
                    ),
                  ],
                  const SizedBox(height: 12),
                  Flexible(
                    child: ListView.separated(
                      shrinkWrap: true,
                      itemCount: group.failures.length,
                      separatorBuilder: (_, _) => const SizedBox(height: 10),
                      itemBuilder: (_, idx) {
                        final f = group.failures[idx];
                        final localAttempt = group.failedCount - idx;
                        return Container(
                          padding: const EdgeInsets.all(12),
                          decoration: BoxDecoration(
                            color: AppColors.bg,
                            borderRadius: BorderRadius.circular(14),
                            border: Border.all(color: AppColors.border),
                          ),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Row(
                                children: [
                                  Text(
                                    'Lần $localAttempt',
                                    style: const TextStyle(
                                      fontSize: 13,
                                      fontWeight: FontWeight.w800,
                                      color: AppColors.danger,
                                    ),
                                  ),
                                  const Spacer(),
                                  Text(
                                    formatDateTime(f.at),
                                    style: const TextStyle(fontSize: 12, color: AppColors.muted),
                                  ),
                                ],
                              ),
                              const SizedBox(height: 6),
                              _InfoRow(label: 'Lý do', value: f.reason),
                              _InfoRow(label: 'Đã gọi khách', value: '${f.callAttempts} lần'),
                              _InfoRow(label: 'Địa chỉ', value: f.address),
                              _InfoRow(
                                label: 'Đơn hàng',
                                value: '${formatMoney(f.total)} · ${f.paymentMethod.label}',
                              ),
                            ],
                          ),
                        );
                      },
                    ),
                  ),
                ],
              ),
            ),
          ),
        );
      },
    );

class _InfoRow extends StatelessWidget {
  final String label;
  final String value;

  const _InfoRow({required this.label, required this.value});

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 4),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            SizedBox(
              width: 110,
              child: Text(label, style: const TextStyle(color: AppColors.muted)),
            ),
            Expanded(child: Text(value, style: const TextStyle(fontWeight: FontWeight.w600))),
          ],
        ),
      );
}

class _Tile extends StatelessWidget {
  final Widget icon;
  final String title;
  final String subtitle;
  final Color subtitleColor;
  final VoidCallback onTap;
  final List<Widget> trailing;

  const _Tile({
    required this.icon,
    required this.title,
    required this.subtitle,
    required this.onTap,
    required this.trailing,
    this.subtitleColor = AppColors.muted,
  });

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.only(bottom: 8),
        child: MeowCard(
          padding: const EdgeInsets.all(14),
          onTap: onTap,
          child: Row(
            children: [
              icon,
              const SizedBox(width: 10),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(title, style: const TextStyle(fontWeight: FontWeight.w800)),
                    Text(subtitle,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(color: subtitleColor, fontSize: 12)),
                  ],
                ),
              ),
              const SizedBox(width: 8),
              Column(crossAxisAlignment: CrossAxisAlignment.end, children: trailing),
              const Icon(Icons.chevron_right_rounded, color: AppColors.mutedLight),
            ],
          ),
        ),
      );
}

class _Stat extends StatelessWidget {
  final String label;
  final String value;
  final Color color;

  const _Stat({required this.label, required this.value, required this.color});

  @override
  Widget build(BuildContext context) => Expanded(
        child: MeowCard(
          padding: const EdgeInsets.symmetric(vertical: 14, horizontal: 10),
          child: Column(
            children: [
              FittedBox(
                child: Text(value,
                    style: TextStyle(fontSize: 20, fontWeight: FontWeight.w900, color: color)),
              ),
              const SizedBox(height: 2),
              Text(
                label,
                textAlign: TextAlign.center,
                style: const TextStyle(fontSize: 12, color: AppColors.muted),
              ),
            ],
          ),
        ),
      );
}
