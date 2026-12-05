import 'package:cloud_firestore/cloud_firestore.dart' hide Order;
import 'package:flutter/foundation.dart';

import '../core/firestore_paths.dart';
import '../models/order.dart';

/// Tên hiện tại của tài khoản. Đơn chỉ chụp tên người bán lúc bán, nên người
/// đã đổi tên sẽ có đơn cũ mang tên cũ; ô lọc "Nhân viên" dùng tên hiện tại
/// để một người chỉ có một tên. Chỉ admin đọc được hồ sơ người khác.
class UserNames {
  UserNames._();

  static Future<Map<String, String>> fetch(Iterable<String> uids) async {
    final col = FirebaseFirestore.instance.collection(FsCollections.users);
    final out = <String, String>{};
    await Future.wait(
      uids.map((id) async {
        try {
          final name =
              (await col.doc(id).get()).data()?['name']?.toString() ?? '';
          if (name.isNotEmpty) out[id] = name;
        } catch (e) {
          debugPrint('UserNames.fetch($id): $e');
        }
      }),
    );
    return out;
  }
}

/// Người bán có trong [newestFirst] (đơn xếp mới nhất trước) → tên hiển thị:
/// tên hiện tại của tài khoản nếu đã biết, không thì tên trong đơn mới nhất.
Map<String, String> sellerChoices(
  List<Order> newestFirst,
  Map<String, String> currentNames,
) {
  final out = <String, String>{};
  for (final o in newestFirst) {
    final s = o.responsiblePerson;
    if (s != null && s.id.isNotEmpty) out.putIfAbsent(s.id, () => s.name);
  }
  for (final id in out.keys.toList()) {
    final name = currentNames[id];
    if (name != null && name.isNotEmpty) out[id] = name;
  }
  return out;
}
