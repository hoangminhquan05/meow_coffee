import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../models/order.dart';
import '../../models/shipper_status.dart';
import '../../providers/session_provider.dart';
import '../../services/shipper_order_service.dart';
import '../../services/shipper_service.dart';
import '../../theme/app_theme.dart';
import '../../utils/formatters.dart';
import '../../widgets/date_range_bar.dart';
import '../../widgets/meow_ui.dart';
import 'shift_offer_stats.dart';

/// Lọc theo tiền COD của đơn đã giao.
enum CodFilter {
  all('Tất cả'),
  unsettled('Chưa nộp'),
  settled('Đã nộp');

  final String label;
  const CodFilter(this.label);

  bool matches(Order o) => switch (this) {
        CodFilter.all => true,
        CodFilter.unsettled => o.codAmount > 0 && !o.codSettled,
        CodFilter.settled => o.codAmount > 0 && o.codSettled,
      };
}

/// Tổng hợp một nhóm đơn đã giao.
class DoneSummary {
  final int count;
  final int codTotal;
  final int prepaid;

  const DoneSummary({required this.count, required this.codTotal, required this.prepaid});

  factory DoneSummary.of(Iterable<Order> orders) {
    var count = 0, cod = 0, prepaid = 0;
    for (final o in orders) {
      count++;
      cod += o.codAmount;
      if (o.codAmount == 0) prepaid++;
    }
    return DoneSummary(count: count, codTotal: cod, prepaid: prepaid);
  }
}

/// Gom đơn theo ngày giao (giữ thứ tự đầu vào: mới nhất trước).
Map<DateTime, List<Order>> groupByDeliveredDay(List<Order> orders) {
  final out = <DateTime, List<Order>>{};
  for (final o in orders) {
    final t = o.delivery?.deliveredAt ?? o.createdAt ?? DateTime(0);
    out.putIfAbsent(DateTime(t.year, t.month, t.day), () => []).add(o);
  }
  return out;
}

String _weekday(DateTime d) =>
    d.weekday == DateTime.sunday ? 'Chủ nhật' : 'Thứ ${d.weekday + 1}';

String _two(int n) => n.toString().padLeft(2, '0');

/// Tab "Lịch sử" của shipper: đơn đã giao theo khoảng ngày, lọc tiền COD.
/// Chọn "Hôm nay" thì vẫn có số liệu ca như tab "Hôm nay" cũ.
class ShipperHistoryScreen extends StatefulWidget {
  const ShipperHistoryScreen({super.key});

  @override
  State<ShipperHistoryScreen> createState() => _ShipperHistoryScreenState();
}

class _ShipperHistoryScreenState extends State<ShipperHistoryScreen> {
  DayRange _range = DayRange.today();
  CodFilter _cod = CodFilter.all;
  Stream<List<Order>>? _stream;
  DayRange? _streamRange;

  Stream<List<Order>> _orders(String uid) {
    if (_stream == null || _streamRange != _range) {
      _streamRange = _range;
      _stream = ShipperOrderService.watchDone(uid, _range.from, _range.to);
    }
    return _stream!;
  }

  @override
  Widget build(BuildContext context) {
    final uid = context.read<SessionProvider>().uid;
    final isToday = _range == DayRange.today();
    return Scaffold(
      backgroundColor: AppColors.bg,
      appBar: AppBar(
        title: const Text('Lịch Sử Giao Hàng'),
        automaticallyImplyLeading: false,
        backgroundColor: AppColors.bg,
      ),
      body: StreamBuilder<List<Order>>(
        stream: _orders(uid),
        builder: (context, snap) {
          final all = snap.data ?? const <Order>[];
          final shown = all.where(_cod.matches).toList();
          return ListView(
            padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
            children: [
              DateRangeBar(value: _range, onChanged: (r) => setState(() => _range = r)),
              const SizedBox(height: 12),
              if (isToday) _TodayStats(uid: uid) else _RangeStats(summary: DoneSummary.of(all)),
              const SizedBox(height: 14),
              Wrap(
                spacing: 8,
                children: [
                  for (final f in CodFilter.values)
                    ChoiceChip(
                      label: Text(f == CodFilter.all ? 'Tất cả' : 'COD ${f.label.toLowerCase()}'),
                      selected: _cod == f,
                      selectedColor: AppColors.soft,
                      onSelected: (_) => setState(() => _cod = f),
                    ),
                ],
              ),
              const SizedBox(height: 12),
              if (snap.hasError)
                Text('Không tải được danh sách: ${snap.error}',
                    style: const TextStyle(color: AppColors.danger))
              else if (!snap.hasData)
                const Padding(
                  padding: EdgeInsets.all(24),
                  child: Center(child: CircularProgressIndicator(color: AppColors.brand)),
                )
              else if (shown.isEmpty)
                MeowCard(
                  padding: const EdgeInsets.all(16),
                  child: Text(
                    all.isEmpty
                        ? (isToday ? 'Chưa giao đơn nào hôm nay.' : 'Không có đơn nào trong khoảng này.')
                        : 'Không có đơn khớp bộ lọc.',
                    style: const TextStyle(color: AppColors.muted),
                  ),
                )
              else
                for (final e in groupByDeliveredDay(shown).entries) ...[
                  _DayHeader(day: e.key, orders: e.value),
                  for (final o in e.value) _DoneTile(order: o),
                  const SizedBox(height: 6),
                ],
            ],
          );
        },
      ),
    );
  }
}

/// Số liệu trong ngày (lấy từ trạng thái shipper, gồm cả đơn thất bại).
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
  final DoneSummary summary;

  const _RangeStats({required this.summary});

  @override
  Widget build(BuildContext context) => Row(
        children: [
          _Stat(label: 'Đã giao', value: '${summary.count}', color: AppColors.success),
          const SizedBox(width: 10),
          _Stat(label: 'COD đã thu', value: formatMoney(summary.codTotal), color: AppColors.warning),
          const SizedBox(width: 10),
          _Stat(label: 'Trả trước', value: '${summary.prepaid}', color: AppColors.brand),
        ],
      );
}

class _DayHeader extends StatelessWidget {
  final DateTime day;
  final List<Order> orders;

  const _DayHeader({required this.day, required this.orders});

  @override
  Widget build(BuildContext context) {
    final s = DoneSummary.of(orders);
    return Padding(
      padding: const EdgeInsets.only(top: 4, bottom: 8),
      child: Text(
        [
          '${_weekday(day)}, ${_two(day.day)}/${_two(day.month)}'.toUpperCase(),
          '${s.count} đơn',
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
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: MeowCard(
        padding: const EdgeInsets.all(14),
        onTap: () => Navigator.pushNamed(context, '/shipper_order', arguments: o.id),
        child: Row(
          children: [
            const Icon(Icons.check_circle_rounded, color: AppColors.success),
            const SizedBox(width: 10),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(o.orderCode, style: const TextStyle(fontWeight: FontWeight.w800)),
                  Text(o.delivery?.addressText ?? '',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(color: AppColors.muted, fontSize: 12)),
                ],
              ),
            ),
            const SizedBox(width: 8),
            Column(
              crossAxisAlignment: CrossAxisAlignment.end,
              children: [
                Text(formatDateTime(o.delivery?.deliveredAt).split(' ').last,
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
            ),
            const Icon(Icons.chevron_right_rounded, color: AppColors.mutedLight),
          ],
        ),
      ),
    );
  }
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
