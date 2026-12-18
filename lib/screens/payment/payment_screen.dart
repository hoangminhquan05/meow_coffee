import 'dart:async';

import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';

import '../../core/enums.dart';
import '../../models/order.dart';
import '../../models/table_model.dart';
import '../../providers/cart_provider.dart';
import '../../providers/session_provider.dart';
import '../../providers/shop_settings_provider.dart';
import '../../services/in_store_payment_service.dart';
import '../../services/invoice_pdf_service.dart';
import '../../services/order_service.dart';
import '../../services/table_service.dart';
import '../../theme/app_theme.dart';
import '../../utils/formatters.dart';
import '../../utils/vietqr.dart';
import '../../widgets/meow_ui.dart';
import '../../widgets/order_receipt.dart';
import '../../widgets/vietqr_image.dart';

/// Thanh toán bán tại quán (L3 → L7).
class PaymentScreen extends StatefulWidget {
  const PaymentScreen({super.key});

  @override
  State<PaymentScreen> createState() => _PaymentScreenState();
}

class _PaymentScreenState extends State<PaymentScreen> {
  late final TextEditingController _noteController =
      TextEditingController(text: context.read<CartProvider>().orderNote);
  late final Stream<List<TableModel>> _tablesStream = TableService.watchAll();
  // Bản bàn mới nhất từ stream, để kiểm lại bàn trước khi thu tiền.
  List<TableModel> _tables = const [];
  // Bàn đang có khách mà nhân viên đã xác nhận "gọi thêm".
  int? _addOnTable;
  PaymentMethod _method = PaymentMethod.cash;
  bool _isSubmitting = false;

  @override
  void dispose() {
    _noteController.dispose();
    super.dispose();
  }

  // ---------------------------------------------------------------- VietQR

  /// Nội dung chuyển khoản, lưu vào đơn để đối soát (L5).
  String _newPaymentRef() =>
      'MEOW${DateFormat('ddMMyyHHmmss').format(DateTime.now())}';

  String _buildVietQrUrl(int amount, String ref) =>
      buildVietQrUrl(amount: amount, content: ref);

  // ---------------------------------------------------------------- Bàn

  bool _isBusy(int tableNumber) => _tables.any(
    (t) =>
        t.tableNumber == tableNumber && t.status == TableStatus.occupied,
  );

  Future<bool> _confirmAddOn(int tableNumber) => showMeowConfirmDialog(
    context,
    title: 'Bàn $tableNumber đang có khách',
    message: 'Gọi thêm món cho Bàn $tableNumber? Bàn vẫn giữ trạng thái Bận.',
    confirmLabel: 'Gọi thêm',
    cancelLabel: 'Chọn bàn khác',
    isDanger: false,
    icon: Icons.table_restaurant_rounded,
  );

  /// Bàn trống: chọn luôn. Bàn bận: chỉ chọn khi xác nhận gọi thêm.
  Future<void> _pickTable(TableModel table) async {
    final cart = context.read<CartProvider>();
    if (cart.tableNumber == table.tableNumber) return;
    final busy = table.status == TableStatus.occupied;
    if (busy && !await _confirmAddOn(table.tableNumber)) return;
    if (!mounted) return;
    setState(() => _addOnTable = busy ? table.tableNumber : null);
    cart.setTableNumber(table.tableNumber);
  }

  // ---------------------------------------------------------------- Flow

  Future<void> _onConfirmPressed() async {
    final cart = context.read<CartProvider>();
    if (!cart.isReadyToPay || _isSubmitting) return;
    // Bàn đã chọn vừa có khách (máy khác vừa bán) → hỏi lại trước khi thu tiền.
    final table = cart.fulfillment == Fulfillment.dineIn
        ? cart.tableNumber
        : null;
    if (table != null && table != _addOnTable && _isBusy(table)) {
      if (!await _confirmAddOn(table)) {
        cart.setTableNumber(null);
        return;
      }
      if (!mounted) return;
      setState(() => _addOnTable = table);
    }
    final total = cart.total;

    if (_method == PaymentMethod.cash) {
      final ok = await _showCashDialog(total);
      if (ok) await _createOrder(PaymentMethod.cash, null);
    } else {
      final ref = _newPaymentRef();
      final ok = await _showVietQrDialog(total, ref);
      if (ok) await _createOrder(PaymentMethod.vietqr, ref);
    }
  }

