import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:meow_coffee/models/product.dart';
import 'package:meow_coffee/providers/session_provider.dart';
import 'package:meow_coffee/providers/shop_settings_provider.dart';
import 'package:meow_coffee/screens/home/home_screen.dart';
import 'package:provider/provider.dart';

class _Session extends ChangeNotifier implements SessionProvider {
  @override
  bool isCustomer = true;
  @override
  bool get isShipper => false;
  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _Shop extends ChangeNotifier implements ShopSettingsProvider {
  @override
  List<String> bestSellerIds = const [];
  void sell(List<String> ids) {
    bestSellerIds = ids;
    notifyListeners();
  }

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

Product _p(String id, {bool available = true}) => Product(
      id: id,
      name: 'Món $id',
      prices: const {'S': 20000, 'M': 25000},
      isAvailable: available,
    );

void main() {
  final menu = [_p('a'), _p('b'), _p('c', available: false), _p('d')];

  test('pick keeps the sales order, skips sold-out and deleted dishes', () {
    expect(
      BestSellerSection.pick(menu, ['d', 'c', 'gone', 'a']).map((p) => p.id),
      ['d', 'a'],
    );
    final many = [for (var i = 0; i < 13; i++) _p('$i')];
    expect(
      BestSellerSection.pick(many, [for (final p in many) p.id]).map((p) => p.id),
      [for (var i = 0; i < 10; i++) '$i'], // 10 món, giữ thứ tự bán nhiều → ít
    );
  });

  testWidgets('section is hidden without data and appears when sales arrive',
      (tester) async {
    final shop = _Shop();
    await tester.pumpWidget(MultiProvider(
      providers: [
        ChangeNotifierProvider<SessionProvider>(create: (_) => _Session()),
        ChangeNotifierProvider<ShopSettingsProvider>.value(value: shop),
      ],
      child: MaterialApp(
        home: Scaffold(body: BestSellerSection(products: menu)),
      ),
    ));
    expect(find.text('Món bán chạy'), findsNothing);

    shop.sell(['d', 'a']);
    await tester.pump();
    expect(find.text('Món bán chạy'), findsOneWidget);
    expect(find.text('Xem tất cả'), findsNothing);
    final first = tester.getTopLeft(find.text('Món d')).dx;
    expect(first, lessThan(tester.getTopLeft(find.text('Món a')).dx));
    expect(find.text('Top 1'), findsOneWidget);
    expect(find.text('Top 2'), findsOneWidget);
    // Nút thêm: dấu + tròn cạnh giá "Từ …".
    expect(find.byIcon(Icons.add_rounded), findsNWidgets(2));
    expect(find.text('Từ 20.000đ'), findsNWidgets(2));
    expect(tester.takeException(), isNull);

    shop.sell(['c']);
    await tester.pump();
    expect(find.text('Món bán chạy'), findsNothing);
  });
}
