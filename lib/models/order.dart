import 'package:cloud_firestore/cloud_firestore.dart' hide Order;

import 'package:latlong2/latlong.dart';

import '../core/enums.dart';
import 'product.dart';
import 'order_validation.dart';

int _int(dynamic v) => v is num && v.isFinite ? v.round() : 0;
double _double(dynamic v) => v is num && v.isFinite ? v.toDouble() : 0;
List<dynamic> _list(dynamic v) => v is List ? v : const [];
Map<String, dynamic> _map(dynamic v) => v is Map
    ? {for (final e in v.entries) e.key.toString(): e.value}
    : const {};

/// Tham chiếu người (seller, cancelled_by…) – lưu kèm tên để lịch sử không đổi.
class PersonRef {
  final String id;
  final String name;

  const PersonRef({required this.id, required this.name});

  factory PersonRef.fromMap(dynamic raw) {
    final map = raw is Map ? raw : const {};
    return PersonRef(
      id: map['id']?.toString() ?? '',
      name: map['name']?.toString() ?? '',
    );
  }

  Map<String, dynamic> toMap() => {'id': id, 'name': name};
}

/// Một dòng món trong đơn – bản chụp tại thời điểm bán.
class OrderItem {
  final String productId;
  final String name;
  final String category;
  final String size;
  final int unitPrice;
  final int quantity;
  final String note;

  /// Nóng hay lạnh khách đã chọn (món phục vụ cả hai); null = món không có lựa chọn này hoặc đơn cũ.
  final ProductTemperature? temperature;
  final bool isValidForStats;

  const OrderItem({
    required this.productId,
    required this.name,
    required this.category,
    required this.size,
    required this.unitPrice,
    required this.quantity,
    this.note = '',
    this.temperature,
    this.isValidForStats = true,
  });

  int get lineTotal => unitPrice * quantity;

  String get displayName => Product.itemLabel(name, size, temperature);

  factory OrderItem.fromMap(Map<String, dynamic> map) {
    int toInt(dynamic v) => v is num && v.isFinite ? v.round() : 0;
    var temperature = ProductTemperature.choiceFromValue(map['temperature']);
    var note = map['note']?.toString() ?? '';
    // Đơn online: lựa chọn nóng/lạnh nằm ở đầu ghi chú món.
    if (temperature == null) {
      (temperature, note) = ProductTemperature.splitNote(note);
    }
    return OrderItem(
      productId: map['product_id']?.toString() ?? '',
      name: map['name']?.toString() ?? '',
      category: map['category']?.toString() ?? '',
      size: map['size']?.toString() ?? Product.defaultSize,
      unitPrice: toInt(map['unit_price']),
      quantity: toInt(map['quantity']),
      note: note,
      temperature: temperature,
      isValidForStats: validOrderItem(map),
    );
  }

  Map<String, dynamic> toMap() => {
    'product_id': productId,
    'name': name,
    'category': category,
    'size': size,
    'unit_price': unitPrice,
    'quantity': quantity,
    'note': note,
    'temperature': ?temperature?.value,
    'line_total': lineTotal,
  };
}

/// Đơn hàng trong `orders/{id}`.
class Order {
  /// Nhân viên chỉ được hủy đơn của mình trong khoảng thời gian này.
  static const staffCancelWindow = Duration(minutes: 30);

  final String id;
  final String orderCode;
  final OrderChannel channel;
  final Fulfillment fulfillment;
  final int? tableNumber;
  final OrderStatus status;
  final PaymentStatus paymentStatus;
  final PaymentMethod paymentMethod;
  final String? paymentRef;
  final PersonRef? seller;
  final List<OrderItem> items;
  final int subtotal;
  final int discount;
  final int total;
  final String note;
  final DateTime? createdAt;
  final DateTime? cancelledAt;
  final PersonRef? cancelledBy;
  final String? cancelReason;