  Future<void> _createOrder(PaymentMethod method, String? ref) async {
    final cart = context.read<CartProvider>();
    final session = context.read<SessionProvider>();
    cart.setOrderNote(_noteController.text);
    setState(() => _isSubmitting = true);
    try {
      final order = await OrderService.createInStoreOrder(
        cart: cart,
        method: method,
        seller: session.personRef,
        paymentRef: ref,
        addToBusyTable:
            cart.tableNumber != null && cart.tableNumber == _addOnTable,
      );
      if (!mounted) return;
      // Đơn đã lưu → mới xóa giỏ (L6).
      cart.clear();
      setState(() {
        _isSubmitting = false;
        _addOnTable = null;
      });
      await _showInvoiceDialog(order);
    } catch (e) {
      if (!mounted) return;
      setState(() => _isSubmitting = false);
      // Lỗi → giữ nguyên giỏ, không tạo đơn.
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Không tạo được đơn, vui lòng thử lại. ($e)')),
      );
    }
  }

  // ---------------------------------------------------------------- Dialogs

  Future<bool> _showCashDialog(int total) async {
    final result = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => Dialog(
        backgroundColor: AppColors.surface,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(24)),
        insetPadding: const EdgeInsets.symmetric(horizontal: 24),
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.payments_outlined,
                  size: 40, color: AppColors.brand),
              const SizedBox(height: 10),
              const Text(
                'Thu tiền mặt',
                style: TextStyle(
                  fontWeight: FontWeight.w600,
                  color: AppColors.muted,
                ),
              ),
              const SizedBox(height: 6),
              // Q10: chỉ hiện số tiền phải thu.
              Text(
                'Thu: ${formatMoney(total)}',
                style: const TextStyle(
                  fontSize: 22,
                  fontWeight: FontWeight.w800,
                  color: AppColors.brand,
                ),
              ),
              const SizedBox(height: 20),
              MeowPrimaryButton(
                label: 'Đã nhận tiền',
                height: 48,
                onPressed: () => Navigator.pop(dialogContext, true),
              ),
              const SizedBox(height: 10),
              MeowSecondaryButton(
                label: 'Quay lại',
                height: 46,
                onPressed: () => Navigator.pop(dialogContext, false),
              ),
            ],
          ),
        ),
      ),
    );
    return result ?? false;
  }

  Future<bool> _showVietQrDialog(int total, String ref) async {
    final String qrUrl;
    try {
      qrUrl = _buildVietQrUrl(total, ref);
    } on StateError catch (e) {
      // Thiếu cấu hình VietQR trong .env.
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
      return false;
    }
    // Phiếu chờ để SePay tự xác nhận; lỗi thì vẫn bấm tay "Đã nhận tiền" được.
    final seller = context.read<SessionProvider>().personRef;
    InStorePaymentService.open(ref, total, seller).catchError((Object e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            'Không bật được tự xác nhận ($e). Kiểm tra app ngân hàng rồi bấm "Đã nhận tiền".',
          ),
        ),
      );
    });
    final result = await showDialog<bool>(
      context: context,
      barrierDismissible: false,
      builder: (_) => _VietQrDialog(
        qrUrl: qrUrl,
        total: total,
        paymentRef: ref,
      ),
    );
    return result ?? false;
  }

  Future<void> _showInvoiceDialog(Order order) async {
    await showDialog<void>(
      context: context,
      barrierDismissible: false,
      builder: (dialogContext) => Dialog(
        backgroundColor: AppColors.surface,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(24)),
        insetPadding: const EdgeInsets.symmetric(horizontal: 20),
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(22),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              OrderReceiptView(order: order),
              const SizedBox(height: 18),
              MeowPrimaryButton(
                label: 'Xuất hóa đơn PDF',
                icon: Icons.picture_as_pdf_outlined,
                height: 48,
                onPressed: () => exportInvoicePdf(context, order),
              ),
              const SizedBox(height: 10),
              MeowSecondaryButton(
                label: 'Đơn mới',
                height: 46,
                onPressed: () {
                  Navigator.pop(dialogContext);
                  Navigator.pushNamedAndRemoveUntil(
                    context,
                    '/home',
                    (route) => false,
                  );
                },
              ),
            ],
          ),
        ),
      ),
    );
  }

  // ---------------------------------------------------------------- UI

  @override
  Widget build(BuildContext context) {
    final cart = context.watch<CartProvider>();
    final session = context.watch<SessionProvider>();

    return Scaffold(
      appBar: const MeowHeader(title: 'Thanh toán'),
      body: cart.isEmpty
          ? const MeowEmptyState(
              icon: Icons.shopping_bag_outlined,
              title: 'Giỏ hàng trống',
            )
          : Column(
              children: [
                Expanded(
                  child: SingleChildScrollView(
                    padding: const EdgeInsets.fromLTRB(16, 8, 16, 20),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        _buildItemsCard(cart),
                        const SizedBox(height: 14),
                        _buildOrderInfoCard(cart),
                        const SizedBox(height: 14),
                        _buildPaymentMethodCard(session.user?.name ?? ''),
                      ],
                    ),
                  ),
                ),
              ],
            ),
      // Đặt ở bottomNavigationBar (không nằm trong body) để snackbar tự nổi
      // lên phía trên nút thanh toán thay vì che nút (B4).
      bottomNavigationBar: cart.isEmpty ? null : _buildBottomBar(cart),
    );
  }

  Widget _buildItemsCard(CartProvider cart) {
    return MeowCard(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              const Text('Món', style: meowSectionStyle),
              Text(
                '${cart.totalItems} món',
                style: const TextStyle(
                  fontSize: 12,
                  fontWeight: FontWeight.w700,
                  color: AppColors.brand,
                ),
              ),
            ],
          ),
          const Padding(
            padding: EdgeInsets.symmetric(vertical: 10),
            child: Divider(height: 1, color: AppColors.border),
          ),
          for (final item in cart.items)
            MeowOrderLine(
              name: item.displayName,
              quantity: item.quantity,
              note: item.note,
              total: formatMoney(item.lineTotal),
            ),
        ],
      ),
    );
  }

  Widget _buildOrderInfoCard(CartProvider cart) {
    final isDineIn = cart.fulfillment == Fulfillment.dineIn;
    return MeowCard(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const Text('Loại đơn', style: meowSectionStyle),
          const SizedBox(height: 10),
          SegmentedButton<Fulfillment>(
            segments: const [
              ButtonSegment(
                value: Fulfillment.dineIn,
                label: Text('Tại quán'),
                icon: Icon(Icons.table_restaurant_outlined),
              ),
              ButtonSegment(
                value: Fulfillment.takeaway,
                label: Text('Mang đi'),
                icon: Icon(Icons.takeout_dining_outlined),
              ),
            ],
            selected: {cart.fulfillment},
            onSelectionChanged: (s) => cart.setFulfillment(s.first),
          ),
          if (isDineIn) ...[
            const SizedBox(height: 16),
            const Text('Số bàn *', style: meowLabelStyle),
            const SizedBox(height: 8),
            StreamBuilder<List<TableModel>>(
              stream: _tablesStream,
              builder: (context, snapshot) {
                final tables = snapshot.data ?? const <TableModel>[];
                if (snapshot.hasError) {
                  return Text('Lỗi tải bàn: ${snapshot.error}',
                      style: const TextStyle(color: AppColors.danger));
                }
                if (!snapshot.hasData) {
                  return const LinearProgressIndicator(color: AppColors.brand);
                }
                if (tables.isEmpty) {
                  return const Text(
                    'Chưa có bàn nào, nhờ quản lý thêm bàn.',
                    style: TextStyle(color: AppColors.danger),
                  );
                }
                _tables = tables;
                return Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    for (final t in tables)
                      _TableChip(
                        table: t,
                        selected: cart.tableNumber == t.tableNumber,
                        onTap: () => _pickTable(t),
                      ),
                  ],
                );
              },
            ),
            if (cart.tableNumber == null) ...[
              const SizedBox(height: 6),
              const Text(
                'Vui lòng chọn bàn',
                style: TextStyle(fontSize: 12, color: AppColors.danger),
              ),
            ] else if (cart.tableNumber == _addOnTable) ...[
              const SizedBox(height: 6),
              Text(
                'Gọi thêm cho Bàn ${cart.tableNumber} (bàn đang có khách)',
                style: const TextStyle(fontSize: 12, color: AppColors.muted),
              ),
            ],
          ],
          const SizedBox(height: 16),
          const Text('Ghi chú đơn', style: meowLabelStyle),
          const SizedBox(height: 8),
          TextField(
            controller: _noteController,
            onChanged: cart.setOrderNote,
            minLines: 1,
            maxLines: 3,
            textCapitalization: TextCapitalization.sentences,
            decoration: const InputDecoration(hintText: 'Ví dụ: khách chờ ở cửa'),
          ),
        ],
      ),
    );
  }

  Widget _buildPaymentMethodCard(String cashier) {
    return MeowCard(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text('Phương thức thanh toán', style: meowSectionStyle),
          const SizedBox(height: 10),
          _PaymentMethodTile(
            title: 'Tiền mặt',
            subtitle: 'Thu trực tiếp tại quầy',
            icon: Icons.payments_outlined,
            selected: _method == PaymentMethod.cash,
            onTap: () => setState(() => _method = PaymentMethod.cash),
          ),
          const SizedBox(height: 10),
          _PaymentMethodTile(
            title: 'Chuyển khoản VietQR',
            subtitle: 'Khách quét mã QR bằng app ngân hàng',
            icon: Icons.qr_code_2_rounded,
            selected: _method == PaymentMethod.vietqr,
            onTap: () => setState(() => _method = PaymentMethod.vietqr),
          ),
          const SizedBox(height: 12),
          Text(
            'Thu ngân: $cashier',
            style: const TextStyle(fontSize: 12, color: AppColors.muted),
          ),
        ],
      ),
    );
  }

  Widget _buildBottomBar(CartProvider cart) {
    return MeowBottomBar(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              const Text('Tổng thanh toán', style: meowSectionStyle),
              Text(
                formatMoney(cart.total),
                style: const TextStyle(
                  fontSize: 18,
                  fontWeight: FontWeight.w800,
                  color: AppColors.brand,
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          MeowPrimaryButton(
            label: cart.isReadyToPay
                ? 'Xác nhận thanh toán'
                : 'Chọn bàn để thanh toán',
            isLoading: _isSubmitting,
            onPressed: cart.isReadyToPay && !_isSubmitting
                ? _onConfirmPressed
                : null,
          ),
        ],
      ),
    );
  }
}

