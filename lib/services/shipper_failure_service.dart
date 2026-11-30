import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:flutter/foundation.dart';

import '../core/enums.dart';
import '../core/firestore_paths.dart';
import '../models/shipper_failure.dart';

/// Sổ giao thất bại của shipper (giai đoạn 2 Lịch sử). App shipper tự chép
/// từ đơn sau khi báo thất bại; Rules chỉ cho chép đúng như trên đơn.
class ShipperFailureService {
  ShipperFailureService._();

  static FirebaseFirestore get _db => FirebaseFirestore.instance;

  static CollectionReference<Map<String, dynamic>> _log(String uid) => _db
      .collection(FsCollections.shipperStatus)
      .doc(uid)
      .collection(FsCollections.failedDeliveries);

  /// Các lần thất bại trong [from, to), mới nhất trước.
  static Stream<List<ShipperFailure>> watch(String uid, DateTime from, DateTime to) => _log(uid)
      .where('at', isGreaterThanOrEqualTo: Timestamp.fromDate(from))
      .where('at', isLessThan: Timestamp.fromDate(to))
      .orderBy('at', descending: true)
      .snapshots()
      .map((s) => s.docs.map(ShipperFailure.fromDoc).toList());

  /// Gọi ngay sau khi Worker nhận "Giao không thành công": đơn vẫn đang gắn
  /// với shipper này nên còn đọc được.
  static Future<void> record(String uid, String orderId) async {
    try {
      final order = await _db
          .collection(FsCollections.orders)
          .doc(orderId)
          .get(const GetOptions(source: Source.server));
      await _logMissing(uid, order);
    } catch (e) {
      // Không chặn shipper: lần mở tab Lịch sử sau sẽ chép bù (syncPending).
      debugPrint('ShipperFailureService.record($orderId): $e');
    }
  }

  /// Chép bù các đơn đang "Giao thất bại" mà sổ còn thiếu (app tắt / mất mạng
  /// đúng lúc ghi). Đơn đã chuyển cho shipper khác thì không đọc được nữa.
  static Future<void> syncPending(String uid) async {
    try {
      final snap = await _db
          .collection(FsCollections.orders)
          .where('delivery.shipper.id', isEqualTo: uid)
          .where('status', isEqualTo: OrderStatus.deliveryFailed.value)
          .get();
      for (final order in snap.docs) {
        await _logMissing(uid, order);
      }
    } catch (e) {
      debugPrint('ShipperFailureService.syncPending: $e');
    }
  }

  static Future<void> _logMissing(String uid, DocumentSnapshot<Map<String, dynamic>> order) async {
    final data = order.data();
    if (data == null) return;
    for (final i in ShipperFailure.attemptsBy(data, uid)) {
      final ref = _log(uid).doc(ShipperFailure.docId(order.id, i));
      try {
        // Sổ không cho sửa: chỉ tạo khi chưa có.
        if ((await ref.get(const GetOptions(source: Source.server))).exists) continue;
        await ref.set(ShipperFailure.entryFrom(order.id, data, i));
      } catch (e) {
        debugPrint('ShipperFailureService: ${ref.id}: $e');
      }
    }
  }
}
