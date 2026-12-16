import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:meow_coffee/core/tab_route.dart';

Route<dynamic>? _build(RouteSettings settings) => MaterialPageRoute(
      settings: settings,
      builder: (_) => Scaffold(body: Text('page ${settings.name}')),
    );

void main() {
  test('tab switch gives a route with no transition, other opens keep theirs', () {
    final tab = tabAwareRoute(const RouteSettings(name: '/cart', arguments: TabSwitch()), _build);
    expect(tab, isA<TabPageRoute>());
    expect((tab as TabPageRoute).transitionDuration, Duration.zero);
    expect(tab.reverseTransitionDuration, Duration.zero);

    final normal = tabAwareRoute(const RouteSettings(name: '/order_detail', arguments: 'o1'), _build);
    expect(normal, isNot(isA<TabPageRoute>()));
    expect(normal, isA<MaterialPageRoute>());
  });

  testWidgets('switching tab shows the new page on the next frame', (tester) async {
    await tester.pumpWidget(MaterialApp(
      initialRoute: '/home',
      onGenerateRoute: (s) => tabAwareRoute(s, _build),
    ));
    expect(find.text('page /home'), findsOneWidget);

    final nav = tester.state<NavigatorState>(find.byType(Navigator));
    nav.pushReplacementNamed('/cart', arguments: const TabSwitch());
    await tester.pump();
    expect(find.text('page /cart'), findsOneWidget);
    expect(find.text('page /home'), findsNothing);
    expect(tester.hasRunningAnimations, isFalse);

    // Mở trang chi tiết vẫn có hiệu ứng như cũ.
    nav.pushNamed('/order_detail');
    await tester.pump();
    expect(tester.hasRunningAnimations, isTrue);
    await tester.pumpAndSettle();
    expect(find.text('page /order_detail'), findsOneWidget);
  });
}