/// Xuất PDF và báo kết quả.
Future<void> exportInvoicePdf(BuildContext context, Order order) async {
  try {
    final savedTo = await InvoicePdfService.generateAndSave(
      order,
      context.read<ShopSettingsProvider>().settings,
    );
    if (!context.mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text('Đã xuất hóa đơn: $savedTo')),
    );
  } catch (e) {
    if (!context.mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text('Lỗi xuất PDF: $e')),
    );
  }
}

/// Dialog VietQR (L5). Ảnh QR lỗi → báo lỗi + "Thử lại", không dùng ảnh tĩnh.
/// SePay báo tiền về đúng số tiền → tự đóng như bấm "Đã nhận tiền".
class _VietQrDialog extends StatefulWidget {
  final String qrUrl;
  final int total;
  final String paymentRef;

  const _VietQrDialog({
    required this.qrUrl,
    required this.total,
    required this.paymentRef,
  });

  @override
  State<_VietQrDialog> createState() => _VietQrDialogState();
}

class _VietQrDialogState extends State<_VietQrDialog> {
  bool _qrLoaded = false;
  bool _cancelling = false;
  bool _closed = false;
  StreamSubscription<bool>? _paidSub;

  @override
  void initState() {
    super.initState();
    _paidSub = InStorePaymentService.watchPaid(widget.paymentRef).listen(
      (paid) {
        if (paid) _close(true);
      },
      onError: (Object _) {}, // mất kết nối → vẫn bấm tay được
    );
  }

