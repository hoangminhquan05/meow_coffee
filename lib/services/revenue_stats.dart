import '../core/enums.dart';
import '../models/order.dart';

enum CancelGroup {
  inStore('Tại quán'),
  abandoned('Bỏ thanh toán VietQR'),
  failed('Sau giao thất bại'),
  customer('Khách hủy'),
  shop('Quán hủy'),
  unknown('Không xác định');

  const CancelGroup(this.label);
  final String label;
}

enum IncidentGroup {
  recovered('Giao lại thành công'),
  cancelledFailed('Hủy sau giao thất bại'),
  cancelledRetry('Hủy khi đang giao lại'),
  retrying('Đang giao lại'),
  waiting('Đang chờ quán xử lý'),
  unknown('Không xác định');

  const IncidentGroup(this.label);
  final String label;
}

CancelGroup? cancelGroup(Order o) {
  if (!o.hasValidCore || !o.isCancelled) return null;
  if (!o.isOnline) return CancelGroup.inStore;
  if (o.abandonedVietqr) return CancelGroup.abandoned;
  if (o.statusBeforeCancel == OrderStatus.deliveryFailed) {
    return CancelGroup.failed;
  }
  if (o.cancelledByRole == 'customer') return CancelGroup.customer;
  if (const {'staff', 'admin'}.contains(o.cancelledByRole) &&
      const {
        OrderStatus.pending,
        OrderStatus.confirmed,
        OrderStatus.preparing,
        OrderStatus.ready,
      }.contains(o.statusBeforeCancel)) {
    return CancelGroup.shop;
  }
  return CancelGroup.unknown;
}

IncidentGroup? incidentGroup(Order o) {
  if (!o.hasValidCore || !o.isOnline || o.failedAttempts.isEmpty) return null;
  return switch (o.status) {
    OrderStatus.completed => IncidentGroup.recovered,
    OrderStatus.deliveryFailed => IncidentGroup.waiting,
    OrderStatus.ready || OrderStatus.delivering => IncidentGroup.retrying,
    OrderStatus.cancelled
        when o.statusBeforeCancel == OrderStatus.deliveryFailed =>
      IncidentGroup.cancelledFailed,
    OrderStatus.cancelled when o.statusBeforeCancel == OrderStatus.ready =>
      IncidentGroup.cancelledRetry,
    _ => IncidentGroup.unknown,
  };
}

bool inProgress(Order o) =>
    o.hasValidCore &&
    o.isOnline &&
    const {
      OrderStatus.pending,
      OrderStatus.confirmed,
      OrderStatus.preparing,
      OrderStatus.ready,
      OrderStatus.delivering,
      OrderStatus.deliveryFailed,
    }.contains(o.status);

bool needsCheck(Order o) =>
    o.dataIssues.isNotEmpty ||
    o.hasHandlerConflict ||
    o.hasValidCore &&
        o.status == OrderStatus.completed &&
        (o.responsiblePerson == null || o.responsiblePerson!.id.isEmpty);

List<String> checkReasons(Order o) {
  final reasons = <String>[...o.dataIssueLabels];
  if (o.hasHandlerConflict) {
    reasons.add('Mâu thuẫn người phụ trách');
  } else if (o.hasValidCore &&
      o.status == OrderStatus.completed &&
      (o.responsiblePerson == null || o.responsiblePerson!.id.isEmpty) &&
      !o.dataIssues.contains('handler')) {
    reasons.add('Thiếu người phụ trách');
  }
  return reasons;
}

List<String> affectedMetrics(Iterable<Order> checkOrders) {
  final metrics = <String>{};
  for (final o in checkOrders) {
    final issues = o.dataIssues;
    if (issues.contains('status') ||
        issues.contains('channel') ||
        issues.contains('total')) {
      metrics.add('Doanh thu / Đơn hoàn tất / TB đơn');
    }
    if (issues.contains('components')) {
      metrics.add('Thành phần doanh thu');
    }
    if (issues.contains('payment_method') ||
        issues.contains('payment_status') ||
        issues.contains('cod')) {
      metrics.add('Phân bổ phương thức');
    }
    if (issues.contains('cod')) {
      metrics.add('COD chưa nộp');
    }
    if (issues.contains('items')) {
      metrics.add('Món bán chạy');
    }
    if (issues.contains('fulfillment')) {
      metrics.add('Theo loại đơn');
    }
    if (issues.contains('handler') ||
        o.hasHandlerConflict ||
        (o.hasValidCore &&
            o.status == OrderStatus.completed &&
            (o.responsiblePerson == null || o.responsiblePerson!.id.isEmpty))) {
      metrics.add('Theo nhân viên');
    }
    if (issues.contains('status_history')) {
      metrics.add('Phân loại hủy / Sự cố giao hàng');
    }
    if (issues.contains('refund')) {
      metrics.add('Khoản hoàn tiền');
    }
  }
  return metrics.toList();
}

/// Shared by cards, dropdowns and the history opened from a card.
class OrderFilter {
  final OrderChannel? channel;
  final String? handlerId;
  final OrderStatus? status;
  final PaymentMethod? method;
  final CancelGroup? cancellation;
  final IncidentGroup? incident;
  final bool onlyInProgress;
  final bool onlyNeedsCheck;
  const OrderFilter({
    this.channel,
    this.handlerId,
    this.status,
    this.method,
    this.cancellation,
    this.incident,
    this.onlyInProgress = false,
    this.onlyNeedsCheck = false,
  });

