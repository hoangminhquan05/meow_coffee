import 'package:flutter_test/flutter_test.dart';
import 'package:meow_coffee/core/enums.dart';
import 'package:meow_coffee/services/order_service.dart';

void main() {
  group('OrderService.claimTable', () {
    test('bàn trống → đánh Bận', () {
      expect(
        OrderService.claimTable(
          TableStatus.available,
          tableNumber: 1,
          addToBusyTable: false,
        ),
        isTrue,
      );
    });

    test('bàn trống mà đánh dấu gọi thêm → vẫn đánh Bận', () {
      expect(
        OrderService.claimTable(
          TableStatus.available,
          tableNumber: 1,
          addToBusyTable: true,
        ),
        isTrue,
      );
    });

    test('bàn bận + đã xác nhận gọi thêm → tạo đơn, giữ Bận', () {
      expect(
        OrderService.claimTable(
          TableStatus.occupied,
          tableNumber: 2,
          addToBusyTable: true,
        ),
        isFalse,
      );
    });

    test('bàn bận, chưa xác nhận gọi thêm → không tạo đơn', () {
      expect(
        () => OrderService.claimTable(
          TableStatus.occupied,
          tableNumber: 3,
          addToBusyTable: false,
        ),
        throwsA(
          isA<TableBusyException>()
              .having((e) => e.tableNumber, 'tableNumber', 3)
              .having((e) => '$e', 'message', contains('Bàn 3 vừa có khách')),
        ),
      );
    });
  });
}
