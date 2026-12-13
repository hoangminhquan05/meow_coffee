import 'dart:async';

import 'package:cloud_firestore/cloud_firestore.dart' hide Order;
import 'package:flutter_test/flutter_test.dart';
import 'package:meow_coffee/models/order.dart';
import 'package:meow_coffee/models/shipper_status.dart';
import 'package:meow_coffee/services/cod_service.dart';
import 'package:meow_coffee/services/shipper_performance_service.dart';

Timestamp _ts(DateTime d) => Timestamp.fromDate(d);

final _day = DateTime(2026, 11, 28);

Order _order(
  String id, {
  String status = 'completed',
  String shipper = 's1',
  int cod = 0,
  bool settled = false,
  DateTime? collectedAt,
  DateTime? deliveredAt,
  List<Map<String, dynamic>> failed = const [],
  String channel = 'online',
}) =>
    Order.fromMap({
      'channel': channel,
      'status': status,
      'delivery': {
        'shipper': {'id': shipper, 'name': 'Shipper $shipper'},
        if (deliveredAt != null) 'delivered_at': _ts(deliveredAt),
      },
      if (cod > 0)
        'cod': {
          'amount': cod,
          'collected': true,
          'settled': settled,
          if (collectedAt != null) 'collected_at': _ts(collectedAt),
        },
      'failed_attempts': failed,
    }, id: id);

ShipperStatus _status(String uid, int holding) => ShipperStatus(
      uid: uid,
      name: 'Shipper $uid',
      phone: '',
      onShift: false,
      codHolding: holding,
    );

void main() {
  group('CodService.group', () {
    test('groups unsettled COD by shipper, largest amount first', () {
      final list = CodService.group([
        _order('a', shipper: 's1', cod: 50000, collectedAt: _day),
        _order('b', shipper: 's2', cod: 120000, collectedAt: _day),
        _order('c', shipper: 's1', cod: 30000, collectedAt: _day.add(const Duration(hours: 1))),
        _order('d', shipper: 's1'), // không thu tiền
      ], [
        _status('s1', 80000),
        _status('s2', 120000),
      ]);
      expect(list.map((b) => b.shipperId), ['s2', 's1']);
      final s1 = list[1];
      expect(s1.amount, 80000);
      expect(s1.orders.map((o) => o.id), ['c', 'a']); // mới thu nhất trước
      expect(s1.mismatch, isFalse);
    });

    test('flags holding that does not match the orders', () {
      final list = CodService.group(
        [_order('a', shipper: 's1', cod: 50000)],
        [_status('s1', 70000), _status('s3', 20000), _status('s4', 0)],
      );
      final s1 = list.firstWhere((b) => b.shipperId == 's1');
      expect(s1.mismatch, isTrue);
      // s3 còn ghi nhận giữ tiền nhưng không còn đơn → vẫn hiện để admin thấy.
      final s3 = list.firstWhere((b) => b.shipperId == 's3');
      expect(s3.orders, isEmpty);
      expect(list.any((b) => b.shipperId == 's4'), isFalse);
    });

    test('parses cod settlement fields on orders', () {
      final o = _order('x', cod: 40000, settled: true, collectedAt: _day);
      expect(o.codAmount, 40000);
      expect(o.codSettled, isTrue);
      expect(o.codCollectedAt, _day);
    });
  });

  group('CodService.holderCount (số đỏ ở thẻ Đối soát COD)', () {
    test('đếm shipper đang giữ tiền, cập nhật khi có người nộp', () async {
      final orders = StreamController<List<Order>>(), statuses = StreamController<List<ShipperStatus>>();
      final seen = <int>[];
      final sub = CodService.holderCount(orders.stream, statuses.stream).listen(seen.add);
      orders.add([
        _order('a', shipper: 's1', cod: 50000),
        _order('b', shipper: 's1', cod: 30000), // cùng shipper → tính một
        _order('c', shipper: 's2', cod: 20000),
      ]);
      await pumpEventQueue();
      expect(seen, isEmpty); // chờ đủ hai nguồn, không nháy số sai
      statuses.add([_status('s1', 80000), _status('s2', 20000), _status('s3', 0)]);
      await pumpEventQueue();
      expect(seen.last, 2);
      orders.add([_order('c', shipper: 's2', cod: 20000)]);
      statuses.add([_status('s1', 0), _status('s2', 20000)]);
      await pumpEventQueue();
      expect(seen.last, 1);
      await sub.cancel();
      expect(orders.hasListener || statuses.hasListener, isFalse);
    });

    test('lỗi đọc trạng thái shipper → vẫn đếm theo đơn; lỗi đọc đơn → báo lỗi', () async {
      expect(
        await CodService.holderCount(
          Stream.value([_order('a', shipper: 's1', cod: 50000)]),
          Stream.error('x'),
        ).first,
        1,
      );
      await expectLater(
        CodService.holderCount(Stream.error('x'), const Stream.empty()).first,
        throwsA('x'),
      );
    });
  });

  group('ShipperPerformanceService.compute', () {
    final from = _day;
    final to = _day.add(const Duration(days: 1));
    OfferLog offer(String shipper, String result) =>
        OfferLog(shipperId: shipper, shipperName: 'Shipper $shipper', result: result);

    test('counts offers, ignores offers withdrawn by the shop', () {
      final rows = ShipperPerformanceService.compute(
        offers: [
          offer('s1', 'accepted'),
          offer('s1', 'declined'),
          offer('s1', 'timeout'),
          offer('s1', 'timeout'),
          offer('s1', 'cancelled'),
        ],
        orders: const [],
        from: from,
        to: to,
      );
      final r = rows.single;
      expect(r.offered, 4);
      expect(r.accepted, 1);
      expect(r.declined, 1);
      expect(r.timeout, 2);
      expect(r.declineRate, 0.75);
    });

    test('counts deliveries and failed attempts inside the range only', () {
      final rows = ShipperPerformanceService.compute(
        offers: const [],
        orders: [
          _order('in', deliveredAt: from.add(const Duration(hours: 9))),
          _order('before', deliveredAt: from.subtract(const Duration(hours: 1))),
          _order('active', status: 'delivering'),
          _order('store', channel: 'in_store', deliveredAt: from.add(const Duration(hours: 9))),
          _order('retry', status: 'completed', shipper: 's2',
              deliveredAt: from.add(const Duration(hours: 12)),
              failed: [
                {'at': _ts(from.add(const Duration(hours: 10))), 'by': {'id': 's1', 'name': 'Shipper s1'}},
                {'at': _ts(from.subtract(const Duration(hours: 3))), 'by': {'id': 's1', 'name': 'Shipper s1'}},
              ]),
        ],
        from: from,
        to: to,
      );
      final s1 = rows.firstWhere((r) => r.shipperId == 's1');
      final s2 = rows.firstWhere((r) => r.shipperId == 's2');
      expect(s1.delivered, 1);
      expect(s1.failed, 1);
      expect(s1.declineRate, isNull);
      expect(s2.delivered, 1);
      expect(s2.failed, 0);
    });
  });
}
