import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:meow_coffee/widgets/meow_nav_bar.dart';

void main() {
  const items = [
    MeowNavItem(Icons.home_outlined, Icons.home, 'Trang chủ'),
    MeowNavItem(Icons.local_cafe_outlined, Icons.local_cafe, 'Thực đơn'),
    MeowNavItem(Icons.shopping_bag_outlined, Icons.shopping_bag, 'Giỏ', badge: 3),
    MeowNavItem(Icons.receipt_outlined, Icons.receipt, 'Đơn'),
    MeowNavItem(Icons.person_outline, Icons.person, 'Tài khoản'),
  ];

  testWidgets('raised centre circle takes taps, the area beside it does not',
      (tester) async {
    tester.view.physicalSize = const Size(340, 740);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final taps = <int>[];
    var body = 0;
    await tester.pumpWidget(MaterialApp(
      home: Scaffold(
        body: GestureDetector(
          behavior: HitTestBehavior.opaque,
          onTap: () => body++,
          child: const SizedBox.expand(),
        ),
        bottomNavigationBar: MeowNavBar(
          selectedIndex: 0,
          onSelected: taps.add,
          centerIndex: 2,
          items: items,
        ),
      ),
    ));
    expect(tester.takeException(), isNull);
    expect(find.text('3'), findsOneWidget);
    final top = 740 - tester.getSize(find.byType(MeowNavBar)).height;

    // Phần nhô lên khỏi thanh của nút tròn vẫn bấm được.
    await tester.tapAt(Offset(170, top - 15));
    expect(taps, [2]);
    expect(body, 0);
    // Ngay trên thanh nhưng ngoài nút tròn: chạm vào nội dung.
    await tester.tapAt(Offset(40, top - 15));
    expect(body, 1);
    await tester.tap(find.text('Tài khoản'));
    expect(taps, [2, 4]);
  });
}
