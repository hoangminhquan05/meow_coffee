import 'package:flutter/material.dart';

import '../../models/payment_transaction.dart';
import '../../services/online_order_service.dart';
import '../../services/payment_review_service.dart';
import '../../theme/app_theme.dart';
import '../../utils/formatters.dart';
import '../../widgets/count_badge.dart';
import '../../widgets/meow_ui.dart';

/// Admin: "Giao dịch cần kiểm tra" (O6) – tiền về không khớp đơn
/// (thiếu/thừa, sai nội dung, đơn đã hủy / hết hạn…).
class PaymentReviewsScreen extends StatefulWidget {
  const PaymentReviewsScreen({super.key});

  @override
  State<PaymentReviewsScreen> createState() => _PaymentReviewsScreenState();
}

class _PaymentReviewsScreenState extends State<PaymentReviewsScreen> {
  late final _pending = PaymentReviewService.watchPending();
  late final _resolved = PaymentReviewService.watchResolved();

  @override
  Widget build(BuildContext context) {
    return DefaultTabController(
      length: 2,
      child: Scaffold(
        appBar: const MeowHeader(title: 'Giao dịch cần kiểm tra'),
        body: Column(
          children: [
            const MeowTabStrip(
              tabs: [
                Tab(
                  child: LiveCountBadge(
                    watch: PaymentReviewService.watchPendingCount,
                    // Chừa chỗ để số đỏ không che chữ.
                    child: Padding(
                      padding: EdgeInsets.symmetric(horizontal: 14, vertical: 4),
                      child: Text('Cần xử lý'),
                    ),
                  ),
                ),
                Tab(text: 'Đã xử lý'),
              ],
            ),
            Expanded(
              child: TabBarView(
                children: [
                  _TxList(
                      stream: _pending, empty: 'Không có giao dịch cần kiểm tra'),
                  _TxList(stream: _resolved, empty: 'Chưa có giao dịch đã xử lý'),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _TxList extends StatelessWidget {
  final Stream<List<PaymentTransaction>> stream;
  final String empty;

  const _TxList({required this.stream, required this.empty});

  @override
  Widget build(BuildContext context) {
    return StreamBuilder<List<PaymentTransaction>>(
      stream: stream,
      builder: (context, snap) {
        if (snap.hasError) {
          return MeowEmptyState(
            icon: Icons.error_outline_rounded,
            title: 'Không tải được giao dịch',
            message: '${snap.error}',
          );
        }
        if (!snap.hasData) {
          return const Center(child: CircularProgressIndicator(color: AppColors.brand));
        }
        final list = snap.data!;
        if (list.isEmpty) {
          return MeowEmptyState(
              icon: Icons.account_balance_outlined, title: empty);
        }
        return ListView.separated(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
          itemCount: list.length,
          separatorBuilder: (_, _) => const SizedBox(height: 12),
          itemBuilder: (_, i) => _TxCard(tx: list[i]),
        );
      },
    );
  }
}

class _TxCard extends StatelessWidget {
  final PaymentTransaction tx;

  const _TxCard({required this.tx});

  Future<void> _attach(BuildContext context) async {
    final result = await showDialog<({String code, String note})>(
      context: context,
      builder: (_) => _AttachDialog(suggestedCode: tx.orderCode),
    );
    if (result == null || !context.mounted) return;
    try {
      await OnlineOrderService.attachPayment(tx.id, result.code, note: result.note);
      if (!context.mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Đã gắn vào đơn ${result.code.toUpperCase()}')),
      );
    } on OnlineOrderError catch (e) {
      if (!context.mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    }
  }

  Future<void> _dismiss(BuildContext context) async {
    final note = await showDialog<String>(
      context: context,
      builder: (_) => const _NoteDialog(),
    );
    if (note == null || !context.mounted) return;
    try {
      await OnlineOrderService.dismissPayment(tx.id, note);
      if (!context.mounted) return;
      ScaffoldMessenger.of(context)
          .showSnackBar(const SnackBar(content: Text('Đã đánh dấu đã xử lý')));
    } on OnlineOrderError catch (e) {
      if (!context.mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    }
  }

  @override
  Widget build(BuildContext context) {
    return MeowCard(
      borderColor: tx.needsReview ? AppColors.warning : AppColors.border,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Text(formatMoney(tx.amount),
                  style: const TextStyle(
                      fontSize: 16, fontWeight: FontWeight.w800, color: AppColors.brand)),
              const Spacer(),
              Text(formatDateTime(tx.receivedAt),
                  style: const TextStyle(fontSize: 12, color: AppColors.muted)),
            ],
          ),
          const SizedBox(height: 4),
          SelectableText('Nội dung: ${tx.content}', style: const TextStyle(fontSize: 14)),
          const SizedBox(height: 2),
          Text(
            [
              if (tx.gateway.isNotEmpty) tx.gateway,
              if (tx.referenceCode.isNotEmpty) 'Mã GD ${tx.referenceCode}',
              if (tx.orderCode != null) 'Mã đơn nhận ra: ${tx.orderCode}',
            ].join(' · '),
            style: const TextStyle(fontSize: 12, color: AppColors.muted),
          ),
          if (tx.reasonText != null && tx.needsReview) ...[
            const SizedBox(height: 6),
            Text('Lý do: ${tx.reasonText}',
                style: const TextStyle(
                    fontSize: 13, fontWeight: FontWeight.w600, color: AppColors.warning)),
          ],
          if (!tx.needsReview) ...[
            const SizedBox(height: 6),
            Text(
              '${tx.resolution == 'attached' ? 'Đã gắn vào đơn ${tx.orderCode}' : 'Đã xử lý ngoài app'}'
              '${tx.resolvedByName != null ? ' · ${tx.resolvedByName}' : ''}'
              ' · ${formatDateTime(tx.resolvedAt)}'
              '${(tx.note ?? '').isNotEmpty ? '\nGhi chú: ${tx.note}' : ''}',
              style: const TextStyle(fontSize: 13, color: AppColors.success),
            ),
          ],
          if (tx.needsReview) ...[
            const SizedBox(height: 10),
            Row(
              children: [
                Expanded(
                  child: MeowSecondaryButton(
                    label: 'Đã xử lý',
                    height: 44,
                    onPressed: () => _dismiss(context),
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: MeowPrimaryButton(
                    label: 'Gắn vào đơn',
                    height: 44,
                    onPressed: () => _attach(context),
                  ),
                ),
              ],
            ),
          ],
        ],
      ),
    );
  }
}

class _AttachDialog extends StatefulWidget {
  final String? suggestedCode;

  const _AttachDialog({this.suggestedCode});

  @override
  State<_AttachDialog> createState() => _AttachDialogState();
}

class _AttachDialogState extends State<_AttachDialog> {
  late final _code = TextEditingController(text: widget.suggestedCode ?? 'ON-');
  final _note = TextEditingController();

  @override
  void dispose() {
    _code.dispose();
    _note.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final valid = RegExp(r'^ON-\d{6}-\d{3}$', caseSensitive: false).hasMatch(_code.text.trim());
    return AlertDialog(
      title: const Text('Gắn vào đơn'),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          const Text(
            'Đơn phải là đơn VietQR đang chờ thanh toán hoặc bị hủy do quá hạn. '
            'Đơn sẽ thành "đã thanh toán – chờ xác nhận".',
            style: TextStyle(fontSize: 13, color: AppColors.muted, height: 1.4),
          ),
          const SizedBox(height: 16),
          MeowFormField(
            label: 'Mã đơn',
            controller: _code,
            hintText: 'ON-ddMMyy-NNN',
            onChanged: (_) => setState(() {}),
          ),
          const SizedBox(height: 14),
          MeowFormField(
            label: 'Ghi chú (không bắt buộc)',
            controller: _note,
          ),
        ],
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(context), child: const Text('Hủy')),
        FilledButton(
          onPressed: valid
              ? () => Navigator.pop(context, (code: _code.text.trim(), note: _note.text.trim()))
              : null,
          child: const Text('Gắn'),
        ),
      ],
    );
  }
}

class _NoteDialog extends StatefulWidget {
  const _NoteDialog();

  @override
  State<_NoteDialog> createState() => _NoteDialogState();
}

class _NoteDialogState extends State<_NoteDialog> {
  final _note = TextEditingController();

  @override
  void dispose() {
    _note.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: const Text('Đã xử lý'),
      content: TextField(
        controller: _note,
        autofocus: true,
        maxLines: 3,
        onChanged: (_) => setState(() {}),
        decoration: const InputDecoration(
          labelText: 'Ghi chú *',
          hintText: 'Ví dụ: đã hoàn 85.000đ cho khách qua STK …',
        ),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(context), child: const Text('Hủy')),
        FilledButton(
          onPressed: _note.text.trim().isEmpty
              ? null
              : () => Navigator.pop(context, _note.text.trim()),
          child: const Text('Xác nhận'),
        ),
      ],
    );
  }
}
