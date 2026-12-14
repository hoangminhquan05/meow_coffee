import 'dart:async';

import 'package:cloud_firestore/cloud_firestore.dart' hide Order;

import '../core/firestore_paths.dart';
import '../models/order.dart';
import '../models/shipper_status.dart';

/// Tiền thu hộ một shipper đang giữ, chưa nộp cho quán.
class CodBalance {
  final String shipperId;
  final String shipperName;

  /// Đơn đã thu tiền, chưa đối soát – mới thu nhất trước.
  final List<Order> orders;

  /// `shipper_status.cod_holding` (Worker cộng khi giao xong); null nếu không có.
  final int? holding;

  const CodBalance({
    required this.shipperId,
    required this.shipperName,
    required this.orders,
    this.holding,
  });

  int get amount => orders.fold(0, (s, o) => s + o.codAmount);

  /// Số đang giữ ghi nhận lệch với tổng các đơn (dữ liệu cũ / lỗi).
  bool get mismatch => holding != null && holding != amount;
}

/// Một lần chốt nộp tiền: `cod_settlements/{id}`.
class CodSettlement {
  final String id;
  final PersonRef shipper;
  final int amount;
  final int orderCount;
  final PersonRef settledBy;
  final DateTime? createdAt;

  const CodSettlement({
    required this.id,
    required this.shipper,
    required this.amount,
    required this.orderCount,
    required this.settledBy,
    this.createdAt,
  });

  factory CodSettlement.fromDoc(DocumentSnapshot<Map<String, dynamic>> doc) {
    final m = doc.data() ?? const {};
    final at = m['created_at'];
    return CodSettlement(
      id: doc.id,
      shipper: PersonRef.fromMap(m['shipper']),
      amount: (m['amount'] as num?)?.round() ?? 0,
      orderCount: (m['order_ids'] as List<dynamic>? ?? const []).length,
      settledBy: PersonRef.fromMap(m['settled_by']),
      createdAt: at is Timestamp ? at.toDate() : null,
    );
  }
}

/// Đối soát COD (O23): admin xem mỗi shipper đang giữ bao nhiêu và bấm
/// "Đã nộp" để chốt mọi đơn chưa nộp của shipper đó trong một lần.
/// Ghi thẳng Firestore (Rules chỉ cho admin, xem firestore.rules).
class CodService {
  CodService._();

  static FirebaseFirestore get _db => FirebaseFirestore.instance;

  /// Firestore giới hạn 500 thao tác mỗi transaction (1 phiếu + 1 shipper_status + các đơn).
  static const maxOrdersPerSettlement = 450;

  /// Đơn đã thu tiền nhưng chưa nộp (Worker ghi `cod.settled = false` khi giao xong).
  static Stream<List<Order>> watchUnsettled() => _db
      .collection(FsCollections.orders)
      .where('cod.settled', isEqualTo: false)
      .snapshots()
      .map((s) => s.docs.map(Order.fromDoc).toList());

  static Stream<List<ShipperStatus>> watchStatuses() => _db
      .collection(FsCollections.shipperStatus)
      .snapshots()
      .map((s) => s.docs.map(ShipperStatus.fromDoc).toList());

  static Stream<List<CodSettlement>> watchRecent({int limit = 20}) => _db
      .collection(FsCollections.codSettlements)
      .orderBy('created_at', descending: true)
      .limit(limit)
      .snapshots()
      .map((s) => s.docs.map(CodSettlement.fromDoc).toList());

  /// Số shipper đang giữ tiền COD (số đỏ ở thẻ "Đối soát COD") – đếm đúng bằng
  /// số thẻ trong màn đối soát.
  static Stream<int> watchHolderCount() => holderCount(watchUnsettled(), watchStatuses());

