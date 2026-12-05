import 'package:cloud_firestore/cloud_firestore.dart';

import '../core/firestore_paths.dart';
import '../models/shipper_failure.dart';

/// Sổ giao thất bại của shipper (tab Lịch sử).
/// Worker ghi bản ghi vào `shipper_status/{uid}/failed_deliveries` đồng bộ
/// trong cùng transaction khi shipper báo thất bại. Việc chép bù dữ liệu cũ
/// (trước khi có ghi sổ đồng bộ) chạy qua script migration riêng có phân trang
/// và checkpoint (`worker/scripts/migrate-failed-deliveries.mjs`), không quét
/// lặp lại từ app.
class ShipperFailureService {
  ShipperFailureService._();

  static FirebaseFirestore get _db => FirebaseFirestore.instance;

  static CollectionReference<Map<String, dynamic>> _log(String uid) => _db
      .collection(FsCollections.shipperStatus)
      .doc(uid)
      .collection(FsCollections.failedDeliveries);

  /// Các lần thất bại trong khoảng [from, to), mới nhất trước.
  static Stream<List<ShipperFailure>> watch(String uid, DateTime from, DateTime to) => _log(uid)
      .where('at', isGreaterThanOrEqualTo: Timestamp.fromDate(from))
      .where('at', isLessThan: Timestamp.fromDate(to))
      .orderBy('at', descending: true)
      .snapshots()
      .map((s) => s.docs.map(ShipperFailure.fromDoc).toList());
}
