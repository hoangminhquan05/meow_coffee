import 'dart:async';

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../models/order.dart';
import '../../models/shipper_status.dart';
import '../../providers/session_provider.dart';
import '../../services/cod_service.dart';
import '../../theme/app_theme.dart';
import '../../utils/formatters.dart';
import '../../widgets/meow_ui.dart';

/// Admin: đối soát tiền COD shipper đang giữ (O23). Mỗi shipper một thẻ với
/// các đơn đã thu chưa nộp; bấm "Đã nộp" để chốt tất cả trong một lần.
class CodSettlementScreen extends StatefulWidget {
  const CodSettlementScreen({super.key});

  @override
  State<CodSettlementScreen> createState() => _CodSettlementScreenState();
}

class _CodSettlementScreenState extends State<CodSettlementScreen> {
  late final StreamSubscription<List<Order>> _ordersSub;
  late final StreamSubscription<List<ShipperStatus>> _statusSub;
  // Nghe một lần trong State (không dùng StreamBuilder): danh sách phía trên
  // đổi độ dài sau khi chốt → StreamBuilder bị dựng lại và nghe lại stream
  // Firestore single-subscription → kẹt ở trạng thái đang tải.
  late final StreamSubscription<List<CodSettlement>> _recentSub;
  List<CodSettlement>? _recent;
  Object? _recentError;
  List<Order>? _orders;
  List<ShipperStatus> _statuses = const [];
  Object? _error;

  @override
  void initState() {
    super.initState();
    _ordersSub = CodService.watchUnsettled().listen(
      (o) => setState(() {
        _orders = o;
        _error = null;
      }),
      onError: (Object e) => setState(() => _error = e),
    );
    _statusSub = CodService.watchStatuses().listen(
      (s) => setState(() => _statuses = s),
      onError: (Object e) => debugPrint('cod statuses error: $e'),
    );
    _recentSub = CodService.watchRecent().listen(
      (r) => setState(() {
        _recent = r;
        _recentError = null;
      }),
      onError: (Object e) => setState(() => _recentError = e),
    );
  }

  @override
  void dispose() {
    _ordersSub.cancel();
    _statusSub.cancel();
    _recentSub.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final orders = _orders;
    return Scaffold(
      backgroundColor: AppColors.bg,
      appBar: const MeowHeader(title: 'Đối Soát COD'),
      body: _error != null
          ? Center(
              child: Padding(
                padding: const EdgeInsets.all(24),
                child: Text('Lỗi tải: $_error',
                    textAlign: TextAlign.center,
                    style: const TextStyle(color: AppColors.danger)),
              ),
            )
          : orders == null
              ? const Center(child: CircularProgressIndicator(color: AppColors.brand))
              : _body(CodService.group(orders, _statuses)),
    );
  }

  Widget _body(List<CodBalance> balances) {
    final total = balances.fold<int>(0, (s, b) => s + b.amount);
    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
      children: [
        if (balances.isEmpty)
          const Padding(
            padding: EdgeInsets.symmetric(vertical: 32),
            child: Text('Không shipper nào đang giữ tiền thu hộ',
                textAlign: TextAlign.center, style: TextStyle(color: AppColors.muted)),
          )
        else ...[
          Text('${balances.length} shipper · tổng chưa nộp ${formatMoney(total)}',
              style: const TextStyle(
                  fontSize: 12, fontWeight: FontWeight.w700, color: AppColors.muted)),
          const SizedBox(height: 8),
          for (final b in balances) ...[
            _BalanceCard(balance: b),
            const SizedBox(height: 10),
          ],
        ],
        const SizedBox(height: 12),
        const Text('ĐÃ CHỐT GẦN ĐÂY',
            style: TextStyle(
                fontSize: 12,
                fontWeight: FontWeight.w700,
                color: Color(0xFF475569),
                letterSpacing: 0.5)),
        const SizedBox(height: 8),
        if (_recentError != null)
          Text('Lỗi tải lịch sử: $_recentError',
              style: const TextStyle(color: AppColors.danger))
        else if (_recent == null)
          const LinearProgressIndicator(color: AppColors.brand)
        else if (_recent!.isEmpty)
          const Text('Chưa có lần chốt nào', style: TextStyle(color: AppColors.muted))
        else
          for (final s in _recent!) _SettlementTile(s),
      ],
    );
  }
}

class _BalanceCard extends StatefulWidget {
  final CodBalance balance;

  const _BalanceCard({required this.balance});

  @override
  State<_BalanceCard> createState() => _BalanceCardState();
}