  // ---- Đơn online (channel = online) ----
  final OrderCustomer? customer;
  final OrderDelivery? delivery;
  final List<StatusEntry> statusHistory;

  /// Hạn chuyển khoản VietQR (đơn `awaiting_payment`).
  final DateTime? paymentExpiresAt;

  /// Món quán đã bỏ khỏi đơn (O16).
  final List<ItemChange> itemChanges;

  /// Hoàn tiền thủ công cho đơn đã trả trước (O32); null nếu không cần.
  final OrderRefund? refund;

  /// Gán shipper (bước 9); null nếu đơn chưa tới "Sẵn sàng".
  final OrderDispatch? dispatch;

  /// Phí phát sinh (giao lại – O33).
  final List<ExtraFee> extraFees;

  /// Các lần giao không thành công.
  final List<FailedAttempt> failedAttempts;

  /// Tiền shipper đã thu khi giao (COD / phí giao lại).
  final int codAmount;

  /// Shipper đã nộp tiền thu hộ cho quán (đối soát COD – O23).
  final bool codSettled;
  final DateTime? codCollectedAt;
  final String? cancelledByRole;
  final int? paidAmount;
  final int? paymentAmountDue;
  final PersonRef? handler;
  final Set<String> dataIssues;

  List<String> get dataIssueLabels => dataIssues
      .map(
        (key) =>
            const {
              'status': 'Trạng thái đơn',
              'channel': 'Kênh bán',
              'total': 'Tổng tiền',
              'components': 'Thành phần tiền',
              'payment_method': 'Phương thức thanh toán',
              'payment_status': 'Trạng thái thanh toán',
              'cod': 'Tiền thu hộ',
              'refund': 'Khoản hoàn tiền',
              'handler': 'Người phụ trách',
              'fulfillment': 'Loại đơn',
              'items': 'Chi tiết món',
              'status_history': 'Lịch sử trạng thái',
            }[key] ??
            'Dữ liệu đơn',
      )
      .toList();

  bool get hasValidCore =>
      !dataIssues.contains('status') && !dataIssues.contains('channel');
  bool get hasValidTotal => !dataIssues.contains('total');
  bool get hasValidComponents =>
      hasValidTotal && !dataIssues.contains('components');
  bool get hasValidSplit =>
      hasValidComponents &&
      !dataIssues.contains('payment_method') &&
      !dataIssues.contains('payment_status') &&
      !dataIssues.contains('cod');
  bool get hasValidRefund => !dataIssues.contains('refund');

  /// Value-based cancellation estimate; pending item refunds are still owed.
  int? get refundAfterCancel => !hasValidComponents || !hasValidRefund
      ? null
      : total -
            extraFeeTotal +
            (refund?.isPending == true ? refund!.amount : 0);

  OrderStatus? get statusBeforeCancel {
    if (!isCancelled) return null;
    final i = statusHistory.lastIndexWhere(
      (e) => e.isValid && e.status == OrderStatus.cancelled,
    );
    return i > 0 && statusHistory[i - 1].isValid
        ? statusHistory[i - 1].status
        : null;
  }

  PersonRef? get _confirmedBy {
    for (final e in statusHistory) {
      if (e.isValid && e.status == OrderStatus.confirmed) {
        return e.byId.isEmpty ? null : PersonRef(id: e.byId, name: e.byName);
      }
    }
    return null;
  }

  bool get hasHandlerConflict =>
      handler != null &&
      _confirmedBy != null &&
      handler!.id != _confirmedBy!.id;
  PersonRef? get handlerOnline =>
      hasHandlerConflict || dataIssues.contains('handler')
      ? null
      : handler ?? _confirmedBy;
  PersonRef? get responsiblePerson => isOnline ? handlerOnline : seller;
  bool get abandonedVietqr =>
      hasValidCore &&
      !dataIssues.contains('payment_method') &&
      !dataIssues.contains('payment_status') &&
      isOnline &&
      isCancelled &&
      paymentMethod == PaymentMethod.vietqr &&
      paymentStatus == PaymentStatus.unpaid &&
      const {'customer', 'system'}.contains(cancelledByRole);
  int? get cashPart => !hasValidSplit
      ? null
      : paymentMethod == PaymentMethod.cash
      ? total
      : codAmount;
  int? get vietqrPart => !hasValidSplit
      ? null
      : paymentMethod == PaymentMethod.vietqr
      ? total - codAmount
      : 0;