  bool matches(Order o, {bool defaultList = true}) {
    if (channel != null && (!o.hasValidCore || channel != o.channel)) {
      return false;
    }
    if (handlerId != null && o.responsiblePerson?.id != handlerId) return false;
    if (status != null && (!o.hasValidCore || o.status != status)) return false;
    if (method != null &&
        (o.dataIssues.contains('payment_method') ||
            o.paymentMethod != method)) {
      return false;
    }
    if (onlyNeedsCheck) return needsCheck(o);
    if (!o.hasValidCore) return !defaultList;
    if (cancellation != null) return cancelGroup(o) == cancellation;
    if (incident != null) return incidentGroup(o) == incident;
    if (onlyInProgress) return inProgress(o);
    return !defaultList ||
        !(o.isOnline && o.status == OrderStatus.awaitingPayment ||
            o.abandonedVietqr);
  }
}

class StaffRevenue {
  final String id;
  final String name;
  int inStore = 0, online = 0, revenue = 0;
  StaffRevenue(this.id, this.name);
}

class RevenueStats {
  int revenue = 0,
      completedCount = 0,
      revenueOrderCount = 0,
      cancelledCount = 0;
  int food = 0, shipping = 0, extra = 0, codUnsettled = 0, unallocated = 0;
  int progressCount = 0,
      progressTotal = 0,
      retained = 0,
      lostCod = 0,
      recoveredFees = 0;
  final Map<PaymentMethod, int> byMethod = {};
  final Map<Fulfillment, int> byFulfillment = {};
  final Map<CancelGroup, int> cancellations = {};
  final Map<IncidentGroup, int> incidents = {};
  final Map<String, int> cancelReasons = {};
  final List<Order> checkOrders = [];
  final List<StaffRevenue> staff = [];
  List<MapEntry<String, int>> topProducts = [];
  int get averageOrder =>
      revenueOrderCount == 0 ? 0 : revenue ~/ revenueOrderCount;
  int get incidentCount => incidents.values.fold(0, (s, n) => s + n);

  RevenueStats.from(Iterable<Order> input) {
    final people = <String, StaffRevenue>{};
    final qty = <String, int>{}, names = <String, String>{};
    final orders = {for (final o in input) o.id: o}.values.toList()
      ..sort(
        (a, b) =>
            (b.createdAt ?? DateTime(0)).compareTo(a.createdAt ?? DateTime(0)),
      );
    for (final o in orders) {
      if (needsCheck(o)) checkOrders.add(o);
      if (!o.hasValidCore) continue;
      final cancel = cancelGroup(o);
      if (cancel != null) {
        cancellations.update(cancel, (n) => n + 1, ifAbsent: () => 1);
        if (cancel != CancelGroup.abandoned) cancelledCount++;
        final reason = o.cancelReason?.trim();
        if (reason != null && reason.isNotEmpty) {
          cancelReasons.update(reason, (n) => n + 1, ifAbsent: () => 1);
        }
      }
      final incident = incidentGroup(o);
      if (incident != null) {
        incidents.update(incident, (n) => n + 1, ifAbsent: () => 1);
      }
      if (inProgress(o)) {
        progressCount++;
        if (o.hasValidTotal) progressTotal += o.total;
      }
      if (incident == IncidentGroup.cancelledFailed &&
          o.hasValidComponents &&
          !o.dataIssues.contains('payment_method')) {
        if (o.paymentMethod == PaymentMethod.cash) {
          lostCod += o.total - o.extraFeeTotal;
        }
        if (o.paymentMethod == PaymentMethod.vietqr &&
            !o.dataIssues.contains('payment_status') &&
            o.paymentStatus == PaymentStatus.paid) {
          retained += o.total - o.extraFeeTotal;
        }
      }
      if (o.status != OrderStatus.completed) continue;
      completedCount++;
      for (final i in o.items.where((i) => i.isValidForStats)) {
        qty.update(
          i.productId,
          (n) => n + i.quantity,
          ifAbsent: () => i.quantity,
        );
        names.putIfAbsent(i.productId, () => i.name);
      }
      if (!o.hasValidTotal) continue;
      revenue += o.total;
      revenueOrderCount++;
      if (o.hasValidComponents) {
        food += o.subtotal - o.discount;
        shipping += o.isOnline ? o.deliveryFee : 0;
        extra += o.extraFeeTotal;
        if (incident == IncidentGroup.recovered) {
          recoveredFees += o.extraFeeTotal;
        }
      }
      if (o.hasValidSplit) {
        byMethod.update(
          PaymentMethod.cash,
          (n) => n + o.cashPart!,
          ifAbsent: () => o.cashPart!,
        );
        byMethod.update(
          PaymentMethod.vietqr,
          (n) => n + o.vietqrPart!,
          ifAbsent: () => o.vietqrPart!,
        );
      } else {
        unallocated += o.total;
      }
      if (!o.dataIssues.contains('fulfillment')) {
        byFulfillment.update(
          o.fulfillment,
          (n) => n + o.total,
          ifAbsent: () => o.total,
        );
      }
      if (o.isOnline &&
          !o.dataIssues.contains('cod') &&
          o.codAmount > 0 &&
          !o.codSettled) {
        codUnsettled += o.codAmount;
      }
      final person = o.responsiblePerson;
      final id = person?.id.isNotEmpty == true ? person!.id : '';
      final row = people.putIfAbsent(
        id,
        () => StaffRevenue(id, person?.name ?? 'Cần kiểm tra'),
      );
      if (o.isOnline) {
        row.online++;
      } else {
        row.inStore++;
      }
      row.revenue += o.total;
    }
    staff.addAll(
      people.values.toList()..sort((a, b) => b.revenue.compareTo(a.revenue)),
    );
    topProducts =
        qty.entries
            .map((e) => MapEntry(names[e.key] ?? e.key, e.value))
            .toList()
          ..sort((a, b) => b.value.compareTo(a.value));
    topProducts = topProducts.take(5).toList();
  }
}