  @override
  void dispose() {
    _paidSub?.cancel();
    super.dispose();
  }

  void _close(bool received) {
    if (_closed || !mounted) return;
    _closed = true;
    Navigator.pop(context, received);
  }

  Future<void> _cancel() async {
    setState(() => _cancelling = true);
    var paid = false;
    try {
      paid = await InStorePaymentService.cancel(widget.paymentRef);
    } catch (_) {
      // Không hủy được phiếu (mất mạng) → vẫn đóng, không tạo đơn.
    }
    if (paid && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Khách đã chuyển tiền xong nên đơn vẫn được tạo.')),
      );
    }
    _close(paid);
  }

  @override
  Widget build(BuildContext context) {
    return Dialog(
      backgroundColor: AppColors.surface,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(24)),
      insetPadding: const EdgeInsets.symmetric(horizontal: 20),
      child: SingleChildScrollView(
        padding: const EdgeInsets.all(22),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Text(
              'Thanh toán VietQR',
              style: TextStyle(
                fontSize: 16,
                fontWeight: FontWeight.w700,
                color: AppColors.ink,
              ),
            ),
            const SizedBox(height: 4),
            const Text(
              'Khách mở ứng dụng ngân hàng để quét mã.',
              textAlign: TextAlign.center,
              style: TextStyle(fontSize: 13, color: AppColors.muted),
            ),
            const SizedBox(height: 16),
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: AppColors.bg,
                borderRadius: BorderRadius.circular(18),
                border: Border.all(color: AppColors.border),
              ),
              child: VietQrImage(
                url: widget.qrUrl,
                size: 240,
                onLoaded: () {
                  if (!_qrLoaded) setState(() => _qrLoaded = true);
                },
              ),
            ),
            const SizedBox(height: 14),
            Text(
              formatMoney(widget.total),
              style: const TextStyle(
                fontSize: 22,
                fontWeight: FontWeight.w800,
                color: AppColors.brand,
              ),
            ),
            const SizedBox(height: 4),
            Text(
              'Nội dung: ${widget.paymentRef}',
              textAlign: TextAlign.center,
              style: const TextStyle(fontSize: 13, color: AppColors.muted),
            ),
            const SizedBox(height: 10),
            const Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                SizedBox(
                  width: 12,
                  height: 12,
                  child: CircularProgressIndicator(strokeWidth: 2),
                ),
                SizedBox(width: 8),
                Flexible(
                  child: Text(
                    'Đang chờ tiền về. Đúng số tiền thì máy tự xác nhận.',
                    style: TextStyle(fontSize: 12, color: AppColors.muted),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 4),
            const Text(
              'Chờ lâu thì kiểm tra app ngân hàng của quán, thấy tiền về đúng số tiền rồi bấm "Đã nhận tiền".',
              textAlign: TextAlign.center,
              style: TextStyle(fontSize: 12, color: AppColors.mutedLight),
            ),
            const SizedBox(height: 18),
            MeowPrimaryButton(
              label: 'Đã nhận tiền',
              height: 48,
              onPressed: _qrLoaded && !_cancelling ? () => _close(true) : null,
            ),
            const SizedBox(height: 10),
            MeowSecondaryButton(
              label: 'Hủy',
              height: 46,
              onPressed: _cancelling ? null : _cancel,
            ),
          ],
        ),
      ),
    );
  }
}

