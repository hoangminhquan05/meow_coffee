import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:latlong2/latlong.dart';

import '../core/firestore_paths.dart';

/// Vị trí shipper của một đơn đang giao: `order_tracking/{orderId}` (O26).
class ShipperLocation {
  final String shipperId;
  final LatLng location;
  final DateTime? at;

  const ShipperLocation({required this.shipperId, required this.location, this.at});

  /// Cũ hơn chừng này coi như mất tín hiệu (giống ShipperStatus.staleAfter).
  static const staleAfter = Duration(minutes: 10);

  bool isStale(DateTime now) => at == null || now.difference(at!) > staleAfter;

  static ShipperLocation? fromDoc(DocumentSnapshot<Map<String, dynamic>> doc) {
    final m = doc.data();
    final loc = m?['location'];
    if (m == null || loc is! Map || loc['lat'] is! num || loc['lng'] is! num) return null;
    final at = m['at'];
    return ShipperLocation(
      shipperId: m['shipper_id']?.toString() ?? '',
      location: LatLng((loc['lat'] as num).toDouble(), (loc['lng'] as num).toDouble()),
      at: at is Timestamp ? at.toDate() : null,
    );
  }
}

/// Collection riêng thay vì ghi vào đơn: GPS 30 giây/lần không làm mọi màn
/// đang nghe đơn (NV, shipper) tải lại, và không đụng phiên bản đơn mà Worker
/// dùng để chống ghi đè. Rules: chỉ shipper đang giao đơn đó ghi, khách của
/// đơn + NV/admin đọc.
class TrackingService {
  TrackingService._();

  static CollectionReference<Map<String, dynamic>> get _col =>
      FirebaseFirestore.instance.collection(FsCollections.orderTracking);

  static Stream<ShipperLocation?> watch(String orderId) =>
      _col.doc(orderId).snapshots().map(ShipperLocation.fromDoc);

  /// Shipper gửi vị trí cho mọi đơn đang giao (một batch).
  static Future<void> publish(String shipperId, Iterable<String> orderIds, LatLng location) {
    final ids = orderIds.toSet();
    if (ids.isEmpty) return Future.value();
    final batch = FirebaseFirestore.instance.batch();
    for (final id in ids) {
      batch.set(_col.doc(id), {
        'shipper_id': shipperId,
        'location': {'lat': location.latitude, 'lng': location.longitude},
        'at': FieldValue.serverTimestamp(),
      });
    }
    return batch.commit();
  }
}
