import 'package:flutter_test/flutter_test.dart';
import 'package:meow_coffee/models/order.dart';
import 'package:meow_coffee/services/user_names.dart';

Order _sold(String id, String sellerId, String sellerName) => Order.fromMap({
      'channel': 'in_store',
      'status': 'completed',
      'total': 30000,
      'seller': {'id': sellerId, 'name': sellerName},
    }, id: id);

void main() {
  // Mới nhất trước: u1 đổi tên "Thaor em" → "Thao em".
  final orders = [
    _sold('3', 'u1', 'Thao em'),
    _sold('2', 'u2', 'Admin1'),
    _sold('1', 'u1', 'Thaor em'),
  ];

  test('one entry per seller, newest order name when account name unknown', () {
    expect(sellerChoices(orders, const {}), {'u1': 'Thao em', 'u2': 'Admin1'});
  });

  test('current account name wins over names stored on orders', () {
    expect(
      sellerChoices([orders.last], const {'u1': 'Thao em'}),
      {'u1': 'Thao em'},
    );
  });

  test('online orders without seller are ignored', () {
    final online = Order.fromMap({'channel': 'online', 'status': 'completed'}, id: 'o');
    expect(sellerChoices([online], const {}), isEmpty);
  });
}