  const Order({
    required this.id,
    required this.orderCode,
    required this.channel,
    required this.fulfillment,
    required this.tableNumber,
    required this.status,
    required this.paymentStatus,
    required this.paymentMethod,
    required this.paymentRef,
    required this.seller,
    required this.items,
    required this.subtotal,
    required this.discount,
    required this.total,
    required this.note,
    required this.createdAt,
    this.cancelledAt,
    this.cancelledBy,
    this.cancelReason,
    this.customer,
    this.delivery,
    this.statusHistory = const [],
    this.paymentExpiresAt,
    this.itemChanges = const [],
    this.refund,
    this.dispatch,
    this.extraFees = const [],
    this.failedAttempts = const [],
    this.codAmount = 0,
    this.codSettled = false,
    this.codCollectedAt,
    this.cancelledByRole,
    this.paidAmount,
    this.paymentAmountDue,
    this.handler,
    this.dataIssues = const {},
  });

  /// Tổng phí phát sinh.
  int get extraFeeTotal => extraFees.fold(0, (s, f) => s + f.amount);

  /// Số tiền shipper phải thu khi giao (giống Worker amountToCollect):
  /// COD thu cả đơn; VietQR chỉ thu phí giao lại.
  int get amountToCollect {
    if (paymentMethod == PaymentMethod.cash) {
      return paymentStatus == PaymentStatus.paid ? 0 : total;
    }
    return extraFeeTotal;
  }

  /// Phí giao hàng (0 nếu không phải đơn giao).
  int get deliveryFee => delivery?.fee ?? 0;

  bool get isCancelled => status == OrderStatus.cancelled;
  bool get isOnline => channel == OrderChannel.online;

  /// Nội dung chuyển khoản VietQR: mã đơn bỏ dấu gạch ("ON231126005").
  String get transferContent => orderCode.replaceAll('-', '');

  /// Thời điểm đơn chuyển sang trạng thái `s` (lần gần nhất), nếu có.
  DateTime? timeOf(OrderStatus s) {
    for (final e in statusHistory.reversed) {
      if (e.isValid && e.status == s) return e.at;
    }
    return null;
  }

  int get totalItems => items.fold(0, (s, i) => s + i.quantity);

  /// "Tại quán · Bàn 5" / "Mang đi".
  String get fulfillmentLabel => tableNumber != null
      ? '${fulfillment.label} · Bàn $tableNumber'
      : fulfillment.label;