/// Nút chọn bàn: bàn bận mờ đi, ghi "Bận" (vẫn bấm được để gọi thêm).
class _TableChip extends StatelessWidget {
  final TableModel table;
  final bool selected;
  final VoidCallback onTap;

  const _TableChip({
    required this.table,
    required this.selected,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    final busy = table.status == TableStatus.occupied;
    return Opacity(
      opacity: busy && !selected ? 0.5 : 1,
      child: MeowChoiceChip(
        label: busy
            ? '${table.displayName} · ${TableStatus.occupied.label}'
            : table.displayName,
        selected: selected,
        onSelected: (_) => onTap(),
      ),
    );
  }
}

class _PaymentMethodTile extends StatelessWidget {
  final String title;
  final String subtitle;
  final IconData icon;
  final bool selected;
  final VoidCallback onTap;

  const _PaymentMethodTile({
    required this.title,
    required this.subtitle,
    required this.icon,
    required this.selected,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return InkWell(
      borderRadius: BorderRadius.circular(12),
      onTap: onTap,
      child: Container(
        padding: const EdgeInsets.all(13),
        decoration: BoxDecoration(
          color: selected ? AppColors.bg : AppColors.surface,
          borderRadius: BorderRadius.circular(12),
          border: Border.all(
            color: selected ? AppColors.brand : AppColors.border,
            width: selected ? 1.5 : 1,
          ),
        ),
        child: Row(
          children: [
            Container(
              width: 36,
              height: 36,
              decoration: BoxDecoration(
                color: selected ? AppColors.soft : AppColors.bg,
                borderRadius: BorderRadius.circular(10),
              ),
              child: Icon(
                icon,
                size: 18,
                color: selected ? AppColors.brand : AppColors.muted,
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    title,
                    style: const TextStyle(
                      fontSize: 14,
                      fontWeight: FontWeight.w700,
                      color: AppColors.ink,
                    ),
                  ),
                  Text(
                    subtitle,
                    style: const TextStyle(
                      fontSize: 12,
                      color: AppColors.muted,
                    ),
                  ),
                ],
              ),
            ),
            Icon(
              selected
                  ? Icons.radio_button_checked_rounded
                  : Icons.radio_button_off_rounded,
              color: selected ? AppColors.brand : AppColors.borderSubtle,
            ),
          ],
        ),
      ),
    );
  }
}
