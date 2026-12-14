import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:meow_coffee/providers/chat_provider.dart';
import 'package:meow_coffee/screens/online/customer_cart_screen.dart';
import 'package:meow_coffee/widgets/chat_buttons.dart';
import 'package:provider/provider.dart';

void main() {
  testWidgets('the chat bubble stays above the checkout bar of the cart tab',
      (tester) async {
    tester.view.physicalSize = const Size(390, 760);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    const bar = CustomerCartScreen.checkoutBarHeight;
    Widget app(double inset) => ChangeNotifierProvider(
          create: (_) => ChatProvider(),
          child: MaterialApp(
            home: Scaffold(
              body: CustomerChatBubble(
                bottomInset: inset,
                child: const SizedBox.expand(),
              ),
            ),
          ),
        );
    double bottom() =>
        tester.getBottomLeft(find.byIcon(Icons.chat_rounded)).dy + 15;

    await tester.pumpWidget(app(0));
    expect(bottom(), greaterThan(760 - bar));
    await tester.pumpWidget(app(bar));
    await tester.pumpAndSettle();
    expect(bottom(), lessThanOrEqualTo(760 - bar));

    // Kéo xuống đáy cũng không che nút.
    await tester.drag(find.byIcon(Icons.chat_rounded), const Offset(0, 300));
    await tester.pumpAndSettle();
    expect(bottom(), lessThanOrEqualTo(760 - bar));
  });
}
