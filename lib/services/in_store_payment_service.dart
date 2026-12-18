import 'package:cloud_firestore/cloud_firestore.dart';

import '../core/firestore_paths.dart';
import '../models/order.dart';

/// Phiếu chờ chuyển khoản tại quầy (L5): `in_store_payments/{payment_ref}`.
/// Máy bán mở phiếu khi hiện QR; Worker đổi sang `paid` khi SePay báo tiền về
/// đúng số tiền, hộp QR thấy vậy thì tự tạo đơn.
class InStorePaymentService {
  InStorePaymentService._();

  static FirebaseFirestore get _db => FirebaseFirestore.instance;
  static DocumentReference<Map<String, dynamic>> _doc(String ref) =>
      _db.collection(FsCollections.inStorePayments).doc(ref);

  static Future<void> open(String ref, int amount, PersonRef seller) =>
      _doc(ref).set({
        'amount': amount,
        'status': 'waiting',
        'seller': seller.toMap(),
        'created_at': FieldValue.serverTimestamp(),
      });

  /// true khi SePay đã báo tiền về đúng số tiền.
  static Stream<bool> watchPaid(String ref) =>
      _doc(ref).snapshots().map((s) => s.data()?['status'] == 'paid');

  /// Hủy phiếu đang chờ. Trả true nếu tiền đã về trước khi hủy (nên tạo đơn).
  static Future<bool> cancel(String ref) => _db.runTransaction((tx) async {
    final status = (await tx.get(_doc(ref))).data()?['status'];
    if (status == 'paid') return true;
    if (status == 'waiting') {
      tx.update(_doc(ref), {
        'status': 'cancelled',
        'cancelled_at': FieldValue.serverTimestamp(),
      });
    }
    return false;
  });
}
