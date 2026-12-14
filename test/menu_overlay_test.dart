import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:meow_coffee/models/product.dart';
import 'package:meow_coffee/widgets/menu_overlay.dart';

Product _p(String id, String category, {bool available = true}) => Product(
      id: id,
      name: 'Món $id',
      category: category,
      prices: const {'S': 20000, 'M': 25000},
      isAvailable: available,
    );

void main() {
  late StreamController<List<Product>> products;
  final opened = <Object?>[];

  Future<void> open(WidgetTester t) async {
    products = StreamController<List<Product>>();
    addTearDown(products.close);
    opened.clear();
    await t.pumpWidget(MaterialApp(
      onGenerateRoute: (s) {
        if (s.name == '/product_detail') opened.add(s.arguments);
        return MaterialPageRoute<void>(
          settings: s,
          builder: (context) => Scaffold(
            body: TextButton(
              onPressed: () => showMenuOverlay(context, products: products.stream),
              child: Text(s.name == '/product_detail' ? 'chi tiết' : 'mở'),
            ),
          ),
        );
      },
    ));
    await t.tap(find.text('mở'));
    await t.pump();
    await t.pump(const Duration(milliseconds: 400));
  }

  testWidgets('xem mọi món theo nhóm, lọc nhóm, bấm món mở chi tiết rồi quay lại menu', (t) async {
    await open(t);
    expect(find.byType(CircularProgressIndicator), findsOneWidget);
    products.add([_p('a', 'Cà phê'), _p('b', 'Trà', available: false), _p('c', '')]);
    await t.pumpAndSettle();
    expect(find.text('Menu · 3 món'), findsOneWidget);
    for (final name in ['Món a', 'Món b', 'Món c']) {
      expect(find.text(name), findsOneWidget);
    }
    expect(find.text('Hết hàng'), findsOneWidget);
    expect(find.text('20.000đ – 25.000đ'), findsNWidgets(3));

    await t.tap(find.byKey(const Key('menu-category-Trà')));
    await t.pumpAndSettle();
    expect(find.text('Món a'), findsNothing);
    await t.tap(find.text('Món b'));
    await t.pumpAndSettle();
    expect(opened, ['b']);
    t.state<NavigatorState>(find.byType(Navigator)).pop();
    await t.pumpAndSettle();
    expect(find.text('Món b'), findsOneWidget); // vẫn ở nhóm Trà

    await t.tap(find.byKey(const Key('menu-close')));
    await t.pumpAndSettle();
    expect(find.textContaining('Menu ·'), findsNothing);
  });

  testWidgets('lỗi tải / chưa có món → câu báo, không trắng màn', (t) async {
    await open(t);
    products.add(const []);
    await t.pumpAndSettle();
    expect(find.text('Hiện chưa có món nào.'), findsOneWidget);
    products.addError('mất mạng');
    await t.pumpAndSettle();
    expect(find.textContaining('Chưa tải được menu'), findsOneWidget);
  });
}
