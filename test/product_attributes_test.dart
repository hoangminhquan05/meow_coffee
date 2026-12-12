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

  group('Product tastes', () {
    test('món cũ thiếu trường hoặc sai kiểu → rỗng', () {
      expect(Product.fromMap({}, id: 'p').tastes, isEmpty);
      expect(Product.fromMap({'tastes': 'sour'}, id: 'p').tastes, isEmpty);
    });

    test('đọc từ Firestore: bỏ giá trị lạ, bỏ trùng, đúng thứ tự', () {
      final p = Product.fromMap({
        'tastes': ['sweet', 'mặn', 'sour', 'sweet', null, 3],
      }, id: 'p');
      expect(p.tastes, [ProductTaste.sour, ProductTaste.sweet]);
    });

    test('dữ liệu có cả ngọt và ít ngọt → bỏ cả hai, giữ vị khác', () {
      final p = Product.fromMap({
        'tastes': ['sweet', 'less_sweet', 'bitter'],
      }, id: 'p');
      expect(p.tastes, [ProductTaste.bitter]);
    });

    test('toMap luôn ghi tastes và đọc lại đúng', () {
      expect(const Product().toMap()['tastes'], isEmpty);
      const p = Product(tastes: [ProductTaste.lessSweet, ProductTaste.light]);
      expect(p.toMap()['tastes'], ['less_sweet', 'light']);
      expect(Product.fromMap(p.toMap(), id: 'p').tastes, p.tastes);
      expect(p.copyWith(name: 'x').tastes, p.tastes);
      expect(p.copyWith(tastes: []).tastes, isEmpty);
    });

    test('toggle: ngọt và ít ngọt thay nhau', () {
      var t = ProductTaste.toggle([], ProductTaste.sweet);
      t = ProductTaste.toggle(t, ProductTaste.sour);
      expect(t, [ProductTaste.sour, ProductTaste.sweet]);
      t = ProductTaste.toggle(t, ProductTaste.lessSweet);
      expect(t, [ProductTaste.sour, ProductTaste.lessSweet]);
      expect(ProductTaste.toggle(t, ProductTaste.sour),
          [ProductTaste.lessSweet]);
    });
  });

  group('ProductAttributesController', () {
    test('load lấy vị của món, sửa không ảnh hưởng món gốc', () {
      const p = Product(tastes: [ProductTaste.creamy]);
      final c = ProductAttributesController()..load(p);
      c.tastes = ProductTaste.toggle(c.tastes, ProductTaste.sweet);
      expect(c.tastes, [ProductTaste.sweet, ProductTaste.creamy]);
      expect(p.tastes, [ProductTaste.creamy]);
      c.dispose();
    });

    testWidgets('UI: chọn nhiều vị, ngọt và ít ngọt loại trừ nhau',
        (tester) async {
      final c = ProductAttributesController();
      await tester.pumpWidget(MaterialApp(
        home: Scaffold(
          body: SingleChildScrollView(
            child: ProductAttributesInputs(controller: c),
          ),
        ),
      ));
      expect(find.textContaining('Chưa chọn vị'), findsOneWidget);
      for (final label in ['Chua', 'Ngọt', 'Ít ngọt']) {
        await tester.tap(find.widgetWithText(FilterChip, label));
        await tester.pump();
      }
      expect(c.tastes, [ProductTaste.sour, ProductTaste.lessSweet]);
      expect(find.textContaining('Chưa chọn vị'), findsNothing);
      c.dispose();
    });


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
