import 'dart:io';

import 'package:cloud_firestore/cloud_firestore.dart' show Timestamp;
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:meow_coffee/models/order.dart';
import 'package:meow_coffee/models/shipper_failure.dart';
import 'package:meow_coffee/screens/shipper/shipper_history_screen.dart';
import 'package:meow_coffee/theme/app_theme.dart';

Order _deliveredOrder(
  String id,
  DateTime at, {
  String? code,
  int cod = 0,
  bool settled = false,
  String address = '12 Lê Lợi',
}) =>
    Order.fromMap({
      'order_code': code ?? 'ON-$id',
      'channel': 'online',
      'status': 'completed',
      'payment_method': cod > 0 ? 'cash' : 'vietqr',
      'payment_status': 'paid',
      'total': cod > 0 ? cod : 55000,
      'delivery': {
        'address_text': address,
        'delivered_at': Timestamp.fromDate(at),
      },
      if (cod > 0) 'cod': {'amount': cod, 'collected': true, 'settled': settled},
    }, id: id);

ShipperFailure _failure(
  String orderId,
  int attempt,
  DateTime at, {
  String? code,
  String reason = 'Khách không có nhà',
  int calls = 2,
  int total = 25000,
  String address = '12 Lê Lợi',
  String? docId,
}) =>
    ShipperFailure.fromMap({
      'order_id': orderId,
      'attempt': attempt,
      'order_code': code ?? 'ON-$orderId',
      'address': address,
      'reason': reason,
      'call_attempts': calls,
      'total': total,
      'payment_method': 'cash',
      'at': Timestamp.fromDate(at),
    }, id: docId ?? '${orderId}_$attempt');

Widget _wrapGroups({
  required List<HistoryItem> items,
  HistoryFilter filter = HistoryFilter.all,
  void Function(Order)? onOpenOrder,
}) =>
    MaterialApp(
      theme: AppTheme.lightTheme,
      home: Scaffold(
        body: SingleChildScrollView(
          padding: const EdgeInsets.all(16),
          child: ShipperHistoryGroups(
            items: items,
            filter: filter,
            onOpenOrder: onOpenOrder,
          ),
        ),
      ),
    );

