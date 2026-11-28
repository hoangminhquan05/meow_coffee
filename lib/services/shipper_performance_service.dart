import 'package:cloud_firestore/cloud_firestore.dart' hide Order;

import '../core/enums.dart';
import '../core/firestore_paths.dart';
import '../models/order.dart';

/// Một dòng nhật ký lời mời (`dispatch_offers`, Worker ghi).
class OfferLog {
  final String shipperId;
  final String shipperName;

  /// accepted | declined | timeout | cancelled
  final String result;
  final DateTime? offeredAt;

  const OfferLog({
    required this.shipperId,
    required this.shipperName,
    required this.result,
    this.offeredAt,
  });

  factory OfferLog.fromMap(Map<String, dynamic> m) {
    final shipper = m['shipper'] is Map ? m['shipper'] as Map : const {};
    final at = m['offered_at'];
    return OfferLog(
      shipperId: shipper['id']?.toString() ?? '',
      shipperName: shipper['name']?.toString() ?? '',
      result: m['result']?.toString() ?? '',
      offeredAt: at is Timestamp ? at.toDate() : null,
    );
  }
}

/// Hiệu suất một shipper trong khoảng thời gian (O36).
class ShipperPerformance {
  final String shipperId;
  final String name;
  final int offered;
  final int accepted;
  final int declined;
  final int timeout;
  final int delivered;
  final int failed;

  const ShipperPerformance({
    required this.shipperId,
    required this.name,
    this.offered = 0,
    this.accepted = 0,
    this.declined = 0,
    this.timeout = 0,
    this.delivered = 0,
    this.failed = 0,
  });

  /// Từ chối + hết giờ trên số lời mời (không tính lời mời quán thu hồi).
  double? get declineRate => offered == 0 ? null : (declined + timeout) / offered;
}

/// Màn Hiệu suất shipper của admin: đọc 1 lần (không nghe realtime) để đỡ tốn
/// lượt đọc trên gói Spark; kéo xuống để tải lại.
class ShipperPerformanceService {
  ShipperPerformanceService._();

  static FirebaseFirestore get _db => FirebaseFirestore.instance;

  /// Lấy đơn tạo sớm hơn khoảng lọc chừng này để tính cả đơn giao/giao thất bại
  /// trong khoảng nhưng đặt từ hôm trước (đơn giao trong ngày nên 1 ngày là đủ).
  static const orderLookBack = Duration(days: 1);

  static Future<List<ShipperPerformance>> load(DateTime from, DateTime to) async {
    final results = await Future.wait([
      _db
          .collection(FsCollections.dispatchOffers)
          .where('offered_at', isGreaterThanOrEqualTo: Timestamp.fromDate(from))
          .where('offered_at', isLessThan: Timestamp.fromDate(to))
          .get(),
      _db
          .collection(FsCollections.orders)
          .where('created_at',
              isGreaterThanOrEqualTo: Timestamp.fromDate(from.subtract(orderLookBack)))
          .where('created_at', isLessThan: Timestamp.fromDate(to))
          .get(),
    ]);
    return compute(
      offers: results[0].docs.map((d) => OfferLog.fromMap(d.data())),
      orders: results[1].docs.map(Order.fromDoc),
      from: from,
      to: to,
    );
  }

  /// Gom theo shipper. Giao xong: theo giờ giao; giao thất bại: theo từng lần
  /// thất bại (một đơn có thể thất bại rồi giao lại).
  static List<ShipperPerformance> compute({
    required Iterable<OfferLog> offers,
    required Iterable<Order> orders,
    required DateTime from,
    required DateTime to,
  }) {
    bool inRange(DateTime? t) => t != null && !t.isBefore(from) && t.isBefore(to);
    final rows = <String, _Acc>{};
    _Acc acc(String id, String name) {
      final a = rows.putIfAbsent(id, () => _Acc());
      if (a.name.isEmpty) a.name = name;
      return a;
    }

    for (final o in offers) {
      if (o.shipperId.isEmpty || o.result == 'cancelled') continue;
      final a = acc(o.shipperId, o.shipperName);
      a.offered++;
      switch (o.result) {
        case 'accepted':
          a.accepted++;
        case 'declined':
          a.declined++;
        case 'timeout':
          a.timeout++;
      }
    }
    for (final o in orders) {
      if (!o.isOnline) continue;
      final shipper = o.delivery?.shipper;
      if (shipper != null &&
          shipper.id.isNotEmpty &&
          o.status == OrderStatus.completed &&
          inRange(o.delivery?.deliveredAt)) {
        acc(shipper.id, shipper.name).delivered++;
      }
      for (final f in o.failedAttempts) {
        if (f.by.id.isNotEmpty && inRange(f.at)) acc(f.by.id, f.by.name).failed++;
      }
    }
    final list = [
      for (final e in rows.entries)
        ShipperPerformance(
          shipperId: e.key,
          name: e.value.name,
          offered: e.value.offered,
          accepted: e.value.accepted,
          declined: e.value.declined,
          timeout: e.value.timeout,
          delivered: e.value.delivered,
          failed: e.value.failed,
        ),
    ]..sort((a, b) {
        final c = b.delivered.compareTo(a.delivered);
        return c != 0 ? c : a.name.compareTo(b.name);
      });
    return list;
  }
}

class _Acc {
  String name = '';
  int offered = 0, accepted = 0, declined = 0, timeout = 0, delivered = 0, failed = 0;
}
