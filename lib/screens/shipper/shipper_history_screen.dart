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

/// Tổng hợp một nhóm dòng lịch sử.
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

  @override
  void initState() {
    super.initState();
    // Chép bù lần thất bại chưa vào sổ (app tắt / mất mạng lúc báo).
    ShipperFailureService.syncPending(context.read<SessionProvider>().uid);
  }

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
            final all = mergeHistory(doneSnap.data ?? const [], failSnap.data ?? const []);
            final shown = all.where(_filter.matches).toList();
            return ListView(
              padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
              children: [
                DateRangeBar(value: _range, onChanged: (r) => setState(() => _range = r)),
                const SizedBox(height: 12),
                if (isToday)
                  _TodayStats(uid: uid)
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
                else if (shown.isEmpty)
                  MeowCard(
                    padding: const EdgeInsets.all(16),
                    child: Text(
                      all.isEmpty
                          ? (isToday ? 'Chưa có đơn nào hôm nay.' : 'Không có đơn nào trong khoảng này.')
                          : 'Không có đơn khớp bộ lọc.',
                      style: const TextStyle(color: AppColors.muted),
                    ),
                  )
                else
                  for (final e in groupByDay(shown).entries) ...[
                    _DayHeader(day: e.key, items: e.value),
                    for (final i in e.value)
                      switch (i) {
                        DeliveredItem(:final order) => _DoneTile(order: order),
                        FailedItem(:final failure) => _FailedTile(failure: failure),
                      },
                    const SizedBox(height: 6),
                  ],
              ],
            );
          },
        ),
      ),
    );
  }
}

/// Số liệu trong ngày (lấy từ trạng thái shipper do Worker ghi).
class _TodayStats extends StatelessWidget {
  final String uid;

  const _TodayStats({required this.uid});

  @override
  Widget build(BuildContext context) {
    final now = DateTime.now();
    return StreamBuilder<ShipperStatus>(
      stream: ShipperService.watchMine(uid),
      builder: (context, snap) {
        final s = snap.data ?? ShipperStatus.offShift;
        return Column(
          children: [
            Row(
              children: [
                _Stat(label: 'Đã giao', value: '${s.deliveredToday(now)}', color: AppColors.success),
                const SizedBox(width: 10),
                _Stat(label: 'Thất bại', value: '${s.failedToday(now)}', color: AppColors.danger),
                const SizedBox(width: 10),
                _Stat(label: 'COD đang giữ', value: formatMoney(s.codHolding), color: AppColors.warning),
              ],
            ),
            const SizedBox(height: 10),
            ShiftOfferStats(uid: uid, shiftId: s.onShift ? s.shiftId : ''),
          ],
        );
      },
    );
  }
}

class _RangeStats extends StatelessWidget {
  final HistorySummary summary;

  const _RangeStats({required this.summary});

  @override
  Widget build(BuildContext context) => Row(
        children: [
          _Stat(label: 'Đã giao', value: '${summary.delivered}', color: AppColors.success),
          const SizedBox(width: 10),
          _Stat(label: 'Thất bại', value: '${summary.failed}', color: AppColors.danger),
          const SizedBox(width: 10),
          _Stat(label: 'COD đã thu', value: formatMoney(summary.codTotal), color: AppColors.warning),
        ],
      );
}

class _DayHeader extends StatelessWidget {
  final DateTime day;
  final List<HistoryItem> items;

  const _DayHeader({required this.day, required this.items});

  @override
  Widget build(BuildContext context) {
    final s = HistorySummary.of(items);
    return Padding(
      padding: const EdgeInsets.only(top: 4, bottom: 8),
      child: Text(
        [
          '${_weekday(day)}, ${_two(day.day)}/${_two(day.month)}'.toUpperCase(),
          if (s.delivered > 0) '${s.delivered} đã giao',
          if (s.failed > 0) '${s.failed} thất bại',
          if (s.codTotal > 0) 'thu ${formatMoney(s.codTotal)}',
        ].join(' · '),
        style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: Color(0xFF475569)),
      ),
    );
  }
}

class _DoneTile extends StatelessWidget {
  final Order order;

  const _DoneTile({required this.order});

  @override
  Widget build(BuildContext context) {
    final o = order;
    final cod = o.codAmount > 0;
    return _Tile(
      icon: const Icon(Icons.check_circle_rounded, color: AppColors.success),
      title: o.orderCode,
      subtitle: o.delivery?.addressText ?? '',
      onTap: () => Navigator.pushNamed(context, '/shipper_order', arguments: o.id),
      trailing: [
        Text(_time(o.delivery?.deliveredAt),
            style: const TextStyle(fontSize: 12, color: AppColors.muted)),
        Text(cod ? 'Thu ${formatMoney(o.codAmount)}' : 'Trả trước',
            style: const TextStyle(fontWeight: FontWeight.w700)),
        if (cod)
          Text(o.codSettled ? 'Đã nộp' : 'Chưa nộp',
              style: TextStyle(
                fontSize: 11.5,
                fontWeight: FontWeight.w700,
                color: o.codSettled ? AppColors.success : AppColors.warning,
              )),
      ],
    );
  }
}

class _FailedTile extends StatelessWidget {
  final ShipperFailure failure;

  const _FailedTile({required this.failure});

  @override
  Widget build(BuildContext context) {
    final f = failure;
    return _Tile(
      icon: const Icon(Icons.cancel_rounded, color: AppColors.danger),
      title: f.orderCode,
      subtitle: f.reason,
      subtitleColor: AppColors.danger,
      onTap: () => _showFailure(context, f),
      trailing: [
        Text(_time(f.at), style: const TextStyle(fontSize: 12, color: AppColors.muted)),
        const Text('Thất bại',
            style: TextStyle(fontWeight: FontWeight.w700, color: AppColors.danger)),
      ],
    );
  }
}

/// Chi tiết một lần giao thất bại (từ sổ, vì đơn gốc có thể đã chuyển
/// cho shipper khác).
Future<void> _showFailure(BuildContext context, ShipperFailure f) => showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      builder: (ctx) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Text(f.orderCode,
                        style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w900)),
                  ),
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                    decoration: BoxDecoration(
                      color: AppColors.dangerSoft,
                      borderRadius: BorderRadius.circular(8),
                    ),
                    child: const Text('Giao thất bại',
                        style: TextStyle(
                            fontSize: 12, fontWeight: FontWeight.w700, color: AppColors.danger)),
                  ),
                ],
              ),
              const SizedBox(height: 12),
              _InfoRow(label: 'Thời gian', value: formatDateTime(f.at)),
              _InfoRow(label: 'Lý do', value: f.reason),
              _InfoRow(label: 'Đã gọi khách', value: '${f.callAttempts} lần'),
              _InfoRow(label: 'Địa chỉ', value: f.address),
              _InfoRow(
                  label: 'Đơn hàng', value: '${formatMoney(f.total)} · ${f.paymentMethod.label}'),
              if (f.attempt > 0) _InfoRow(label: 'Lần thất bại', value: 'Lần ${f.attempt + 1}'),
            ],
          ),
        ),
      ),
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
              Text(label, style: const TextStyle(fontSize: 12, color: AppColors.muted)),
            ],
          ),
        ),
      );
}
