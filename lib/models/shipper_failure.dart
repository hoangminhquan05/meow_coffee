import 'package:cloud_firestore/cloud_firestore.dart';

import '../core/enums.dart';

/// Một lần shipper giao không thành công, chép từ `failed_attempts` của đơn
/// vào sổ riêng `shipper_status/{uid}/failed_deliveries/{orderId}_{attempt}`.
/// Shipper vẫn xem được sau khi đơn đã chuyển cho shipper khác (lúc đó
/// không còn quyền đọc đơn gốc). Rules đối chiếu từng trường với đơn gốc.
class ShipperFailure {
  final String id;
  final String orderId;
  final int attempt;
  final String orderCode;
  final String address;
  final String reason;
  final int callAttempts;
  final int total;
  final PaymentMethod paymentMethod;
  final DateTime? at;

  const ShipperFailure({
    required this.id,
    required this.orderId,
    required this.attempt,
    required this.orderCode,
    required this.address,
    required this.reason,
    required this.callAttempts,
    required this.total,
    required this.paymentMethod,
    required this.at,
  });

  static String docId(String orderId, int attempt) => '${orderId}_$attempt';

  factory ShipperFailure.fromMap(Map<String, dynamic> m, {required String id}) {
    final at = m['at'];
    return ShipperFailure(
      id: id,
      orderId: m['order_id']?.toString() ?? '',
      attempt: (m['attempt'] as num?)?.round() ?? 0,
      orderCode: m['order_code']?.toString() ?? '',
      address: m['address']?.toString() ?? '',
      reason: m['reason']?.toString() ?? '',
      callAttempts: (m['call_attempts'] as num?)?.round() ?? 0,
      total: (m['total'] as num?)?.round() ?? 0,
      paymentMethod: PaymentMethod.fromValue(m['payment_method'] as String?),
      at: at is Timestamp ? at.toDate() : null,
    );
  }

  factory ShipperFailure.fromDoc(DocumentSnapshot<Map<String, dynamic>> d) =>
      ShipperFailure.fromMap(d.data() ?? const {}, id: d.id);

  /// Vị trí các lần thất bại trong `failed_attempts` do [uid] báo.
  static List<int> attemptsBy(Map<String, dynamic> order, String uid) {
    final list = order['failed_attempts'];
    if (list is! List) return const [];
    return [
      for (var i = 0; i < list.length; i++)
        if (list[i] is Map && (list[i] as Map)['by'] is Map && list[i]['by']['id'] == uid) i,
    ];
  }

  /// Bản ghi sổ cho lần thất bại thứ [attempt] của đơn: giữ nguyên giá trị
  /// gốc (kể cả Timestamp) vì Rules so khớp bằng `==` với đơn.
  static Map<String, dynamic> entryFrom(String orderId, Map<String, dynamic> order, int attempt) {
    final f = (order['failed_attempts'] as List)[attempt] as Map;
    final delivery = order['delivery'] is Map ? order['delivery'] as Map : const {};
    return {
      'order_id': orderId,
      'attempt': attempt,
      'order_code': order['order_code'],
      'address': delivery['address_text'] ?? '',
      'reason': f['reason'],
      'call_attempts': f['call_attempts'] ?? 0,
      'total': order['total'],
      'payment_method': order['payment_method'],
      'at': f['at'],
    };
  }
}