  static Stream<int> holderCount(
      Stream<List<Order>> orders, Stream<List<ShipperStatus>> statuses) {
    List<Order>? lastOrders;
    List<ShipperStatus>? lastStatuses;
    final subs = <StreamSubscription<Object>>[];
    late final StreamController<int> out;
    void emit() {
      final o = lastOrders, s = lastStatuses;
      if (o != null && s != null) out.add(group(o, s).length);
    }

    out = StreamController<int>(
      onListen: () {
        subs
          ..add(orders.listen((o) {
            lastOrders = o;
            emit();
          }, onError: out.addError))
          // Lỗi đọc trạng thái shipper → vẫn đếm theo đơn, như màn đối soát.
          ..add(statuses.listen((s) {
            lastStatuses = s;
            emit();
          }, onError: (Object _) {
            lastStatuses ??= const [];
            emit();
          }));
      },
      onCancel: () async {
        for (final s in subs) {
          await s.cancel();
        }
      },
    );
    return out.stream;
  }

  /// Gom đơn chưa nộp theo shipper; kèm shipper còn ghi nhận đang giữ tiền
  /// nhưng không còn đơn nào (để admin thấy chỗ lệch). Nhiều tiền nhất trước.
  static List<CodBalance> group(List<Order> orders, List<ShipperStatus> statuses) {
    final byShipper = <String, List<Order>>{};
    final names = <String, String>{};
    for (final o in orders) {
      final s = o.delivery?.shipper;
      if (s == null || s.id.isEmpty || o.codAmount <= 0) continue;
      byShipper.putIfAbsent(s.id, () => []).add(o);
      names[s.id] = s.name;
    }
    final holding = {for (final s in statuses) s.uid: s.codHolding};
    for (final s in statuses) {
      if (s.codHolding > 0 && !byShipper.containsKey(s.uid)) {
        byShipper[s.uid] = [];
        names[s.uid] = s.name;
      }
    }
    final list = [
      for (final e in byShipper.entries)
        CodBalance(
          shipperId: e.key,
          shipperName: names[e.key] ?? '',
          orders: e.value
            ..sort((a, b) => (b.codCollectedAt ?? DateTime(0))
                .compareTo(a.codCollectedAt ?? DateTime(0))),
          holding: holding[e.key],
        ),
    ]..sort((a, b) {
        final c = b.amount.compareTo(a.amount);
        return c != 0 ? c : a.shipperName.compareTo(b.shipperName);
      });
    return list;
  }

  /// Chốt: tạo phiếu nộp tiền, đánh dấu từng đơn đã nộp, trừ `cod_holding`.
  /// Đơn vừa được người khác chốt → Rules từ chối cả transaction.
  static Future<void> settle(CodBalance balance, PersonRef by) async {
    final orders = balance.orders;
    if (orders.isEmpty) throw StateError('Không có đơn nào để chốt');
    if (orders.length > maxOrdersPerSettlement) {
      throw StateError('Quá nhiều đơn cho một lần chốt ($maxOrdersPerSettlement)');
    }
    final amount = balance.amount;
    final settlement = _db.collection(FsCollections.codSettlements).doc();
    final statusRef = _db.collection(FsCollections.shipperStatus).doc(balance.shipperId);
    await _db.runTransaction((tx) async {
      final status = await tx.get(statusRef);
      tx.set(settlement, {
        'shipper': {'id': balance.shipperId, 'name': balance.shipperName},
        'amount': amount,
        'order_ids': orders.map((o) => o.id).toList(),
        'settled_by': by.toMap(),
        'created_at': FieldValue.serverTimestamp(),
      });
      for (final o in orders) {
        tx.update(_db.collection(FsCollections.orders).doc(o.id), {
          'cod.settled': true,
          'cod.settlement_id': settlement.id,
        });
      }
      if (status.exists) {
        final held = (status.data()?['cod_holding'] as num?)?.round() ?? 0;
        tx.update(statusRef, {'cod_holding': held > amount ? held - amount : 0});
      }
    });
  }
}
