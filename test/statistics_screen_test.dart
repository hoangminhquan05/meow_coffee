import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';
import 'package:meow_coffee/core/enums.dart';
import 'package:meow_coffee/models/user_model.dart';
import 'package:meow_coffee/providers/session_provider.dart';
import 'package:meow_coffee/screens/admin/statistics_screen.dart';
import 'package:meow_coffee/screens/orders/order_history_screen.dart';
import 'package:meow_coffee/services/report_snapshot.dart';
import 'package:meow_coffee/services/revenue_repository.dart';
import 'package:meow_coffee/services/revenue_stats.dart';
import 'package:meow_coffee/theme/app_theme.dart';

import 'helpers/revenue_fixtures.dart';

class TestSession extends ChangeNotifier implements SessionProvider {
  UserModel profile = const UserModel(uid: 'admin', role: UserRole.admin);
  @override
  UserModel? get user => profile;
  @override
  String get uid => profile.uid;
  @override
  bool get isAdmin => profile.role == UserRole.admin;
  @override
  bool get isSeller => isAdmin || profile.role == UserRole.staff;
  void change(String uid, UserRole role) {
    profile = UserModel(uid: uid, role: role);
    notifyListeners();
  }

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class TestRepository extends RevenueRepository {
  int orderCalls = 0, refundCalls = 0;
  final List<DateTime> ranges = [];
  final List<String?> sellers = [];
  Future<ReportSnapshot> Function(int call)? onOrders;
  Future<ReportSnapshot> Function()? onRefunds;
  @override
  Future<ReportSnapshot> orders(DateTime from, DateTime to, String? sellerId) {
    orderCalls++;
    ranges.add(from);
    sellers.add(sellerId);
    return onOrders?.call(orderCalls) ?? Future.value(ReportSnapshot(basic()));
  }

  @override
  Future<ReportSnapshot> refunds() {
    refundCalls++;
    return onRefunds?.call() ??
        Future.value(ReportSnapshot([basic().firstWhere((o) => o.id == 'I')]));
  }

  @override
  Future<Map<String, String>> names(Iterable<String> ids) async => {
    for (final id in ids) id: id,
  };
}

Widget app(
  TestSession session,
  TestRepository repository, {
  RouteFactory? onGenerateRoute,
}) => ChangeNotifierProvider<SessionProvider>.value(
  value: session,
  child: MaterialApp(
    theme: AppTheme.lightTheme,
    onGenerateRoute: onGenerateRoute,
    home: StatisticsScreen(repository: repository),
  ),
);

void main() {
  testWidgets(
    'cancellation sheet opens the exact cancellation group and report snapshot',
    (tester) async {
      final session = TestSession(), repo = TestRepository();
      OrderHistoryArgs? args;
      await tester.pumpWidget(
        app(
          session,
          repo,
          onGenerateRoute: (settings) {
            args = settings.arguments as OrderHistoryArgs;
            return MaterialPageRoute<void>(
              builder: (_) => const Scaffold(body: Text('Cancelled group')),
            );
          },
        ),
      );
      await tester.pumpAndSettle();
      await tester.scrollUntilVisible(find.text('Đơn đã hủy'), 180);
      await tester.ensureVisible(find.text('Đơn đã hủy'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Đơn đã hủy'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Sau giao thất bại: 2'));
      await tester.pumpAndSettle();
      expect(args?.filter.cancellation, CancelGroup.failed);
      expect(
        args!.snapshot!.orders
            .where((o) => args!.filter.matches(o))
            .map((o) => o.id)
            .toSet(),
        {'G', 'H'},
      );
      expect(tester.takeException(), isNull);
    },
  );
  testWidgets(
    'report remains readable on narrow mobile width through all cards and order rows',
    (tester) async {
      tester.view.devicePixelRatio = 1;
      tester.view.physicalSize = const Size(390, 844);
      addTearDown(tester.view.resetDevicePixelRatio);
      addTearDown(tester.view.resetPhysicalSize);
      final session = TestSession(), repo = TestRepository();
      repo.onOrders = (_) async => ReportSnapshot([
        for (final o in basic())
          order(
            fixture(
              'ON-031226-${o.id}',
              method: 'vietqr',
              status: 'delivering',
            ),
          ),
        ...basic(),
      ]);
      await tester.pumpWidget(app(session, repo));
      await tester.pumpAndSettle();
      for (var i = 0; i < 20; i++) {
        await tester.drag(find.byType(ListView).first, const Offset(0, -420));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
      }
    },
  );
  testWidgets(
    'admin renders report; channel/name filters do not refetch report or global refunds',
    (tester) async {
      final session = TestSession(), repo = TestRepository();
      await tester.pumpWidget(app(session, repo));
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
      expect(find.text('Doanh thu'), findsOneWidget);
      expect(find.textContaining('1 đơn chờ hoàn'), findsOneWidget);
      expect(repo.orderCalls, 1);
      expect(repo.refundCalls, 1);
      await tester.tap(find.text('Online').first);
      await tester.pumpAndSettle();
      expect(repo.orderCalls, 1);
      expect(repo.refundCalls, 1);
      expect(find.textContaining('1 đơn chờ hoàn'), findsOneWidget);
    },
  );

  testWidgets(
    'range changes ignore old successes and refund source is not reloaded by range',
    (tester) async {
      final session = TestSession(), repo = TestRepository();
      final old = Completer<ReportSnapshot>();
      repo.onOrders = (call) => call == 1
          ? old.future
          : Future.value(ReportSnapshot([basic().first]));
      await tester.pumpWidget(app(session, repo));
      await tester.pump();
      await tester.tap(find.text('7 ngày'));
      await tester.pumpAndSettle();
      expect(repo.orderCalls, 2);
      expect(repo.refundCalls, 1);
      expect(find.text('60.000đ'), findsWidgets);
      old.complete(ReportSnapshot(basic()));
      await tester.pumpAndSettle();
      expect(find.text('375.000đ'), findsNothing);
      expect(find.text('60.000đ'), findsWidgets);
    },
  );

  testWidgets(
    'session change clears pending admin report/refunds and queries only the staff identity',
    (tester) async {
      final session = TestSession(), repo = TestRepository();
      final oldOrders = Completer<ReportSnapshot>(),
          oldRefunds = Completer<ReportSnapshot>();
      repo.onOrders = (call) => call == 1
          ? oldOrders.future
          : Future.value(ReportSnapshot([basic().first]));
      repo.onRefunds = () => oldRefunds.future;
      await tester.pumpWidget(app(session, repo));
      await tester.pump();
      session.change('NV1', UserRole.staff);
      await tester.pumpAndSettle();
      expect(repo.sellers, [null, 'NV1']);
      oldOrders.complete(ReportSnapshot(basic()));
      oldRefunds.complete(ReportSnapshot([basic().last]));
      await tester.pumpAndSettle();
      expect(find.text('Doanh thu của tôi'), findsOneWidget);
      expect(find.text('375.000đ'), findsNothing);
      expect(find.textContaining('toàn quán'), findsNothing);
    },
  );

  testWidgets(
    'global refund failure is explicit and does not block successfully loaded report',
    (tester) async {
      final session = TestSession(), repo = TestRepository();
      repo.onRefunds = () =>
          Future.error(StateError('refund source unavailable'));
      await tester.pumpWidget(app(session, repo));
      await tester.pumpAndSettle();
      expect(
        find.textContaining('Không tải được khoản chờ hoàn'),
        findsOneWidget,
      );
      expect(find.text('Doanh thu'), findsOneWidget);
      expect(find.text('375.000đ'), findsOneWidget);
      expect(tester.takeException(), isNull);
    },
  );

  testWidgets(
    'card passes immutable snapshot, owner and complete filter into history route',
    (tester) async {
      final session = TestSession(), repo = TestRepository();
      OrderHistoryArgs? args;
      await tester.pumpWidget(
        app(
          session,
          repo,
          onGenerateRoute: (settings) {
            if (settings.name == '/order_history') {
              args = settings.arguments as OrderHistoryArgs;
              return MaterialPageRoute<void>(
                builder: (_) =>
                    const Scaffold(body: Text('History destination')),
              );
            }
            return null;
          },
        ),
      );
      await tester.pumpAndSettle();
      await tester.scrollUntilVisible(
        find.textContaining('Đang xử lý: 2 đơn'),
        180,
      );
      await tester.pumpAndSettle();
      await tester.tap(find.textContaining('Đang xử lý: 2 đơn'));
      await tester.pumpAndSettle();
      expect(args?.ownerId, 'admin');
      expect(args?.ownerRole, UserRole.admin);
      expect(args?.filter.onlyInProgress, isTrue);
      expect(args?.snapshot?.orders.length, 11);
      expect(() => args!.snapshot!.orders.clear(), throwsUnsupportedError);
      expect(repo.orderCalls, 1);
      Navigator.of(tester.element(find.text('History destination'))).pop();
      await tester.pumpAndSettle();
      expect(repo.orderCalls, 2);
      expect(repo.refundCalls, 2);
    },
  );

  testWidgets(
    'diagnostic banner sits before revenue, deduplicates overlapping IDs, preserves full report snapshot with filters, and separates global refund link',
    (tester) async {
      tester.view.devicePixelRatio = 1;
      tester.view.physicalSize = const Size(800, 1600);
      addTearDown(tester.view.resetDevicePixelRatio);
      addTearDown(tester.view.resetPhysicalSize);
      final session = TestSession(), repo = TestRepository();
      final badInPeriod = fixture('SHARED-1', method: 'vietqr', total: 85000)
        ..['payment_status'] = 'corrupt';
      final badInRefunds = fixture(
        'SHARED-1',
        status: 'cancelled',
        method: 'vietqr',
        total: 85000,
        refund: {'required': true, 'done': false, 'amount': -10},
      );
      repo.onOrders = (_) async => ReportSnapshot([
        ...basic(),
        order(badInPeriod),
      ], loadedAt: DateTime(2026, 12, 4, 22, 0));
      repo.onRefunds = () async => ReportSnapshot([
        order(badInRefunds),
      ], loadedAt: DateTime(2026, 12, 4, 22, 5));
      OrderHistoryArgs? historyArgs;
      String? lastRoute;
      await tester.pumpWidget(
        app(
          session,
          repo,
          onGenerateRoute: (settings) {
            lastRoute = settings.name;
            if (settings.name == '/order_history') {
              historyArgs = settings.arguments as OrderHistoryArgs;
            }
            return MaterialPageRoute<void>(
              builder: (_) => Scaffold(body: Text('Dest ${settings.name}')),
            );
          },
        ),
      );
      await tester.pumpAndSettle();

      // Switch to Online channel to verify filter is preserved on drilldown without refetching
      await tester.tap(find.text('Online').first);
      await tester.pumpAndSettle();
      expect(repo.orderCalls, 1);
      expect(repo.refundCalls, 1);

      expect(find.text('Dữ liệu cần kiểm tra · 1 đơn'), findsOneWidget);
      expect(find.textContaining('Theo kỳ/bộ lọc (1 đơn'), findsOneWidget);
      expect(
        find.textContaining('Chờ hoàn toàn quán — không theo bộ lọc (1 đơn'),
        findsOneWidget,
      );
      expect(
        find.textContaining('• SHARED-1: Khoản hoàn tiền'),
        findsOneWidget,
      );

      // Banner sits before Doanh thu
      final bannerY = tester
          .getTopLeft(find.text('Dữ liệu cần kiểm tra · 1 đơn'))
          .dy;
      final revenueY = tester.getTopLeft(find.text('Doanh thu')).dy;
      expect(bannerY, lessThan(revenueY));

      await tester.ensureVisible(find.text('Xem đơn cần kiểm tra trong kỳ'));
      await tester.tap(find.text('Xem đơn cần kiểm tra trong kỳ'));
      await tester.pumpAndSettle();
      expect(lastRoute, '/order_history');
      expect(historyArgs?.filter.onlyNeedsCheck, isTrue);
      expect(historyArgs?.filter.channel, OrderChannel.online);
      // Full report snapshot preserved (11 basic + 1 badInPeriod = 12), not trimmed to 1
      expect(historyArgs?.snapshot?.orders.length, 12);
      // Clearing onlyNeedsCheck on the same snapshot restores default-visible online orders
      final cleared = OrderFilter(channel: historyArgs!.filter.channel);
      final restored = historyArgs!.snapshot!.orders
          .where((o) => cleared.matches(o))
          .toList();
      expect(restored.length, greaterThan(1));

      Navigator.of(tester.element(find.text('Dest /order_history'))).pop();
      await tester.pumpAndSettle();

      await tester.ensureVisible(find.text('Mở danh sách hoàn tiền toàn quán'));
      await tester.tap(find.text('Mở danh sách hoàn tiền toàn quán'));
      await tester.pumpAndSettle();
      expect(lastRoute, '/refunds');
      expect(tester.takeException(), isNull);
    },
  );

  testWidgets(
    'global invalid refund warning still shows when period report fails without claiming revenue incomplete',
    (tester) async {
      final session = TestSession(), repo = TestRepository();
      final badRefund = fixture(
        'REF-BAD',
        status: 'cancelled',
        method: 'vietqr',
        refund: {'required': true, 'done': false, 'amount': 'broken'},
      );
      repo.onOrders = (_) => Future.error(StateError('network down'));
      repo.onRefunds = () async => ReportSnapshot([
        order(badRefund),
      ], loadedAt: DateTime(2026, 12, 4, 22, 10));
      await tester.pumpWidget(app(session, repo));
      await tester.pumpAndSettle();

      expect(find.text('Dữ liệu cần kiểm tra · 1 đơn'), findsOneWidget);
      expect(
        find.textContaining('Chờ hoàn toàn quán — không theo bộ lọc'),
        findsOneWidget,
      );
      expect(find.textContaining('• REF-BAD: Khoản hoàn tiền'), findsOneWidget);
      expect(find.textContaining('Theo kỳ/bộ lọc'), findsNothing);
      expect(find.textContaining('Doanh thu chưa phân bổ'), findsNothing);
      expect(tester.takeException(), isNull);
    },
  );
}