  factory Order.fromMap(Map<String, dynamic> map, {required String id}) {
    int toInt(dynamic v) => v is num && v.isFinite ? v.round() : 0;
    DateTime? toDate(dynamic v) => v is Timestamp ? v.toDate() : null;
    final issues = validateOrder(map);
    final rawItems = _list(map['items']);
    final table = map['table_number'];
    return Order(
      id: id,
      orderCode: map['order_code']?.toString() ?? '',
      dataIssues: Set.unmodifiable(issues),
      cancelledByRole: map['cancelled_by'] is Map
          ? (map['cancelled_by'] as Map)['role']?.toString()
          : null,
      paidAmount:
          map['payment'] is Map &&
              validMoney((map['payment'] as Map)['paid_amount'])
          ? _int((map['payment'] as Map)['paid_amount'])
          : null,
      paymentAmountDue:
          map['payment'] is Map &&
              validMoney((map['payment'] as Map)['amount_due'])
          ? _int((map['payment'] as Map)['amount_due'])
          : null,
      handler: map['handler'] is Map && !issues.contains('handler')
          ? PersonRef.fromMap(map['handler'])
          : null,
      channel: OrderChannel.fromValue(map['channel']?.toString()),
      fulfillment: Fulfillment.fromValue(map['fulfillment']?.toString()),
      tableNumber: table is num && table.isFinite ? table.toInt() : null,
      status: OrderStatus.fromValue(map['status']?.toString()),
      paymentStatus: PaymentStatus.fromValue(map['payment_status']?.toString()),
      paymentMethod: PaymentMethod.fromValue(map['payment_method']?.toString()),
      paymentRef: map['payment_ref']?.toString(),
      seller: map['seller'] is Map ? PersonRef.fromMap(map['seller']) : null,
      items: List.unmodifiable(
        rawItems
            .whereType<Map>()
            .map((m) => OrderItem.fromMap(_map(m)))
            .toList(),
      ),
      subtotal: toInt(map['subtotal']),
      discount: toInt(map['discount']),
      total: toInt(map['total']),
      note: map['note']?.toString() ?? '',
      createdAt: toDate(map['created_at']),
      cancelledAt: toDate(map['cancelled_at']),
      cancelledBy: map['cancelled_by'] is Map
          ? PersonRef.fromMap(map['cancelled_by'])
          : null,
      cancelReason: map['cancel_reason']?.toString(),
      customer: map['customer'] is Map
          ? OrderCustomer.fromMap(_map(map['customer']))
          : null,
      delivery: map['delivery'] is Map
          ? OrderDelivery.fromMap(_map(map['delivery']))
          : null,
      statusHistory: List.unmodifiable(
        _list(map['status_history'])
            .map((e) => StatusEntry.fromMap(_map(e)))
            .toList(),
      ),
      paymentExpiresAt: map['payment'] is Map
          ? toDate((map['payment'] as Map)['expires_at'])
          : null,
      itemChanges: List.unmodifiable(
        _list(map['item_changes'])
            .whereType<Map>()
            .map((m) => ItemChange.fromMap(_map(m)))
            .toList(),
      ),
      refund: map['refund'] is Map
          ? OrderRefund.fromMap(_map(map['refund']))
          : null,
      dispatch: map['dispatch'] is Map
          ? OrderDispatch.fromMap(_map(map['dispatch']))
          : null,
      extraFees: List.unmodifiable(
        _list(map['extra_fees'])
            .whereType<Map>()
            .map((m) => ExtraFee.fromMap(_map(m)))
            .toList(),
      ),
      failedAttempts: List.unmodifiable(
        _list(map['failed_attempts'])
            .whereType<Map>()
            .map((m) => FailedAttempt.fromMap(_map(m)))
            .toList(),
      ),
      codAmount: map['cod'] is Map ? toInt((map['cod'] as Map)['amount']) : 0,
      codSettled: map['cod'] is Map && (map['cod'] as Map)['settled'] == true,
      codCollectedAt: map['cod'] is Map
          ? toDate((map['cod'] as Map)['collected_at'])
          : null,
    );
  }

  factory Order.fromDoc(DocumentSnapshot<Map<String, dynamic>> doc) =>
      Order.fromMap(doc.data() ?? const {}, id: doc.id);
}

class OrderCustomer {
  final String id;
  final String name;
  final String phone;

  const OrderCustomer({
    required this.id,
    required this.name,
    required this.phone,
  });

  factory OrderCustomer.fromMap(Map<String, dynamic> m) => OrderCustomer(
    id: m['id']?.toString() ?? '',
    name: m['name']?.toString() ?? '',
    phone: m['phone']?.toString() ?? '',
  );
}

