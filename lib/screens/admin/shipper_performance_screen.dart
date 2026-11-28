import 'package:flutter/material.dart';

import '../../services/shipper_performance_service.dart';
import '../../theme/app_theme.dart';
import '../../widgets/date_range_bar.dart';
import '../../widgets/meow_ui.dart';

/// Admin: hiệu suất shipper (O36) – lời mời, nhận, từ chối, hết giờ, tỉ lệ
/// từ chối, giao xong, giao thất bại theo khoảng thời gian.
class ShipperPerformanceScreen extends StatefulWidget {
  const ShipperPerformanceScreen({super.key});

  @override
  State<ShipperPerformanceScreen> createState() => _ShipperPerformanceScreenState();
}

class _ShipperPerformanceScreenState extends State<ShipperPerformanceScreen> {
  DayRange _range = DayRange.today();
  late Future<List<ShipperPerformance>> _future = _load();

  Future<List<ShipperPerformance>> _load() =>
      ShipperPerformanceService.load(_range.from, _range.to);

  void _setRange(DayRange r) => setState(() {
        _range = r;
        _future = _load();
      });

  Future<void> _refresh() async {
    final f = _load();
    setState(() => _future = f);
    await f.catchError((_) => const <ShipperPerformance>[]);
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.bg,
      appBar: const MeowHeader(title: 'Hiệu Suất Shipper'),
      body: RefreshIndicator(
        color: AppColors.brand,
        onRefresh: _refresh,
        child: ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
          children: [
            DateRangeBar(value: _range, onChanged: _setRange),
            const SizedBox(height: 12),
            FutureBuilder<List<ShipperPerformance>>(
              future: _future,
              builder: (context, snap) {
                if (snap.connectionState != ConnectionState.done) {
                  return const Padding(
                    padding: EdgeInsets.only(top: 40),
                    child: Center(child: CircularProgressIndicator(color: AppColors.brand)),
                  );
                }
                if (snap.hasError) {
                  return Text('Lỗi tải: ${snap.error}',
                      style: const TextStyle(color: AppColors.danger));
                }
                final rows = snap.data!;
                if (rows.isEmpty) {
                  return const Padding(
                    padding: EdgeInsets.only(top: 40),
                    child: Text('Không có hoạt động giao hàng trong khoảng này',
                        textAlign: TextAlign.center, style: TextStyle(color: AppColors.muted)),
                  );
                }
                return Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    _SummaryCard(rows: rows),
                    const SizedBox(height: 12),
                    for (final r in rows) ...[
                      _ShipperCard(row: r),
                      const SizedBox(height: 10),
                    ],
                  ],
                );
              },
            ),
          ],
        ),
      ),
    );
  }
}

String _rate(double? r) =>
    r == null ? '–' : '${(r * 100).toStringAsFixed(0)}%';

Color _rateColor(double? r) => r == null
    ? AppColors.muted
    : r >= 0.5
        ? AppColors.danger
        : r >= 0.25
            ? AppColors.warning
            : AppColors.success;

class _SummaryCard extends StatelessWidget {
  final List<ShipperPerformance> rows;

  const _SummaryCard({required this.rows});

  @override
  Widget build(BuildContext context) {
    int sum(int Function(ShipperPerformance) f) => rows.fold(0, (s, r) => s + f(r));
    final offered = sum((r) => r.offered);
    final missed = sum((r) => r.declined + r.timeout);
    final rate = offered == 0 ? null : missed / offered;
    return MeowCard(
      padding: const EdgeInsets.all(14),
      child: Row(
        children: [
          _Num('${rows.length}', 'Shipper', AppColors.ink),
          _Num('${sum((r) => r.delivered)}', 'Giao xong', AppColors.success),
          _Num('${sum((r) => r.failed)}', 'Thất bại', AppColors.danger),
          _Num(_rate(rate), 'Tỉ lệ từ chối', _rateColor(rate)),
        ],
      ),
    );
  }
}

class _ShipperCard extends StatelessWidget {
  final ShipperPerformance row;

  const _ShipperCard({required this.row});

  @override
  Widget build(BuildContext context) {
    final r = row;
    return MeowCard(
      padding: const EdgeInsets.all(14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              const Icon(Icons.delivery_dining_rounded, size: 28, color: AppColors.brand),
              const SizedBox(width: 10),
              Expanded(
                child: Text(r.name.isEmpty ? '(không tên)' : r.name,
                    style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 15)),
              ),
              Text('Từ chối ${_rate(r.declineRate)}',
                  style: TextStyle(
                      fontWeight: FontWeight.w800, color: _rateColor(r.declineRate))),
            ],
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              _Num('${r.offered}', 'Lời mời', AppColors.ink),
              _Num('${r.accepted}', 'Đã nhận', AppColors.success),
              _Num('${r.declined}', 'Từ chối',
                  r.declined > 0 ? AppColors.warning : AppColors.muted),
              _Num('${r.timeout}', 'Hết giờ',
                  r.timeout > 0 ? AppColors.warning : AppColors.muted),
            ],
          ),
          const Divider(height: 20),
          Row(
            children: [
              _Num('${r.delivered}', 'Giao xong', AppColors.success),
              _Num('${r.failed}', 'Giao thất bại',
                  r.failed > 0 ? AppColors.danger : AppColors.muted),
            ],
          ),
        ],
      ),
    );
  }
}

class _Num extends StatelessWidget {
  final String value;
  final String label;
  final Color color;

  const _Num(this.value, this.label, this.color);

  @override
  Widget build(BuildContext context) => Expanded(
        child: Column(
          children: [
            Text(value,
                style: TextStyle(fontSize: 19, fontWeight: FontWeight.w900, color: color)),
            Text(label,
                textAlign: TextAlign.center,
                style: const TextStyle(fontSize: 11.5, color: AppColors.muted)),
          ],
        ),
      );
}
