import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:meow_coffee/widgets/count_badge.dart';

void main() {
  testWidgets('LiveCountBadge: ẩn khi 0 / chưa tải / lỗi, đổi số theo stream', (t) async {
    final counts = StreamController<int>();
    await t.pumpWidget(MaterialApp(
      home: Scaffold(
        body: Center(child: LiveCountBadge(watch: () => counts.stream, child: const Text('thẻ'))),
      ),
    ));
    Future<void> push(void Function() f) async {
      f();
      await t.pump();
      await t.pump();
    }

    bool shown() => t.widget<Badge>(find.byType(Badge)).isLabelVisible;
    expect(shown(), isFalse);
    await push(() => counts.add(3));
    expect(find.text('3'), findsOneWidget);
    await push(() => counts.add(100));
    expect(find.text('99+'), findsOneWidget);
    await push(() => counts.add(0));
    expect(shown(), isFalse);
    await push(() => counts.add(2));
    await push(() => counts.addError('mất quyền'));
    expect(shown(), isFalse);
    expect(find.text('thẻ'), findsOneWidget);

    await t.pumpWidget(const SizedBox()); // rời màn → ngừng nghe
    expect(counts.hasListener, isFalse);
  });
}
