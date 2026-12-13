import 'package:cloud_firestore/cloud_firestore.dart';

import '../core/firestore_paths.dart';
import '../models/payment_transaction.dart';

/// Giao dịch chuyển khoản không khớp đơn (O6). Rules chỉ cho admin đọc.
class PaymentReviewService {
  PaymentReviewService._();

  static Stream<List<PaymentTransaction>> watchPending() => _watch('needs_review');

  static Stream<List<PaymentTransaction>> watchResolved() => _watch('resolved');

  /// Số giao dịch còn phải xử lý (số đỏ ở thẻ và tab).
  static Stream<int> watchPendingCount() => watchPending().map((l) => l.length);

  // Mới nhất trước.
  static Stream<List<PaymentTransaction>> _watch(String status) => FirebaseFirestore.instance
      .collection(FsCollections.paymentTransactions)
      .where('status', isEqualTo: status)
      .limit(100)
      .snapshots()
      .map((s) => s.docs.map(PaymentTransaction.fromDoc).toList()
        ..sort((a, b) => (b.receivedAt ?? DateTime(0)).compareTo(a.receivedAt ?? DateTime(0))));
}