/// Thông tin giao hàng chụp lúc đặt đơn (Worker ghi).
class OrderDelivery {
  final String receiverName;
  final String receiverPhone;
  final String addressText;
  final String note;
  final double distanceKm;
  final bool distanceEstimated;
  final int fee;
  final PersonRef? shipper;
  final String? shipperPhone;
  final LatLng? location;
  final DateTime? assignedAt;
  final DateTime? pickedUpAt;
  final DateTime? arrivedAt;
  final DateTime? deliveredAt;
  final List<DateTime> callAttempts;

  const OrderDelivery({
    required this.receiverName,
    required this.receiverPhone,
    required this.addressText,
    required this.note,
    required this.distanceKm,
    required this.distanceEstimated,
    required this.fee,
    this.shipper,
    this.shipperPhone,
    this.location,
    this.assignedAt,
    this.pickedUpAt,
    this.arrivedAt,
    this.deliveredAt,
    this.callAttempts = const [],
  });

  factory OrderDelivery.fromMap(Map<String, dynamic> m) {
    final shipper = m['shipper'];
    final loc = m['location'];
    DateTime? ts(dynamic v) => v is Timestamp ? v.toDate() : null;
    return OrderDelivery(
      receiverName: m['receiver_name']?.toString() ?? '',
      receiverPhone: m['receiver_phone']?.toString() ?? '',
      addressText: m['address_text']?.toString() ?? '',
      note: m['note']?.toString() ?? '',
      distanceKm: _double(m['distance_km']),
      distanceEstimated: m['distance_source'] == 'haversine',
      fee: _int(m['fee']),
      shipper: shipper is Map ? PersonRef.fromMap(shipper) : null,
      shipperPhone: shipper is Map ? shipper['phone']?.toString() : null,
      location: loc is Map && loc['lat'] is num && loc['lng'] is num
          ? LatLng(
              (loc['lat'] as num).toDouble(),
              (loc['lng'] as num).toDouble(),
            )
          : null,
      assignedAt: ts(m['assigned_at']),
      pickedUpAt: ts(m['picked_up_at']),
      arrivedAt: ts(m['arrived_at']),
      deliveredAt: ts(m['delivered_at']),
      callAttempts: _list(m['call_attempts'])
          .whereType<Timestamp>()
          .map((t) => t.toDate())
          .toList(),
    );
  }
}

class StatusEntry {
  final OrderStatus status;
  final DateTime? at;
  final String byRole;
  final String byName;
  final String byId;
  final bool isValid;

  const StatusEntry({
    required this.status,
    required this.at,
    required this.byRole,
    this.byName = '',
    this.byId = '',
    this.isValid = true,
  });

  factory StatusEntry.fromMap(Map<String, dynamic> m) {
    final at = m['at'];
    final by = m['by'];
    return StatusEntry(
      status: OrderStatus.fromValue(m['status']?.toString()),
      isValid: OrderStatus.values.any((e) => e.value == m['status']),
      byId: by is Map ? by['id']?.toString() ?? '' : '',
      at: at is Timestamp ? at.toDate() : null,
      byRole: by is Map ? (by['role']?.toString() ?? '') : '',
      byName: by is Map ? (by['name']?.toString() ?? '') : '',
    );
  }
}

/// Một lần quán bỏ món (cả dòng hoặc bớt số lượng) – O16.
class ItemChange {
  final DateTime? at;
  final PersonRef by;
  final String name;
  final String size;
  final ProductTemperature? temperature;
  final int quantity;
  final int amount;
  final String reason;

  const ItemChange({
    required this.at,
    required this.by,
    required this.name,
    required this.size,
    this.temperature,
    required this.quantity,
    required this.amount,
    required this.reason,
  });

  String get displayName => Product.itemLabel(name, size, temperature);