void main() {
  group('groupHistoryByOrder', () {
    test('groups 2 failures of same order into one group sorted newest first', () {
      final f1 = _failure('o1', 0, DateTime(2026, 12, 5, 22, 18), reason: 'Không nghe máy');
      final f2 = _failure('o1', 1, DateTime(2026, 12, 5, 22, 43), reason: 'Khách từ chối nhận hàng');

      final groups = groupHistoryByOrder(mergeHistory(const [], [f1, f2]));
      expect(groups, hasLength(1));
      expect(groups.single.orderKey, 'o1');
      expect(groups.single.failedCount, 2);
      expect(groups.single.failures.map((f) => f.attempt), [1, 0]);
    });

    test('keeps different orderIds distinct even when display orderCode matches', () {
      final f1 = _failure('o1', 0, DateTime(2026, 12, 5, 10, 0), code: 'ON-SAME');
      final f2 = _failure('o2', 0, DateTime(2026, 12, 5, 11, 0), code: 'ON-SAME');

      final groups = groupHistoryByOrder(mergeHistory(const [], [f1, f2]));
      expect(groups, hasLength(2));
      expect(groups.map((g) => g.orderKey), ['o2', 'o1']);
    });

    test('deduplicates identical (orderId, attempt) but preserves distinct attempts with same timestamp/reason', () {
      final at = DateTime(2026, 12, 5, 14, 0);
      final f0a = _failure('o1', 0, at, reason: 'Khách không có nhà');
      final f0dup = _failure('o1', 0, at, reason: 'Khách không có nhà');
      final f1 = _failure('o1', 1, at, reason: 'Khách không có nhà');

      final groups = groupHistoryByOrder(mergeHistory(const [], [f0a, f0dup, f1]));
      expect(groups, hasLength(1));
      expect(groups.single.failedCount, 2);
      expect(groups.single.failures.map((f) => f.attempt), [1, 0]);
    });

    test('combines delivered and prior failures while HistorySummary counts raw events and COD once', () {
      final f1 = _failure('o1', 0, DateTime(2026, 12, 5, 10, 0), reason: 'Không nghe máy');
      final f2 = _failure('o1', 1, DateTime(2026, 12, 5, 11, 0), reason: 'Khách bận');
      final done = _deliveredOrder('o1', DateTime(2026, 12, 5, 12, 0), cod: 85000);

      final merged = mergeHistory([done], [f1, f2]);
      final summary = HistorySummary.of(merged);
      expect((summary.delivered, summary.failed, summary.codTotal), (1, 2, 85000));

      final groups = groupHistoryByOrder(merged);
      expect(groups, hasLength(1));
      expect(groups.single.hasDelivered, isTrue);
      expect(groups.single.failedCount, 2);
    });

    test('does not merge malformed entries with empty orderId', () {
      final f1 = _failure('', 0, DateTime(2026, 12, 5, 10, 0), docId: 'bad_1');
      final f2 = _failure('', 0, DateTime(2026, 12, 5, 11, 0), docId: 'bad_2');

      final groups = groupHistoryByOrder(mergeHistory(const [], [f1, f2]));
      expect(groups, hasLength(2));
    });
  });

  group('ShipperHistoryGroups widget', () {
    testWidgets('shows 1 grouped row for 2 failures and opens detail sheet with both attempts',
        (tester) async {
      final f1 = _failure(
        'o1',
        0,
        DateTime(2026, 12, 5, 22, 18),
        code: 'ON-051226-001',
        reason: 'Không liên lạc được khách',
      );
      final f2 = _failure(
        'o1',
        1,
        DateTime(2026, 12, 5, 22, 43),
        code: 'ON-051226-001',
        reason: 'Khách từ chối nhận hàng',
      );

      await tester.pumpWidget(_wrapGroups(items: mergeHistory(const [], [f1, f2])));
      await tester.pumpAndSettle();

      expect(find.text('ON-051226-001'), findsOneWidget);
      expect(find.text('Thất bại 2 lần'), findsOneWidget);
      expect(find.textContaining('1 đơn · 2 lần giao thất bại'), findsOneWidget);

      await tester.tap(find.text('ON-051226-001'));
      await tester.pumpAndSettle();

      expect(find.text('2 lần giao thất bại'), findsOneWidget);
      expect(find.text('Lần 2'), findsOneWidget);
      expect(find.text('Lần 1'), findsOneWidget);
      expect(find.text('Khách từ chối nhận hàng'), findsWidgets);
      expect(find.text('Không liên lạc được khách'), findsOneWidget);
      expect(find.textContaining('22:43'), findsWidgets);
      expect(find.textContaining('22:18'), findsOneWidget);
      expect(find.text('Xem đơn hàng'), findsNothing);
    });

    testWidgets('mixed delivered + failures keeps COD once, shows failures, and allows opening order',
        (tester) async {
      final f1 = _failure('o1', 0, DateTime(2026, 12, 5, 10, 15), code: 'ON-MIX-1', reason: 'Khách bận');
      final f2 = _failure('o1', 2, DateTime(2026, 12, 5, 11, 30), code: 'ON-MIX-1', reason: 'Sai cổng');
      final done = _deliveredOrder('o1', DateTime(2026, 12, 5, 13, 0), code: 'ON-MIX-1', cod: 85000);
      Order? opened;

      await tester.pumpWidget(
        _wrapGroups(
          items: mergeHistory([done], [f1, f2]),
          filter: HistoryFilter.all,
          onOpenOrder: (o) => opened = o,
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('ON-MIX-1'), findsOneWidget);
      expect(find.text('Thất bại 2 lần'), findsOneWidget);
      expect(find.textContaining('Thu 85.000đ'), findsOneWidget);
      expect(find.textContaining('1 đã giao · 1 đơn · 2 lần giao thất bại'), findsOneWidget);

      await tester.tap(find.text('ON-MIX-1'));
      await tester.pumpAndSettle();

      expect(find.textContaining('Đã giao thành công lúc'), findsOneWidget);
      expect(find.text('Lần 2'), findsOneWidget);
      expect(find.text('Lần 1'), findsOneWidget);
      expect(find.text('Sai cổng'), findsOneWidget);
      expect(find.text('Khách bận'), findsOneWidget);

      await tester.tap(find.text('Xem đơn hàng'));
      await tester.pumpAndSettle();
      expect(opened?.id, 'o1');
    });

    testWidgets('failed filter still shows an order that failed earlier and was later delivered',
        (tester) async {
      final f1 = _failure('o1', 0, DateTime(2026, 12, 5, 10, 0), code: 'ON-MIX-2', reason: 'Không nghe máy');
      final done = _deliveredOrder('o1', DateTime(2026, 12, 5, 11, 0), code: 'ON-MIX-2');

      await tester.pumpWidget(
        _wrapGroups(
          items: mergeHistory([done], [f1]),
          filter: HistoryFilter.failed,
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('ON-MIX-2'), findsOneWidget);
      expect(find.text('Thất bại 1 lần'), findsOneWidget);
    });

    testWidgets('detail sheet scrolls cleanly with many attempts and long reasons on narrow 360px screen',
        (tester) async {
      tester.view.physicalSize = const Size(360, 640);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.reset);

      final failures = [
        for (var i = 0; i < 8; i++)
          _failure(
            'o-long',
            i,
            DateTime(2026, 12, 5, 10 + i, 5),
            code: 'ON-LONG-001',
            reason:
                'Lý do giao thất bại rất dài lần ${i + 1}: khách hẹn lại nhiều lần ở cổng sau tòa nhà nhưng không liên lạc được khi shipper đến nơi.',
            address: 'Số 123 đường Nguyễn Văn Linh, quận Hải Châu, thành phố Đà Nẵng',
          ),
      ];

      await tester.pumpWidget(_wrapGroups(items: mergeHistory(const [], failures)));
      await tester.pumpAndSettle();

      await tester.tap(find.text('ON-LONG-001'));
      await tester.pumpAndSettle();

      expect(find.text('8 lần giao thất bại'), findsOneWidget);
      expect(find.text('Lần 8'), findsOneWidget);
      await tester.drag(find.byType(ListView), const Offset(0, -600));
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
    });
  });

  group('No startup client backfill regression', () {
    test('ShipperFailureService only watches date-scoped ledger and has no full-history scan/writes', () {
      final src = File('lib/services/shipper_failure_service.dart').readAsStringSync();
      expect(src, contains('watch('));
      expect(src, isNot(contains('syncPending')));
      expect(src, isNot(contains('record(')));
      expect(src, isNot(contains('delivery.shipper.id')));
      expect(src, isNot(contains('.set(')));
    });

    test('shipper history and order screens do not trigger client-side backfill', () {
      final historySrc = File('lib/screens/shipper/shipper_history_screen.dart').readAsStringSync();
      final orderSrc = File('lib/screens/shipper/shipper_order_screen.dart').readAsStringSync();
      expect(historySrc, isNot(contains('syncPending')));
      expect(historySrc, isNot(contains('initState')));
      expect(orderSrc, isNot(contains('ShipperFailureService.record')));
    });
  });
}
