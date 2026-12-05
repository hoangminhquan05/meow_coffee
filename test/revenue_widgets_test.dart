import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:meow_coffee/widgets/date_range_bar.dart';
import 'package:meow_coffee/screens/staff/online_order_actions.dart';

import 'helpers/revenue_fixtures.dart';

void main() {
  testWidgets(
    'cancellation dialog includes pending removed-item refund and excludes redelivery fee',
    (tester) async {
      final sample = order(
        fixture(
          'refund-dialog',
          status: 'ready',
          method: 'vietqr',
          total: 80000,
          extra: 15000,
          refund: {'required': true, 'done': false, 'amount': 20000},
        ),
      );
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: Builder(
              builder: (context) => TextButton(
                onPressed: () => OnlineOrderActions.cancel(context, sample),
                child: const Text('Hủy thử'),
              ),
            ),
          ),
        ),
      );
      await tester.tap(find.text('Hủy thử'));
      await tester.pumpAndSettle();
      expect(find.textContaining('85.000đ'), findsOneWidget);
      expect(find.textContaining('dự kiến theo giá trị đơn'), findsOneWidget);
      expect(find.textContaining('Khách đã chuyển khoản'), findsNothing);
      expect(tester.takeException(), isNull);
    },
  );
  testWidgets(
    'month preset can open date picker even before the last day of month',
    (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: DateRangeBar(
              value: DayRange.thisMonth(),
              maxDays: 92,
              onChanged: (_) {},
            ),
          ),
        ),
      );
      await tester.tap(find.text('Chọn ngày'));
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
      expect(find.byType(DateRangePickerDialog), findsOneWidget);
    },
  );

  testWidgets(
    'maxDays is optional and enforced for selection without changing current range',
    (tester) async {
      DayRange? selected;
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: DateRangeBar(
              value: DayRange.today(),
              maxDays: 3,
              onChanged: (r) => selected = r,
            ),
          ),
        ),
      );
      await tester.tap(find.text('7 ngày'));
      await tester.pump();
      expect(selected, isNull);
      expect(find.text('Chọn tối đa 3 ngày'), findsOneWidget);
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: DateRangeBar(
              value: DayRange.today(),
              onChanged: (r) => selected = r,
            ),
          ),
        ),
      );
      await tester.tap(find.text('7 ngày'));
      await tester.pump();
      expect(selected, DayRange.lastDays(7));
    },
  );
}
