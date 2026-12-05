import 'package:cloud_firestore/cloud_firestore.dart' hide Order;
import 'package:meow_coffee/models/order.dart';

Map<String, dynamic> fixture(
  String id, {
  String status = 'completed',
  String method = 'cash',
  bool online = true,
  String? handler = 'NV1',
  int total = 85000,
  int extra = 0,
  bool failed = false,
  String? beforeCancel,
  String? cancelledRole,
  bool settled = false,
  Map<String, dynamic>? refund,
}) {
  final cod = online && status == 'completed'
      ? (method == 'cash' ? total : extra)
      : 0;
  return {
    'order_code': id,
    'channel': online ? 'online' : 'in_store',
    'fulfillment': online
        ? 'delivery'
        : id == 'B'
        ? 'takeaway'
        : 'dine_in',
    'status': status,
    'payment_method': method,
    'payment_status': method == 'vietqr' || status == 'completed'
        ? 'paid'
        : 'unpaid',
    'total': total,
    'subtotal': total - extra - (online ? 15000 : 0),
    'discount': 0,
    'created_at': Timestamp.fromDate(
      DateTime(2026, 12, 3, id.codeUnitAt(0) % 23),
    ),
    'items': [
      {
        'product_id': id,
        'name': id,
        'unit_price': total - extra - (online ? 15000 : 0),
        'quantity': 1,
      },
    ],
    if (!online) 'seller': {'id': handler, 'name': handler},
    if (online) 'delivery': {'fee': 15000},
    'extra_fees': [
      if (extra > 0) {'amount': extra, 'reason': 'redelivery'},
    ],
    'failed_attempts': [
      if (failed)
        {
          'reason': 'Không gặp khách',
          'by': {'id': 'shipper'},
        },
    ],
    'status_history': [
      if (online && handler != null)
        {
          'status': 'confirmed',
          'by': {'id': handler, 'name': handler, 'role': 'staff'},
        },
      if (beforeCancel != null) {'status': beforeCancel},
      if (status == 'cancelled') {'status': 'cancelled'},
    ],
    if (cancelledRole != null)
      'cancelled_by': {'id': 'actor', 'role': cancelledRole},
    if (cod > 0) 'cod': {'amount': cod, 'collected': true, 'settled': settled},
    'refund': ?refund,
    'payment': {'amount_due': 85000, 'paid_amount': 85000},
  };
}

Order order(Map<String, dynamic> data, [String? id]) =>
    Order.fromMap(data, id: id ?? data['order_code'] as String);

List<Order> basic() => [
  order(fixture('A', online: false, total: 60000)),
  order(
    fixture('B', online: false, handler: 'NV2', method: 'vietqr', total: 45000),
  ),
  order(fixture('C', online: false, status: 'cancelled', total: 30000)),
  order(fixture('D')),
  order(fixture('E', method: 'vietqr', handler: 'NV2')),
  order(
    fixture('F', method: 'vietqr', failed: true, extra: 15000, total: 100000),
  ),
  order(
    fixture(
      'G',
      method: 'vietqr',
      status: 'cancelled',
      failed: true,
      beforeCancel: 'delivery_failed',
      cancelledRole: 'staff',
    ),
  ),
  order(
    fixture(
      'H',
      handler: 'NV2',
      status: 'cancelled',
      failed: true,
      beforeCancel: 'delivery_failed',
      cancelledRole: 'admin',
    ),
  ),
  order(
    fixture(
      'I',
      handler: null,
      method: 'vietqr',
      status: 'cancelled',
      beforeCancel: 'pending',
      cancelledRole: 'customer',
      refund: {'required': true, 'done': false, 'amount': 85000},
    ),
  ),
  order(fixture('J', status: 'delivering')),
  order(fixture('K', handler: 'NV2', status: 'delivery_failed', failed: true)),
];
