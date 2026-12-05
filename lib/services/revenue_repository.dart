import 'order_service.dart';
import 'report_snapshot.dart';
import 'user_names.dart';

/// Read-only data boundary shared by reports and widget tests.
class RevenueRepository {
  const RevenueRepository();
  Future<ReportSnapshot> orders(DateTime from, DateTime to, String? sellerId) =>
      OrderService.fetchOrders(from: from, to: to, sellerId: sellerId);
  Future<ReportSnapshot> refunds() => OrderService.fetchPendingRefunds();
  Future<Map<String, String>> names(Iterable<String> ids) =>
      UserNames.fetch(ids);
}
