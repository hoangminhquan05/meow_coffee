import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:meow_coffee/models/product.dart';
import 'package:meow_coffee/widgets/product_attributes_inputs.dart';

void main() {
  group('Product ingredients/temperature', () {
    test('món cũ thiếu trường → rỗng và chưa đặt', () {
      final p = Product.fromMap({
        'name': 'Cà phê sữa',
        'price': {'M': 29000},
      }, id: 'p1');
      expect(p.ingredients, isEmpty);
      expect(p.temperature, isNull);
    });

    test('đọc từ Firestore: làm sạch, bỏ trùng, bỏ giá trị lạ', () {
      final p = Product.fromMap({
        'ingredients': [' trà  đen ', 'Đào', 'đào', '', 42, null, 'sả'],
        'temperature': 'cold',
      }, id: 'p1');
      expect(p.ingredients, ['trà đen', 'Đào', 'sả']);
      expect(p.temperature, ProductTemperature.cold);
    });

    test('temperature không hợp lệ → null', () {
      final p = Product.fromMap({'temperature': 'warm'}, id: 'p1');
      expect(p.temperature, isNull);
    });

    test('toMap ghi đủ 2 trường, temperature null khi chưa đặt', () {
      const p = Product(name: 'Bánh flan', ingredients: ['trứng', 'sữa']);
      final m = p.toMap();
      expect(m['ingredients'], ['trứng', 'sữa']);
      expect(m.containsKey('temperature'), isTrue);
      expect(m['temperature'], isNull);

      final back = Product.fromMap(
        p.copyWith(temperature: ProductTemperature.both).toMap(),
        id: 'x',
      );
      expect(back.ingredients, ['trứng', 'sữa']);
      expect(back.temperature, ProductTemperature.both);
    });

    test('copyWith giữ hoặc xóa temperature', () {
      const p = Product(temperature: ProductTemperature.hot);
      expect(p.copyWith(name: 'x').temperature, ProductTemperature.hot);
      expect(p.copyWith(clearTemperature: true).temperature, isNull);
    });
  });

  group('ProductAttributesController', () {
    test('thêm nhiều mục cách nhau dấu phẩy, bỏ trùng', () {
      final c = ProductAttributesController();
      c.input.text = 'trà đen, đào,  sả ,';
      expect(c.addFromInput(), isNull);
      c.input.text = 'Đào, cam';
      expect(c.addFromInput(), isNull);
      expect(c.ingredients, ['trà đen', 'đào', 'sả', 'cam']);
      expect(c.input.text, isEmpty);
      c.dispose();
    });

    test('từ chối mục quá dài và vượt số lượng', () {
      final c = ProductAttributesController();
      c.input.text = 'a' * (Product.maxIngredientLength + 1);
      expect(c.addFromInput(), isNotNull);
      expect(c.ingredients, isEmpty);
      expect(c.input.text, isNotEmpty, reason: 'giữ lại để admin sửa');

      c.input.text = List.generate(Product.maxIngredients + 1, (i) => 'm$i')
          .join(',');
      expect(c.addFromInput(), isNotNull);
      expect(c.ingredients, isEmpty);
      c.dispose();
    });

    testWidgets('UI: Enter thêm chip, x xóa chip, chọn nóng/lạnh',
        (tester) async {
      final c = ProductAttributesController();
      await tester.pumpWidget(MaterialApp(
        home: Scaffold(
          body: SingleChildScrollView(
            child: ProductAttributesInputs(controller: c),
          ),
        ),
      ));

      await tester.enterText(find.byType(TextField), 'trà đen, đào');
      await tester.testTextInput.receiveAction(TextInputAction.done);
      await tester.pump();
      expect(find.widgetWithText(InputChip, 'trà đen'), findsOneWidget);
      expect(find.widgetWithText(InputChip, 'đào'), findsOneWidget);

      await tester.tap(find.descendant(
        of: find.widgetWithText(InputChip, 'đào'),
        matching: find.byIcon(Icons.close),
      ));
      await tester.pump();
      expect(c.ingredients, ['trà đen']);

      await tester.tap(find.widgetWithText(ChoiceChip, 'Lạnh'));
      await tester.pump();
      expect(c.temperature, ProductTemperature.cold);

      await tester.tap(find.widgetWithText(ChoiceChip, 'Chưa đặt'));
      await tester.pump();
      expect(c.temperature, isNull);
      c.dispose();
    });
  });
}
