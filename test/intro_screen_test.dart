import 'package:flutter/material.dart';
import 'package:flutter_dotenv/flutter_dotenv.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:meow_coffee/screens/auth/intro_screen.dart';

void main() {
  Widget app() => MaterialApp(
        home: const IntroScreen(),
        routes: {'/login': (_) => const Text('login')},
      );

  for (final size in const [Size(320, 568), Size(390, 844), Size(844, 390), Size(1440, 900)]) {
    testWidgets('intro pages fit $size and lead to login', (tester) async {
      dotenv.testLoad(fileInput: 'ASSISTANT_API=http://localhost:8000');
      tester.view.physicalSize = size;
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.reset);
      await tester.pumpWidget(app());
      expect(find.text('Đặt món nhanh chóng'), findsOneWidget);

      // Tự sang từng trang, dừng ở trang cuối.
      for (final title in [
        'Thanh toán dễ dàng',
        'Theo dõi đơn tận nơi',
        'Trợ lý AI gợi ý món',
        'Trợ lý AI gợi ý món',
      ]) {
        await tester.pump(const Duration(seconds: 4));
        await tester.pumpAndSettle();
        expect(find.text(title), findsOneWidget);
        expect(tester.takeException(), isNull);
      }

      await tester.tap(find.text('Bỏ qua'));
      await tester.pumpAndSettle();
      expect(find.text('login'), findsOneWidget);
    });
  }

  testWidgets('login button works while the pages are sliding', (tester) async {
    await tester.pumpWidget(app());
    await tester.pump(const Duration(seconds: 4)); // bắt đầu tự sang trang
    await tester.pump(const Duration(milliseconds: 120));
    await tester.tap(find.text('Đăng nhập'));
    await tester.pumpAndSettle();
    expect(find.text('login'), findsOneWidget);
  });
}
