import 'dart:async';

import 'package:cloud_firestore/cloud_firestore.dart' hide Order;
import 'package:flutter_test/flutter_test.dart';
import 'package:meow_coffee/core/enums.dart';
import 'package:meow_coffee/services/report_snapshot.dart';
import 'package:meow_coffee/services/revenue_stats.dart';
import 'package:meow_coffee/services/user_names.dart';

import 'helpers/revenue_fixtures.dart';

void main() {
  test('W1 app estimate preserves owed refunds and follows order value even for attached payment mismatches', () {
    for (final done in [false, true]) {
      final m = fixture(
        'refund',
        status: 'ready',
        method: 'vietqr',
        total: 80000,
        extra: 15000,
        refund: {'required': true, 'done': done, 'amount': 20000},
      );
      for (final paid in [80000, 90000]) {
        m['payment'] = {'paid_amount': paid, 'amount_due': 85000};
        expect(order(m).refundAfterCancel, done ? 65000 : 85000);
      }
    }
  });
  test('A–K reconcile revenue, components, payments, incidents and staff', () {
    final stats = RevenueStats.from(basic());
    expect(stats.checkOrders, isEmpty);
    expect(stats.revenue, 375000);
    expect(stats.completedCount, 5);
    expect(stats.cancelledCount, 4);
    expect(stats.averageOrder, 75000);
    expect([stats.food, stats.shipping, stats.extra], [315000, 45000, 15000]);
    expect(stats.byMethod, {
      PaymentMethod.cash: 160000,
      PaymentMethod.vietqr: 215000,
    });
    expect(stats.codUnsettled, 100000);
    expect(stats.incidentCount, 4);
    expect(stats.retained, 85000);
    expect(stats.lostCod, 85000);
    expect([stats.progressCount, stats.progressTotal], [2, 170000]);
    expect(stats.staff.map((s) => s.revenue), [245000, 130000]);
    expect(stats.byFulfillment[Fulfillment.delivery], 270000);
  });

  test('shared filters reproduce NV1 and online NV2 drilldowns', () {
    final all = basic();
    const nv1 = OrderFilter(handlerId: 'NV1');
    final scoped = all.where((o) => nv1.matches(o, defaultList: false));
    expect(scoped.map((o) => o.id), ['A', 'C', 'D', 'F', 'G', 'J']);
    final stats = RevenueStats.from(scoped);
    expect(
      [stats.revenue, stats.cancelledCount, stats.progressCount],
      [245000, 2, 1],
    );
    const nv2 = OrderFilter(handlerId: 'NV2', channel: OrderChannel.online);
    final online = all.where((o) => nv2.matches(o));
    expect(online.map((o) => o.id), ['E', 'H', 'K']);
    expect(RevenueStats.from(online).revenue, 85000);
    for (final g in CancelGroup.values) {
      final count = all
          .where((o) => OrderFilter(cancellation: g).matches(o))
          .length;
      expect(count, RevenueStats.from(all).cancellations[g] ?? 0);
    }
    for (final g in IncidentGroup.values) {
      expect(
        all.where((o) => OrderFilter(incident: g).matches(o)).length,
        RevenueStats.from(all).incidents[g] ?? 0,
      );
    }
  });

  test('abandoned transfers hidden by default but explicitly inspectable; revival is active', () {
    for (final role in ['system', 'customer']) {
      final m = fixture(
        'N',
        method: 'vietqr',
        status: 'cancelled',
        cancelledRole: role,
      );
      m['payment_status'] = 'unpaid';
      final o = order(m);
      expect(o.abandonedVietqr, isTrue);
      expect(const OrderFilter().matches(o), isFalse);
      expect(
        const OrderFilter(cancellation: CancelGroup.abandoned).matches(o),
        isTrue,
      );
      expect(RevenueStats.from([o]).cancelledCount, 0);
      m['status'] = 'pending';
      m['payment_status'] = 'paid';
      final revived = order(m);
      expect(cancelGroup(revived), isNull);
      expect(inProgress(revived), isTrue);
    }
  });

  test('redelivery cancellation groups and retained value survive refund completion', () {
    final failed = fixture(
      'L',
      status: 'cancelled',
      method: 'vietqr',
      failed: true,
      total: 100000,
      extra: 15000,
      beforeCancel: 'delivery_failed',
      cancelledRole: 'staff',
    );
    expect(RevenueStats.from([order(failed)]).retained, 85000);
    failed['status_history'] = [
      {'status': 'ready'},
      {'status': 'cancelled'},
    ];
    expect(incidentGroup(order(failed)), IncidentGroup.cancelledRetry);
    expect(RevenueStats.from([order(failed)]).retained, 0);
    for (final done in [false, true]) {
      final s = fixture(
        'S',
        status: 'cancelled',
        method: 'vietqr',
        total: 65000,
        failed: true,
        beforeCancel: 'delivery_failed',
        cancelledRole: 'staff',
        refund: {'required': true, 'done': done, 'amount': 20000},
      );
      expect(RevenueStats.from([order(s)]).retained, 65000);
      expect(order(s).refund!.isPending, !done);
    }
  });

  test(
    'invalid raw core is never counted as completed despite legacy fallbacks',
    () {
      for (final field in ['status', 'channel']) {
        for (final raw in [null, 'wrong', 42]) {
          final m = fixture('U')..[field] = raw;
          final o = order(m);
          expect(o.hasValidCore, isFalse);
          final stats = RevenueStats.from([o]);
          expect([stats.revenue, stats.completedCount], [0, 0]);
          expect(stats.checkOrders.single.id, 'U');
        }
      }
    },
  );

  test('COD over total is preserved as bad data, excluded from H4 and H6, not clamped', () {
    final m = fixture('AA', method: 'vietqr', total: 100000, extra: 15000);
    m['cod'] = {'amount': 150000, 'collected': true, 'settled': false};
    final o = order(m);
    expect(o.codAmount, 150000);
    expect(o.cashPart, isNull);
    final stats = RevenueStats.from([o]);
    expect(
      [stats.revenue, stats.codUnsettled, stats.unallocated],
      [100000, 0, 100000],
    );
    expect(stats.byMethod, isEmpty);
    expect(stats.checkOrders.length, 1);
  });

  test('malformed nested numeric/list fields do not crash parsing; invalid totals do not affect averages', () {
    final m = fixture('bad');
    m['total'] = double.nan;
    m['items'] = 'wrong';
    m['delivery'] = {'fee': 'wrong', 'call_attempts': 'wrong'};
    m['extra_fees'] = [
      {'amount': 'wrong'},
    ];
    m['refund'] = {'required': true, 'done': false, 'amount': 'wrong'};
    m['cod'] = {'amount': double.infinity};
    final o = order(m);
    expect(o.hasValidTotal, isFalse);
    expect(o.hasValidRefund, isFalse);
    final stats = RevenueStats.from([o, basic().first]);
    expect(stats.completedCount, 2);
    expect(stats.averageOrder, 60000);
    expect(stats.revenueOrderCount, 1);
    expect(stats.checkOrders.length, 1);
  });

  test('missing payment method cannot silently allocate cash; invalid components are reported', () {
    final m = fixture('missing')..remove('payment_method');
    m['subtotal'] = -1;
    final stats = RevenueStats.from([order(m)]);
    expect(stats.revenue, 85000);
    expect(stats.food, 0);
    expect(stats.unallocated, 85000);
    expect(
      stats.checkOrders.single.dataIssues,
      containsAll(['payment_method', 'components']),
    );
  });

  test('missing cancellation history stays unknown instead of being treated as ready', () {
    final m = fixture(
      'V',
      status: 'cancelled',
      failed: true,
      cancelledRole: 'staff',
    );
    m['status_history'] = [
      {'status': 45},
      {'status': 'cancelled'},
    ];
    final o = order(m);
    expect(o.statusBeforeCancel, isNull);
    expect(cancelGroup(o), CancelGroup.unknown);
    expect(incidentGroup(o), IncidentGroup.unknown);
  });

  test('handler identity uses IDs, names may change; conflicting IDs stay unassigned', () {
    final m = fixture('W', method: 'vietqr');
    m['handler'] = {'id': 'NV1', 'name': 'Old name', 'role': 'staff'};
    final o = order(m);
    expect(o.hasHandlerConflict, isFalse);
    expect(sellerChoices([o], {'NV1': 'New name'}), {'NV1': 'New name'});
    m['handler'] = {'id': 'NV2', 'name': 'NV1', 'role': 'staff'};
    final conflict = order(m);
    expect(conflict.hasHandlerConflict, isTrue);
    expect(conflict.handlerOnline, isNull);
    expect(RevenueStats.from([conflict]).staff.single.id, '');
  });

  test(
    'newest product name wins and duplicate order IDs are not counted twice',
    () {
      final old = fixture('old', online: false, total: 10000);
      old['items'] = [
        {'product_id': 'p', 'name': 'Old', 'unit_price': 10000, 'quantity': 1},
      ];
      old['created_at'] = Timestamp.fromDate(DateTime(2026, 12, 1));
      final recent = fixture('new', online: false, total: 20000);
      recent['items'] = [
        {'product_id': 'p', 'name': 'New', 'unit_price': 20000, 'quantity': 1},
      ];
      final stats = RevenueStats.from([
        order(old),
        order(recent),
        order(recent),
      ]);
      expect(stats.completedCount, 2);
      expect(stats.topProducts.single.key, 'New');
      expect(stats.topProducts.single.value, 2);
    },
  );

  test('snapshot list is immutable; old success and error cannot win a newer request/session', () async {
    final snapshot = ReportSnapshot(basic());
    expect(() => snapshot.orders.clear(), throwsUnsupportedError);
    final guard = ReportRequest();
    final first = Completer<String>(), second = Completer<String>();
    String? displayed;
    Future<void> load(Future<String> result) async {
      final token = guard.begin();
      try {
        final value = await result;
        if (guard.accepts(token)) displayed = value;
      } catch (_) {
        if (guard.accepts(token)) displayed = 'error';
      }
    }

    final a = load(first.future), b = load(second.future);
    second.complete('new');
    await b;
    first.completeError(StateError('old'));
    await a;
    expect(displayed, 'new');
    final oldSession = Completer<String>();
    final c = load(oldSession.future);
    guard.invalidate();
    displayed = null;
    oldSession.complete('previous account');
    await c;
    expect(displayed, isNull);
  });

  test('invalid payment_status blocks H6 split and adds to unallocated while keeping revenue/count', () {
    final m = fixture('bad-pay-status', method: 'vietqr', total: 85000);
    m['payment_status'] = 'unknown_state';
    final o = order(m);
    expect(o.hasValidCore, isTrue);
    expect(o.hasValidSplit, isFalse);
    expect(o.cashPart, isNull);
    expect(o.vietqrPart, isNull);
    final stats = RevenueStats.from([o]);
    expect(stats.completedCount, 1);
    expect(stats.revenue, 85000);
    expect(stats.byMethod, isEmpty);
    expect(stats.unallocated, 85000);
    expect(stats.checkOrders.single.id, 'bad-pay-status');
    expect(affectedMetrics(stats.checkOrders), contains('Phân bổ phương thức'));
  });

  test('non-map status_history breaks adjacency, timeOf ignores invalid entries, missing history allowed', () {
    final m = fixture(
      'gap-history',
      status: 'cancelled',
      method: 'vietqr',
      failed: true,
      cancelledRole: 'staff',
    );
    m['status_history'] = [
      {'status': 'delivery_failed'},
      'corrupt-entry',
      {'status': 'cancelled'},
    ];
    final o = order(m);
    expect(o.dataIssues, contains('status_history'));
    expect(o.statusBeforeCancel, isNull);
    expect(cancelGroup(o), CancelGroup.unknown);
    expect(incidentGroup(o), IncidentGroup.unknown);
    expect(RevenueStats.from([o]).retained, 0);

    final repeated = fixture(
      'repeat-cancel',
      status: 'cancelled',
      method: 'vietqr',
      failed: true,
      cancelledRole: 'staff',
    );
    final completedAt = DateTime(2026, 12, 3, 10, 0);
    repeated['status_history'] = [
      {'status': 'pending'},
      {'status': 'cancelled'},
      {'status': 'invalid_status', 'at': Timestamp.fromDate(completedAt)},
      {'status': 'delivery_failed'},
      {'status': 'cancelled'},
    ];
    final rep = order(repeated);
    expect(rep.statusBeforeCancel, OrderStatus.deliveryFailed);
    expect(rep.timeOf(OrderStatus.completed), isNull);

    final legacyInStore = fixture('legacy', online: false, total: 50000)
      ..remove('status_history');
    expect(order(legacyInStore).dataIssues, isEmpty);
  });

  test('mixed valid/invalid items keep valid rows in topProducts and flag items issue', () {
    final m = fixture('mixed-items', online: false, total: 90000);
    m['items'] = [
      {
        'product_id': 'p1',
        'name': 'Cà phê sữa',
        'unit_price': 30000,
        'quantity': 2,
      },
      {
        'product_id': '   ',
        'name': 'Thiếu mã',
        'unit_price': 10000,
        'quantity': 1,
      },
      {
        'product_id': 123,
        'name': 'Sai kiểu mã',
        'unit_price': 10000,
        'quantity': 1,
      },
      {'product_id': 'p2', 'name': '', 'unit_price': 10000, 'quantity': 1},
      {'product_id': 'p3', 'name': 'Âm', 'unit_price': -5000, 'quantity': 1},
      {'product_id': 'p4', 'name': 'SL 0', 'unit_price': 10000, 'quantity': 0},
      'not-a-map',
    ];
    final o = order(m);
    expect(o.dataIssues, contains('items'));
    final stats = RevenueStats.from([o]);
    expect(stats.topProducts.length, 1);
    expect(stats.topProducts.single.key, 'Cà phê sữa');
    expect(stats.topProducts.single.value, 2);
    expect(affectedMetrics(stats.checkOrders), contains('Món bán chạy'));
  });

  test('checkReasons reports missing responsible person without duplicating conflict', () {
    final missingPerson = fixture('no-person', handler: null);
    final oMissing = order(missingPerson);
    expect(needsCheck(oMissing), isTrue);
    expect(checkReasons(oMissing), contains('Thiếu người phụ trách'));
    expect(affectedMetrics([oMissing]), contains('Theo nhân viên'));

    final conflict = fixture('conflict-person');
    conflict['handler'] = {'id': 'NV2', 'name': 'NV2', 'role': 'staff'};
    final oConflict = order(conflict);
    expect(
      checkReasons(oConflict).where((r) => r.contains('Mâu thuẫn')).length,
      1,
    );
    expect(checkReasons(oConflict), isNot(contains('Thiếu người phụ trách')));
  });
}