class _BalanceCardState extends State<_BalanceCard> {
  bool _expanded = false;
  bool _busy = false;

  Future<void> _settle() async {
    final b = widget.balance;
    final ok = await showMeowConfirmDialog(
      context,
      title: 'Đã nhận ${formatMoney(b.amount)}?',
      message: '${b.shipperName} nộp tiền thu hộ của ${b.orders.length} đơn. '
          'Sau khi chốt không sửa được.',
      confirmLabel: 'Đã nộp',
      isDanger: false,
      icon: Icons.payments_outlined,
    );
    if (!ok || !mounted) return;
    setState(() => _busy = true);
    try {
      await CodService.settle(b, context.read<SessionProvider>().personRef);
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
            content: Text('Đã chốt ${formatMoney(b.amount)} của ${b.shipperName}')));
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
            content: Text(e is StateError
                ? e.message
                : 'Không chốt được – dữ liệu vừa thay đổi, vui lòng thử lại')));
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final b = widget.balance;
    return MeowCard(
      padding: const EdgeInsets.all(14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              const Icon(Icons.delivery_dining_rounded, size: 30, color: AppColors.brand),
              const SizedBox(width: 10),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(b.shipperName.isEmpty ? '(không tên)' : b.shipperName,
                        style: const TextStyle(fontWeight: FontWeight.w800)),
                    Text('${b.orders.length} đơn chưa nộp',
                        style: const TextStyle(fontSize: 12.5, color: AppColors.muted)),
                  ],
                ),
              ),
              Text(formatMoney(b.amount),
                  style: const TextStyle(
                      fontSize: 17, fontWeight: FontWeight.w900, color: AppColors.warning)),
            ],
          ),
          if (b.mismatch)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Text(
                'Số đang giữ ghi nhận là ${formatMoney(b.holding!)}, khác tổng các đơn. '
                'Chốt theo tổng các đơn; số đang giữ sẽ trừ tương ứng.',
                style: const TextStyle(fontSize: 12.5, color: AppColors.danger),
              ),
            ),
          if (b.orders.isNotEmpty) ...[
            TextButton.icon(
              style: TextButton.styleFrom(alignment: Alignment.centerLeft),
              onPressed: () => setState(() => _expanded = !_expanded),
              icon: Icon(_expanded ? Icons.expand_less : Icons.expand_more),
              label: Text(_expanded ? 'Ẩn danh sách đơn' : 'Xem danh sách đơn'),
            ),
            if (_expanded)
              for (final o in b.orders)
                InkWell(
                  onTap: () => Navigator.pushNamed(context, '/online_order', arguments: o.id),
                  child: Padding(
                    padding: const EdgeInsets.symmetric(vertical: 4),
                    child: Row(
                      children: [
                        Expanded(
                          child: Text(o.orderCode,
                              style: const TextStyle(fontWeight: FontWeight.w600)),
                        ),
                        Text(formatDateTime(o.codCollectedAt),
                            style: const TextStyle(fontSize: 12, color: AppColors.muted)),
                        const SizedBox(width: 10),
                        Text(formatMoney(o.codAmount)),
                      ],
                    ),
                  ),
                ),
            const SizedBox(height: 4),
            MeowPrimaryButton(
              label: 'Đã nộp ${formatMoney(b.amount)}',
              icon: Icons.check_rounded,
              height: 44,
              isLoading: _busy,
              onPressed: _busy ? null : _settle,
            ),
          ] else
            const Padding(
              padding: EdgeInsets.only(top: 8),
              child: Text(
                'Ghi nhận đang giữ tiền nhưng không còn đơn nào chưa nộp, nên '
                'không chốt được ở đây. Kiểm tra lại với shipper.',
                style: TextStyle(fontSize: 12.5, color: AppColors.muted),
              ),
            ),
        ],
      ),
    );
  }
}

class _SettlementTile extends StatelessWidget {
  final CodSettlement s;

  const _SettlementTile(this.s);

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 6),
        child: Row(
          children: [
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('${s.shipper.name} · ${s.orderCount} đơn',
                      style: const TextStyle(fontWeight: FontWeight.w600)),
                  Text('${formatDateTime(s.createdAt)} · chốt bởi ${s.settledBy.name}',
                      style: const TextStyle(fontSize: 12, color: AppColors.muted)),
                ],
              ),
            ),
            Text(formatMoney(s.amount), style: const TextStyle(fontWeight: FontWeight.w800)),
          ],
        ),
      );
}