  factory ItemChange.fromMap(Map<String, dynamic> m) {
    final removed = m['removed'] is Map ? m['removed'] as Map : const {};
    final at = m['at'];
    return ItemChange(
      at: at is Timestamp ? at.toDate() : null,
      by: PersonRef.fromMap(m['by']),
      name: removed['name']?.toString() ?? '',
      size: removed['size']?.toString() ?? Product.defaultSize,
      temperature: ProductTemperature.choiceFromValue(removed['temperature']),
      quantity: _int(removed['quantity']),
      amount: _int(removed['line_total']),
      reason: m['reason']?.toString() ?? '',
    );
  }
}

/// Hoàn tiền thủ công (O32): `amount` là số còn phải hoàn khi `done = false`.
class OrderRefund {
  final bool required;
  final int amount;
  final bool done;
  final PersonRef? doneBy;
  final DateTime? doneAt;
  final String note;

  const OrderRefund({
    required this.required,
    required this.amount,
    required this.done,
    this.doneBy,
    this.doneAt,
    this.note = '',
  });

  bool get isPending => required && !done;

  factory OrderRefund.fromMap(Map<String, dynamic> m) {
    final at = m['done_at'];
    return OrderRefund(
      required: m['required'] == true,
      amount: _int(m['amount']),
      done: m['done'] == true,
      doneBy: m['done_by'] is Map ? PersonRef.fromMap(m['done_by']) : null,
      doneAt: at is Timestamp ? at.toDate() : null,
      note: m['note']?.toString() ?? '',
    );
  }
}

enum DispatchState {
  searching,
  offering,
  assigned,
  noShipper;

  static DispatchState fromValue(String? v) => switch (v) {
    'offering' => offering,
    'assigned' => assigned,
    'no_shipper' => noShipper,
    _ => searching,
  };
}

/// `orders.dispatch` – lời mời shipper (Worker ghi).
class OrderDispatch {
  final DispatchState state;
  final PersonRef? offeredTo;
  final String? offerId;
  final DateTime? expiresAt;
  final List<String> declinedBy;
  final int attempts;
  final PersonRef? manualBy;

  const OrderDispatch({
    required this.state,
    this.offeredTo,
    this.offerId,
    this.expiresAt,
    this.declinedBy = const [],
    this.attempts = 0,
    this.manualBy,
  });

  factory OrderDispatch.fromMap(Map<String, dynamic> m) {
    final exp = m['expires_at'];
    return OrderDispatch(
      state: DispatchState.fromValue(m['state']?.toString()),
      offeredTo: m['offered_to'] is Map
          ? PersonRef.fromMap(m['offered_to'])
          : null,
      offerId: m['offer_id']?.toString(),
      expiresAt: exp is Timestamp ? exp.toDate() : null,
      declinedBy: _list(m['declined_by']).map((e) => e.toString()).toList(),
      attempts: _int(m['attempts']),
      manualBy: m['manual_by'] is Map
          ? PersonRef.fromMap(m['manual_by'])
          : null,
    );
  }
}

class ExtraFee {
  final String reason;
  final int amount;
  final DateTime? at;

  const ExtraFee({required this.reason, required this.amount, this.at});

  String get label => reason == 'redelivery' ? 'Phí giao lại' : 'Phí phát sinh';

  factory ExtraFee.fromMap(Map<String, dynamic> m) {
    final at = m['at'];
    return ExtraFee(
      reason: m['reason']?.toString() ?? '',
      amount: _int(m['amount']),
      at: at is Timestamp ? at.toDate() : null,
    );
  }
}

class FailedAttempt {
  final DateTime? at;
  final PersonRef by;
  final String reason;
  final int callAttempts;

  const FailedAttempt({
    required this.at,
    required this.by,
    required this.reason,
    this.callAttempts = 0,
  });

  factory FailedAttempt.fromMap(Map<String, dynamic> m) {
    final at = m['at'];
    return FailedAttempt(
      at: at is Timestamp ? at.toDate() : null,
      by: PersonRef.fromMap(m['by']),
      reason: m['reason']?.toString() ?? '',
      callAttempts: _int(m['call_attempts']),
    );
  }
}
