import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:meow_coffee/models/order.dart';
import 'package:meow_coffee/models/product.dart';
import 'package:meow_coffee/providers/cart_provider.dart';
import 'package:meow_coffee/providers/customer_cart_provider.dart';
import 'package:meow_coffee/widgets/add_to_cart_sheet.dart';

void main() {
  const hot = ProductTemperature.hot;
  const cold = ProductTemperature.cold;
  const both = Product(
    id: 'p1',
    name: 'Cà Phê Sữa',
    prices: {'M': 29000, 'L': 35000},
    temperature: ProductTemperature.both,
  );
  const coldOnly = Product(
    id: 'p2',
    name: 'Trà Đào',
    prices: {Product.defaultSize: 30000},
    temperature: cold,
  );

  test('labels put the size and the hot/cold choice in one bracket', () {
    expect(Product.itemLabel('A', 'M', hot), 'A (M, Nóng)');
    expect(Product.itemLabel('A', Product.defaultSize, cold), 'A (Lạnh)');
    expect(Product.itemLabel('A', 'M'), 'A (M)');
    expect(Product.itemLabel('A', Product.defaultSize), 'A');
  });

  test('the button says what is still missing', () {
    expect(missingChoiceLabel(both, null, null), 'Chọn size để thêm');
    expect(missingChoiceLabel(both, 'M', null), 'Chọn nóng hoặc lạnh');
    expect(missingChoiceLabel(both, 'M', hot), isNull);
    expect(missingChoiceLabel(coldOnly, Product.defaultSize, null), isNull);
  });

  test('counter cart keeps hot and cold as separate lines, editing merges', () {
    final cart = CartProvider()
      ..addItem(both, size: 'M', temperature: hot)
      ..addItem(both, size: 'M', temperature: cold)
      ..addItem(both, size: 'M', temperature: hot);
    expect(cart.items.map((i) => (i.displayName, i.quantity)), [
      ('Cà Phê Sữa (M, Nóng)', 2),
      ('Cà Phê Sữa (M, Lạnh)', 1),
    ]);
    cart.updateItem(cart.items.last.key, temperature: hot);
    expect(cart.items.single.quantity, 3);
    expect(cart.items.single.toOrderItem().toMap()['temperature'], 'hot');
  });

  test('order item round trip; old orders and other values have no choice', () {
    Map<String, dynamic> map(Object? t) => {
          'product_id': 'p1',
          'name': 'A',
          'size': 'M',
          'quantity': 1,
          'unit_price': 1000,
          'temperature': ?t,
        };
    expect(OrderItem.fromMap(map('cold')).displayName, 'A (M, Lạnh)');
    expect(OrderItem.fromMap(map('both')).temperature, isNull);
    final old = OrderItem.fromMap(map(null));
    expect(old.temperature, isNull);
    expect(old.toMap().containsKey('temperature'), isFalse);
  });

  test('online orders carry the choice in the dish note and read it back', () {
    CustomerCartLine line(ProductTemperature? t, String note) => CustomerCartLine(
          productId: 'p1',
          size: 'M',
          quantity: 2,
          note: note,
          temperature: t,
        );
    final sent = line(hot, 'ít đường').toOrderRequest();
    expect(sent['note'], '[Nóng] ít đường');
    expect(sent.containsKey('temperature'), isFalse);
    expect(line(cold, '').toOrderRequest()['note'], '[Lạnh]');
    expect(line(null, 'ít đá').toOrderRequest()['note'], 'ít đá');

    // Worker chép nguyên ghi chú vào đơn.
    OrderItem read(Map<String, dynamic> m) =>
        OrderItem.fromMap({...m, 'name': 'A', 'unit_price': 1000});
    final item = read(sent);
    expect((item.displayName, item.note), ('A (M, Nóng)', 'ít đường'));
    final plain = read(line(null, 'ít đá').toOrderRequest());
    expect((plain.displayName, plain.note), ('A (M)', 'ít đá'));
    // Nhân viên bớt món → cả đơn được ghi lại, lựa chọn vẫn còn.
    final again = OrderItem.fromMap(item.toMap());
    expect((again.temperature, again.note), (hot, 'ít đường'));
  });

  group('customer cart line', () {
    CustomerCartLine line(Product? p, [ProductTemperature? t, String size = 'M']) =>
        CustomerCartLine(
          productId: 'p',
          size: size,
          quantity: 1,
          note: '',
          temperature: t,
          product: p,
        );

    test('a dish served both ways cannot be ordered without a choice', () {
      expect(line(both).needsTemperature, isTrue);
      expect(line(both).isOrderable, isFalse);
      expect(line(both, hot).isOrderable, isTrue);
    });

    test('a choice the shop no longer serves is reported', () {
      final l = line(coldOnly, hot, Product.defaultSize);
      expect(l.needsTemperature, isFalse);
      expect(l.problem, 'Không còn phục vụ nóng');
      expect(line(coldOnly, cold, Product.defaultSize).isOrderable, isTrue);
    });

    test('the choice is saved with the cart', () {
      final back = CustomerCartLine.fromMap(line(both, cold).toMap());
      expect(back?.temperature, cold);
      expect(line(both).toMap().containsKey('temperature'), isFalse);
    });
  });

  testWidgets('the form asks hot or cold only for dishes served both ways',
      (tester) async {
    final note = TextEditingController();
    addTearDown(note.dispose);
    ProductTemperature? picked;
    Widget form(Product p) => MaterialApp(
          home: Scaffold(
            body: SizeQuantityNoteForm(
              product: p,
              size: null,
              temperature: null,
              quantity: 1,
              noteController: note,
              onSizeChanged: (_) {},
              onTemperatureChanged: (t) => picked = t,
              onQuantityChanged: (_) {},
            ),
          ),
        );
    await tester.pumpWidget(form(both));
    await tester.tap(find.text('Nóng'));
    expect(picked, hot);
    await tester.pumpWidget(form(coldOnly));
    expect(find.text('Nóng'), findsNothing);
  });
}
