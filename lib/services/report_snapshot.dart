import '../models/order.dart';

class ReportSnapshot {
  final List<Order> orders;
  final DateTime loadedAt;
  ReportSnapshot(Iterable<Order> orders, {DateTime? loadedAt})
    : orders = List.unmodifiable(orders),
      loadedAt = loadedAt ?? DateTime.now();
}

/// A new range/session invalidates successes AND failures from older requests.
class ReportRequest {
  int _generation = 0;
  int begin() => ++_generation;
  void invalidate() {
    _generation++;
  }

  bool accepts(int generation) => generation == _generation;
}
