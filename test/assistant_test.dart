import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_dotenv/flutter_dotenv.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:meow_coffee/config/env_config.dart';
import 'package:meow_coffee/core/enums.dart';
import 'package:meow_coffee/core/route_guard.dart';
import 'package:meow_coffee/providers/assistant_controller.dart';
import 'package:meow_coffee/providers/session_provider.dart';
import 'package:meow_coffee/screens/assistant/assistant_screen.dart';
import 'package:meow_coffee/screens/home/home_screen.dart' show AssistantButton;
import 'package:meow_coffee/services/assistant_location_store.dart';
import 'package:meow_coffee/services/assistant_service.dart';
import 'package:meow_coffee/widgets/assistant_recommend.dart';
import 'package:meow_coffee/widgets/map_location_picker.dart' show LocationError;
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

AssistantPair _pair(int i, {AssistantStatus status = AssistantStatus.reply}) =>
    AssistantPair(id: 't$i', user: 'hỏi $i', assistant: 'đáp $i', status: status);

/// Một lần gọi send của app (để kiểm tra pending_id / vị trí gửi kèm).
typedef Sent = ({
  String message,
  String requestId,
  String? pendingId,
  AssistantLocation? location,
  bool skipped,
});

const _item = RecommendItem(productId: 'p1', name: 'Trà mãng cầu', size: 'S', price: 17000,
    reason: 'bạn hay gọi món này');
const _hot = RecommendItem(productId: 'p2', name: 'Cà phê sữa', size: 'M', price: 22000,
    reason: 'bán 120 ly trong 30 ngày qua');
const _one = RecommendItem(productId: 'p3', name: 'Bánh flan', size: 'default', price: 15000);

/// Backend giả: lịch sử mới → cũ, phân trang 2 cặp, gửi có thể chặn để giả lập chờ model.
/// Câu có chữ "gợi ý": chưa có vị trí/bỏ qua/pending → ask_location; có → recommend.
class FakeApi implements AssistantApi {
  List<AssistantPair> store; // mới → cũ
  Completer<AssistantTurn>? gate;
  Object? sendError;
  final calls = <Sent>[];
  List<(String, String)> get sent => [for (final c in calls) (c.message, c.requestId)];
  int clears = 0;
  bool weatherUsed = true; // thẻ gợi ý có dùng thời tiết không

  FakeApi([List<AssistantPair>? items]) : store = items ?? [];
  AssistantWeather? weatherNow = const AssistantWeather(tempC: 31, description: 'nắng nhẹ');
  final weatherAsked = <AssistantLocation>[];

  @override
  Future<AssistantWeather?> weather(AssistantLocation at) async {
    weatherAsked.add(at);
    return weatherNow;
  }

  @override
  Future<AssistantPage> history({String? cursor}) async {
    final start = cursor == null ? 0 : store.indexWhere((p) => p.id == cursor) + 1;
    final page = store.skip(start).take(2).toList();
    final more = start + 2 < store.length;
    return AssistantPage(page, more ? page.last.id : null);
  }

  @override
  Future<AssistantTurn> send(
    String message,
    String requestId, {
    String? pendingId,
    AssistantLocation? location,
    bool locationSkipped = false,
  }) async {
    calls.add((message: message, requestId: requestId, pendingId: pendingId,
        location: location, skipped: locationSkipped));
    if (sendError != null) throw sendError!;
    if (gate != null) return gate!.future;
    if (message.contains('gợi ý')) {
      if (location == null && !locationSkipped && pendingId == null) {
        return const AssistantTurn(
            status: AssistantStatus.askLocation, text: 'xem thời tiết?', pendingId: 'pend-1');
      }
      return AssistantTurn(
        status: AssistantStatus.recommend,
        text: 'Dạ, mình gợi ý cho bạn nhé:',
        id: 'r1',
        tabs: RecommendTabs(
          personal: location == null ? const [] : const [_item],
          popular: const [_hot],
          defaultTab: location == null ? RecommendTab.popular : RecommendTab.personal,
          usedWeather: weatherUsed,
        ),
      );
    }
    return AssistantTurn(status: AssistantStatus.reply, text: 'Dạ, $message');
  }

  @override
  Future<void> clear() async {
    clears++;
    store = [];
  }
}

class _Session extends ChangeNotifier implements SessionProvider {
  _Session([this.role = UserRole.customer]);
  final UserRole role;

  @override
  String get uid => 'A';

  @override
  bool get isCustomer => role == UserRole.customer;

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

void main() {
  // Mỗi test một nơi nhớ vị trí riêng (không dính vị trí của test trước).
  setUp(() => AssistantLocationStore.instance = MemoryLocationStore());

  group('Ngày giờ tin nhắn', () {
    final today = DateTime.now();
    DateTime at(int daysAgo, int h, int m) =>
        DateTime(today.year, today.month, today.day - daysAgo, h, m);
    AssistantPair pair(String id, DateTime? when) => AssistantPair(
        id: id, user: 'hỏi $id', assistant: 'đáp $id', status: AssistantStatus.reply,
        createdAt: when?.toUtc()); // backend trả giờ UTC

    Future<void> open(WidgetTester t, FakeApi api) async {
      await t.pumpWidget(ChangeNotifierProvider<SessionProvider>.value(
        value: _Session(),
        child: MaterialApp(home: AssistantScreen(api: api)),
      ));
      await t.pumpAndSettle();
    }

    testWidgets('mỗi ngày một nhãn, giờ theo máy', (t) async {
      await open(t, FakeApi([pair('b', at(0, 0, 5)), pair('a', at(1, 16, 10))]));
      expect(find.text('Hôm qua'), findsOneWidget);
      expect(find.text('Hôm nay'), findsOneWidget);
      expect(find.text('16:10'), findsNWidgets(2)); // câu hỏi + câu trả lời
      expect(find.text('00:05'), findsNWidgets(2));
      final y = [for (final s in ['Hôm qua', 'hỏi a', 'đáp a', 'Hôm nay', 'hỏi b'])
        t.getTopLeft(find.text(s)).dy];
      expect(y, [...y]..sort());
    });

    testWidgets('cùng ngày → chỉ một nhãn; ngày cũ ghi dd/MM/yyyy', (t) async {
      await open(t, FakeApi([
        pair('b', DateTime(2026, 1, 5, 9, 30)), pair('a', DateTime(2026, 1, 5, 8, 0))]));
      expect(find.text('05/01/2026'), findsOneWidget);
    });

    testWidgets('lượt không có giờ → không hiện nhãn, không lỗi', (t) async {
      await open(t, FakeApi([pair('a', null)]));
      expect(find.text('đáp a'), findsOneWidget);
      expect(find.text('Hôm nay'), findsNothing);
      expect(find.textContaining(RegExp(r'^\d\d:\d\d$')), findsNothing);
    });

    test('tin vừa gửi có giờ ngay; trả lời dùng giờ máy chủ đổi về giờ máy', () async {
      final api = FakeApi()..gate = Completer();
      final c = AssistantController(api, uid: 'A');
      final done = c.send('chào');
      expect(c.messages.single.at, isNotNull);
      api.gate!.complete(AssistantTurn(
          status: AssistantStatus.reply, text: 'Dạ', createdAt: DateTime.utc(2026, 12, 13, 18)));
      await done;
      expect(c.messages.last.at, DateTime.utc(2026, 12, 13, 18).toLocal());
      expect(c.messages.last.at!.isUtc, isFalse);
    });
  });

  group('AssistantController', () {
    test('tải lịch sử: cũ ở trên, mới ở dưới; cuộn lên tải trang cũ hơn', () async {
      final api = FakeApi([_pair(3), _pair(2), _pair(1)]); // mới → cũ
      final c = AssistantController(api, uid: 'A');
      await c.loadInitial();
      expect(c.messages.map((m) => m.text), ['hỏi 2', 'đáp 2', 'hỏi 3', 'đáp 3']);
      expect(c.hasMore, isTrue);
      await c.loadMore();
      expect(c.messages.first.text, 'hỏi 1');
      expect(c.messages.length, 6);
      expect(c.hasMore, isFalse);
    });

    test('lịch sử rỗng → trạng thái rỗng', () async {
      final c = AssistantController(FakeApi(), uid: 'A');
      await c.loadInitial();
      expect(c.isEmpty, isTrue);
    });

    test('gửi câu hỏi → thêm tin của khách và câu trả lời, giữ trạng thái handoff', () async {
      final api = FakeApi();
      final c = AssistantController(api, uid: 'A');
      await c.loadInitial();
      await c.send('  bạc xỉu bao nhiêu  ');
      expect(c.messages.map((m) => m.text), ['bạc xỉu bao nhiêu', 'Dạ, bạc xỉu bao nhiêu']);
      expect(api.sent.single.$2, matches(RegExp(r'^[0-9a-f]{32}$')));

      api.gate = Completer();
      final f = c.send('dị ứng sữa uống được không');
      expect(c.sending, isTrue);
      api.gate!.complete(const AssistantTurn(status: AssistantStatus.handoff, text: 'NV'));
      await f;
      expect(c.messages.last.status, AssistantStatus.handoff);
      expect(c.sending, isFalse);
    });

    test('gửi lỗi → hiện lỗi; Gửi lại dùng đúng request_id cũ', () async {
      final api = FakeApi()..sendError = const AssistantError('mất mạng');
      final c = AssistantController(api, uid: 'A');
      await c.send('trà đào còn không');
      final failed = c.messages.single;
      expect(failed.error, 'mất mạng');

      api.sendError = null;
      await c.retry(failed);
      expect(api.sent.length, 2);
      expect(api.sent[0].$2, api.sent[1].$2);
      expect(c.messages.first.error, isNull);
      expect(c.messages.length, 2);
    });

    test('xóa lịch sử trong lúc chờ model → bỏ qua câu trả lời cũ', () async {
      final api = FakeApi([_pair(1)]);
      final c = AssistantController(api, uid: 'A');
      await c.loadInitial();
      api.gate = Completer();
      final pending = c.send('atiso nóng giá sao');
      expect(await c.clearHistory(), isNull);
      api.gate!.complete(const AssistantTurn(status: AssistantStatus.reply, text: 'cũ'));
      await pending;
      expect(api.clears, 1);
      expect(c.messages, isEmpty);
      expect(c.sending, isFalse);
    });
  });

  group('Gợi ý món + hỏi vị trí', () {
    const here = AssistantLocation(21.0285, 105.8542);

    Future<(AssistantController, FakeApi)> asked({Locate? locate}) async {
      final api = FakeApi();
      final c = AssistantController(api, uid: 'A', locate: locate ?? () async => here);
      await c.send('gợi ý món cho mình');
      expect(c.messages.last.status, AssistantStatus.askLocation);
      expect(c.messages.last.pendingId, 'pend-1');
      return (c, api);
    }

    test('Dùng vị trí hiện tại → gửi lại có tọa độ + pending_id + request_id mới', () async {
      final (c, api) = await asked();
      await c.useCurrentLocation(c.messages.last);
      expect(api.calls.length, 2);
      final again = api.calls.last;
      expect(again.pendingId, 'pend-1');
      expect(again.location, same(here));
      expect(again.requestId, isNot(api.calls.first.requestId));
      // câu hỏi vị trí biến mất; còn câu của khách + câu gợi ý (giống lịch sử trên server)
      expect(c.messages.map((m) => m.status),
          [AssistantStatus.reply, AssistantStatus.recommend]);
      expect(c.messages.first.text, 'gợi ý món cho mình');
      final tabs = c.messages.last.tabs!;
      expect(tabs.personal.single.name, 'Trà mãng cầu');
      expect(tabs.defaultTab, RecommendTab.personal);
      expect(c.messages.last.showNote, isTrue);
    });

    test('từ chối quyền vị trí → trả lỗi để mở bản đồ, chưa gửi gì', () async {
      final (c, api) = await asked(
          locate: () async => throw const LocationError('Bạn chưa cho phép app dùng vị trí'));
      final ask = c.messages.last;
      expect(await c.useCurrentLocation(ask), 'Bạn chưa cho phép app dùng vị trí');
      expect(api.calls.length, 1);
      expect(c.messages.last, same(ask));
      expect(c.locating, isFalse);
      // chọn trên bản đồ
      await c.answerLocation(ask, location: const AssistantLocation(10.77, 106.7));
      expect(api.calls.last.location!.lat, 10.77);
      expect(c.location!.lng, 106.7);
    });

    test('Bỏ qua → gửi location_skipped; chỉ còn tab Bán chạy, không chú thích', () async {
      final (c, api) = await asked();
      await c.answerLocation(c.messages.last);
      expect(api.calls.last.skipped, isTrue);
      expect(api.calls.last.location, isNull);
      expect(api.calls.last.pendingId, 'pend-1');
      expect(c.messages.last.tabs!.personal, isEmpty);
      expect(c.messages.last.showNote, isFalse);
    });

    test('câu gợi ý thứ 2 trong phiên gửi kèm vị trí ngay, không hỏi lại', () async {
      final (c, api) = await asked();
      await c.useCurrentLocation(c.messages.last);
      await c.send('gợi ý món khác đi');
      expect(api.calls.length, 3);
      expect(api.calls.last.location, same(here));
      expect(api.calls.last.pendingId, isNull);
      expect(c.messages.last.status, AssistantStatus.recommend);
      expect(c.messages.last.showNote, isFalse); // chú thích chỉ lần đầu trong phiên
    });

    test('lượt đầu không dùng thời tiết / lịch sử mua → chưa chú thích, để dành cho lượt có dùng', () async {
      final (c, api) = await asked();
      api.weatherUsed = false;
      await c.useCurrentLocation(c.messages.last);
      expect(c.messages.last.showNote, isFalse);
      api.weatherUsed = true;
      await c.send('gợi ý món khác đi');
      expect(c.messages.last.showNote, isTrue);
      expect(c.messages.last.tabs!.note, 'Gợi ý dựa trên thời tiết');
    });

    test('hỏi câu khác khi chưa trả lời vị trí → bỏ câu hỏi vị trí', () async {
      final (c, _) = await asked();
      await c.send('bạc xỉu bao nhiêu');
      expect(c.messages.where((m) => m.status == AssistantStatus.askLocation), isEmpty);
    });

    test('vào lại màn / mở lại app → còn vị trí, câu gợi ý không hỏi lại; tài khoản khác thì không', () async {
      final (c, _) = await asked();
      await c.useCurrentLocation(c.messages.last);
      c.dispose();
      final api = FakeApi();
      final again = AssistantController(api, uid: 'A');
      await again.restoreLocation();
      expect(again.location!.lat, here.lat);
      await again.send('gợi ý món khác đi');
      expect(api.calls.single.location!.lat, here.lat);
      expect(again.messages.last.status, AssistantStatus.recommend);
      final other = AssistantController(FakeApi(), uid: 'B');
      await other.restoreLocation();
      expect(other.location, isNull);
    });

    test('Bỏ qua chỉ nhớ trong lần mở màn này', () async {
      final (c, _) = await asked();
      await c.answerLocation(c.messages.last);
      expect(c.locationSkipped, isTrue);
      final again = AssistantController(FakeApi(), uid: 'A');
      await again.restoreLocation();
      expect(again.location, isNull);
      expect(again.locationSkipped, isFalse);
    });

    test('đăng xuất → quên vị trí', () async {
      final (c, _) = await asked();
      await c.useCurrentLocation(c.messages.last);
      await AssistantLocationStore.instance.clearAll();
      final again = AssistantController(FakeApi(), uid: 'A');
      await again.restoreLocation();
      expect(again.location, isNull);
    });

    test('lịch sử có lượt gợi ý → vẽ lại thẻ món', () async {
      final api = FakeApi([
        const AssistantPair(id: 't1', user: 'gợi ý món', assistant: 'Dạ', status:
            AssistantStatus.recommend, tabs: RecommendTabs(popular: [_hot])),
      ]);
      final c = AssistantController(api, uid: 'A');
      await c.loadInitial();
      expect(c.messages.last.tabs!.popular.single.productId, 'p2');
    });
  });

  group('RecommendCards', () {
    const bothNote = 'Gợi ý dựa trên thời tiết và các món bạn từng mua';
    Future<void> pump(WidgetTester t, RecommendTabs tabs,
        {bool note = false, void Function(RecommendItem)? onOpen, VoidCallback? onMenu}) =>
        t.pumpWidget(MaterialApp(
            home: Scaffold(body: RecommendCards(
                tabs: tabs, showNote: note, onOpen: onOpen, onMenu: onMenu))));

    testWidgets('mở đúng default_tab, chuyển tab được, thẻ hiện đủ thông tin', (t) async {
      await pump(t, const RecommendTabs(personal: [_item], popular: [_hot, _one],
          defaultTab: RecommendTab.popular, usedWeather: true, usedPurchases: true), note: true);
      expect(find.text('Cà phê sữa'), findsOneWidget);
      expect(find.text('Size M · 22.000đ'), findsOneWidget);
      expect(find.text('Bánh flan'), findsOneWidget);
      expect(find.text('15.000đ'), findsOneWidget); // món 1 cỡ: không ghi size
      expect(find.text('bán 120 ly trong 30 ngày qua'), findsOneWidget);
      expect(find.text('Trà mãng cầu'), findsNothing);
      expect(find.text(bothNote), findsNothing); // chú thích chỉ ở tab cá nhân

      await t.tap(find.byKey(const Key('tab-personal')));
      await t.pump();
      expect(find.text('Trà mãng cầu'), findsOneWidget);
      expect(find.text('Cà phê sữa'), findsNothing);
      expect(find.text(bothNote), findsOneWidget);
    });

    testWidgets('chú thích chỉ ghi yếu tố đã dùng; không dùng gì → không hiện', (t) async {
      for (final (weather, purchases, text) in [
        (true, true, bothNote),
        (true, false, 'Gợi ý dựa trên thời tiết'),
        (false, true, 'Gợi ý dựa trên các món bạn từng mua'),
        (false, false, null),
      ]) {
        final tabs = RecommendTabs(personal: const [_item], defaultTab: RecommendTab.personal,
            usedWeather: weather, usedPurchases: purchases);
        await pump(t, tabs, note: true);
        expect(tabs.note, text);
        expect(find.textContaining('Gợi ý dựa trên'), text == null ? findsNothing : findsOneWidget);
        if (text != null) expect(find.text(text), findsOneWidget);
      }
    });

    testWidgets('personal rỗng → chỉ 1 tab, không có nút chuyển', (t) async {
      await pump(t, const RecommendTabs(popular: [_hot], defaultTab: RecommendTab.personal));
      expect(find.byKey(const Key('tab-personal')), findsNothing);
      expect(find.byKey(const Key('tab-popular')), findsNothing);
      expect(find.text('Bán chạy'), findsOneWidget);
      expect(find.text('Cà phê sữa'), findsOneWidget);
    });

    testWidgets('bấm thẻ → mở món đúng product_id', (t) async {
      RecommendItem? opened;
      await pump(t, const RecommendTabs(personal: [_item], popular: [_hot],
          defaultTab: RecommendTab.personal), onOpen: (i) => opened = i);
      await t.tap(find.byKey(const Key('recommend-item-p1')));
      expect(opened?.productId, 'p1');
    });

    testWidgets('dưới thẻ món có nút Xem menu', (t) async {
      var opened = 0;
      await pump(t, const RecommendTabs(popular: [_hot]), onMenu: () => opened++);
      await t.tap(find.text('Xem menu'));
      expect(opened, 1);
    });

    testWidgets('3 nút vị trí gọi đúng hàm; đang bận thì khóa', (t) async {
      final taps = <String>[];
      Widget buttons(bool busy) => MaterialApp(home: Scaffold(body: AskLocationButtons(
          busy: busy, onCurrent: () => taps.add('gps'), onMap: () => taps.add('map'),
          onSkip: () => taps.add('skip'))));
      await t.pumpWidget(buttons(false));
      for (final k in ['location-current', 'location-map', 'location-skip']) {
        await t.tap(find.byKey(Key(k)));
      }
      expect(taps, ['gps', 'map', 'skip']);
      await t.pumpWidget(buttons(true));
      await t.tap(find.byKey(const Key('location-skip')));
      expect(taps.length, 3);
    });
  });

  group('Thanh vị trí + nhiệt độ (16/12/2026)', () {
    const here = AssistantLocation(16.0611, 108.2272, fromGps: true);
    const friend = AssistantLocation(16.0471, 108.2068, label: 'Chợ Hàn, Phường Hải Châu');

    test('chọn vị trí → đọc nhiệt độ + tên chỗ; câu sau trong 10 phút không đọc lại', () async {
      final api = FakeApi();
      final c = AssistantController(api, uid: 'A', describe: (at) async => 'Cầu Rồng, Phường An Hải');
      await c.setLocation(here);
      await pumpEventQueue();
      expect(c.location!.label, 'Cầu Rồng, Phường An Hải');
      expect(c.location!.fromGps, isTrue);
      expect(c.weather!.text, '31°C, nắng nhẹ');
      expect(api.weatherAsked.single.lat, here.lat);
      await c.send('bạc xỉu bao nhiêu');
      await pumpEventQueue();
      expect(api.calls.last.location!.lat, here.lat); // vị trí GPS giữ nguyên, gửi kèm câu sau
      expect(api.weatherAsked.length, 1);
    });

    test('đổi sang chỗ khác (đặt hộ bạn bè) → đọc nhiệt độ chỗ mới, câu gợi ý sau dùng chỗ mới', () async {
      final api = FakeApi();
      var described = 0;
      final c = AssistantController(api, uid: 'A', describe: (at) async {
        described++;
        return 'chỗ GPS';
      });
      await c.setLocation(here);
      await pumpEventQueue();
      api.weatherNow = const AssistantWeather(tempC: 19.6, rainy: true, description: 'mưa vừa');
      await c.setLocation(friend);
      await pumpEventQueue();
      expect(c.location!.label, 'Chợ Hàn, Phường Hải Châu');
      expect(described, 1); // đã có tên từ ô tìm kiếm → không hỏi tên lại
      expect(c.weather!.text, '20°C, mưa vừa');
      expect(api.weatherAsked.last.lat, friend.lat);
      await c.send('gợi ý món cho mình');
      expect(api.calls.last.location, same(friend));
      expect(c.messages.last.status, AssistantStatus.recommend);
    });

    test('đang có câu hỏi vị trí → chọn ở thanh vị trí là trả lời luôn', () async {
      final api = FakeApi();
      final c = AssistantController(api, uid: 'A', describe: (_) async => null);
      await c.send('gợi ý món cho mình');
      expect(c.messages.last.status, AssistantStatus.askLocation);
      await c.setLocation(friend);
      expect(api.calls.length, 2);
      expect(api.calls.last.pendingId, 'pend-1');
      expect(api.calls.last.location, same(friend));
      expect(c.messages.last.status, AssistantStatus.recommend);
      expect(c.messages.where((m) => m.status == AssistantStatus.askLocation), isEmpty);
    });

    test('thời tiết tắt / lỗi → không ghi nhiệt độ, không treo', () async {
      final api = FakeApi()..weatherNow = null;
      final c = AssistantController(api, uid: 'A', describe: (_) async => null);
      await c.setLocation(here);
      await pumpEventQueue();
      expect(c.weather, isNull);
      expect(c.weatherLoading, isFalse);
      expect(c.weatherFailed, isTrue);
      expect(c.location!.label, isNull);
      api.weatherNow = const AssistantWeather(tempC: 30);
      await c.refreshWeather(); // lần trước lỗi → đọc lại ngay, không đợi 10 phút
      expect(c.weather!.text, '30°C');
      expect(c.weatherFailed, isFalse);
    });

    testWidgets('viên vị trí luôn có dưới tiêu đề; Dùng vị trí hiện tại → ghi tên chỗ + nhiệt độ', (t) async {
      final api = FakeApi();
      await t.pumpWidget(ChangeNotifierProvider<SessionProvider>.value(
        value: _Session(),
        child: MaterialApp(
          home: AssistantScreen(
            api: api,
            locate: () async => here,
            describe: (_) async => 'Cầu Rồng, Phường An Hải',
          ),
        ),
      ));
      await t.pumpAndSettle();
      final pill = find.byKey(const Key('assistant-location'));
      expect(pill, findsOneWidget); // chưa có tin nhắn vẫn có
      expect(find.descendant(of: pill, matching: find.text('Chọn vị trí xem thời tiết')), findsOneWidget);
      await t.tap(pill);
      await t.pumpAndSettle();
      expect(find.text('Chưa chọn vị trí: gợi ý món chưa tính thời tiết'), findsOneWidget);
      await t.tap(find.byKey(const Key('location-gps')));
      await t.pumpAndSettle();
      expect(find.descendant(of: pill, matching: find.text('Cầu Rồng, Phường An Hải · 31°C, nắng nhẹ')),
          findsOneWidget);
      expect(find.descendant(of: pill, matching: find.byIcon(Icons.location_on_rounded)), findsOneWidget);
      // viên nằm dưới thanh tiêu đề, dồn sang phải, rộng vừa chữ (không kéo hết chiều ngang)
      final screen = t.getSize(find.byType(Scaffold)).width;
      expect(t.getTopLeft(pill).dy, greaterThan(t.getBottomLeft(find.text('Hỏi trợ lý AI')).dy));
      expect(t.getTopRight(pill).dx, closeTo(screen - 16, 0.5));
      expect(t.getSize(pill).width, lessThan(screen - 40));
    });

    testWidgets('thoát màn rồi vào lại → viên vẫn ghi tên chỗ + nhiệt độ, không đọc lại trong 10 phút',
        (t) async {
      final api = FakeApi();
      Widget screen() => ChangeNotifierProvider<SessionProvider>.value(
            value: _Session(),
            child: MaterialApp(
              home: AssistantScreen(
                api: api,
                locate: () async => here,
                describe: (_) async => 'Cầu Rồng, Phường An Hải',
              ),
            ),
          );
      await t.pumpWidget(screen());
      await t.pumpAndSettle();
      await t.tap(find.byKey(const Key('assistant-location')));
      await t.pumpAndSettle();
      await t.tap(find.byKey(const Key('location-gps')));
      await t.pumpAndSettle();
      await t.pumpWidget(const SizedBox()); // thoát màn trợ lý
      await t.pumpAndSettle();
      await t.pumpWidget(screen()); // vào lại
      await t.pumpAndSettle();
      expect(find.text('Cầu Rồng, Phường An Hải · 31°C, nắng nhẹ'), findsOneWidget);
      expect(api.weatherAsked.length, 1);
    });

    test('mở lại app (nhiệt độ chưa nhớ) → đọc nhiệt độ mới cho chỗ đã lưu', () async {
      await AssistantLocationStore.instance.save('A', friend);
      final api = FakeApi();
      final c = AssistantController(api, uid: 'A', describe: (_) async => 'không được gọi');
      await c.restoreLocation();
      await pumpEventQueue();
      expect(c.location!.label, 'Chợ Hàn, Phường Hải Châu');
      expect(api.weatherAsked.single.lat, friend.lat);
      expect(c.weather!.text, '31°C, nắng nhẹ');
    });

    testWidgets('không đọc được thời tiết → ghi rõ; mở bảng chọn thì đọc lại', (t) async {
      final api = FakeApi()..weatherNow = null;
      await t.pumpWidget(ChangeNotifierProvider<SessionProvider>.value(
        value: _Session(),
        child: MaterialApp(
          home: AssistantScreen(api: api, locate: () async => here, describe: (_) async => 'Cầu Rồng'),
        ),
      ));
      await t.pumpAndSettle();
      await t.tap(find.byKey(const Key('assistant-location')));
      await t.pumpAndSettle();
      await t.tap(find.byKey(const Key('location-gps')));
      await t.pumpAndSettle();
      expect(find.text('Cầu Rồng · chưa xem được thời tiết'), findsOneWidget);
      api.weatherNow = const AssistantWeather(tempC: 28.6, description: 'mây rải rác');
      await t.tap(find.byKey(const Key('assistant-location')));
      await t.pumpAndSettle();
      expect(find.text('Cầu Rồng · 29°C, mây rải rác'), findsNWidgets(2)); // viên + dòng đầu bảng chọn
    });
  });

  group('Lưu vị trí trên máy (shared_preferences)', () {
    test('lưu / đọc theo tài khoản; đăng xuất xóa hết; dữ liệu hỏng → coi như chưa chọn', () async {
      SharedPreferences.setMockInitialValues({'khac': 'giu nguyen'});
      final store = PrefsLocationStore();
      await store.save('A', const AssistantLocation(16.06, 108.22, label: 'Cầu Rồng', fromGps: true));
      await store.save('B', const AssistantLocation(10.77, 106.7));
      final a = (await store.load('A'))!;
      expect([a.lat, a.lng, a.label, a.fromGps], [16.06, 108.22, 'Cầu Rồng', true]);
      expect((await store.load('B'))!.label, isNull);
      expect(await store.load('C'), isNull);
      await store.clearAll();
      expect(await store.load('A'), isNull);
      expect(await store.load('B'), isNull);
      expect((await SharedPreferences.getInstance()).getString('khac'), 'giu nguyen');
      SharedPreferences.setMockInitialValues({'assistant_location_v1_A': '{"lat": "x"}'});
      expect(await PrefsLocationStore().load('A'), isNull);
    });
  });

  group('AssistantService', () {
    test('gửi kèm token, request_id; đọc JSON tiếng Việt', () async {
      late http.Request seen;
      final client = MockClient((req) async {
        seen = req;
        return http.Response.bytes(
          utf8.encode(jsonEncode({
            'status': 'reply',
            'text': 'Dạ, Bạc Xỉu size L giá 35.000đ ạ.',
            'created_at': '2026-12-09T10:00:00+00:00',
            'id': 'x1',
          })),
          200,
        );
      });
      final s = AssistantService(
          baseUrl: 'http://localhost:8000', client: client, token: () async => 'tok');
      final turn = await s.send('bạc xỉu L', 'abcdef123456');
      expect(seen.url.toString(), 'http://localhost:8000/assistant/chat');
      expect(seen.headers['authorization'], 'Bearer tok');
      expect(jsonDecode(seen.body), {'message': 'bạc xỉu L', 'request_id': 'abcdef123456'});
      expect(turn.text, 'Dạ, Bạc Xỉu size L giá 35.000đ ạ.');
    });

    test('gửi pending_id + vị trí / bỏ qua; đọc ask_location và thẻ món', () async {
      final bodies = <Map<String, dynamic>>[];
      var reply = <String, dynamic>{
        'status': 'ask_location', 'text': 'xem thời tiết?', 'created_at': 'x', 'id': null,
        'pending_id': 'pend-xyz-1234567890',
      };
      final client = MockClient((req) async {
        bodies.add(jsonDecode(req.body) as Map<String, dynamic>);
        return http.Response.bytes(utf8.encode(jsonEncode(reply)), 200);
      });
      final s = AssistantService(baseUrl: 'http://h', client: client, token: () async => 't');
      final ask = await s.send('gợi ý món', 'req00001');
      expect(bodies.last, {'message': 'gợi ý món', 'request_id': 'req00001'});
      expect(ask.status, AssistantStatus.askLocation);
      expect(ask.pendingId, 'pend-xyz-1234567890');

      reply = {
        'status': 'recommend', 'text': 'Dạ', 'created_at': 'x', 'id': 'r1',
        'default_tab': 'personal',
        'tabs': {
          'personal': [
            {'product_id': 'p1', 'name': 'Trà', 'size': 'S', 'price': 17000,
              'image_url': '', 'reason': 'bạn hay gọi món này'},
          ],
          'popular': [],
        },
      };
      final rec = await s.send('gợi ý món', 'req00002',
          pendingId: ask.pendingId, location: const AssistantLocation(21.03, 105.85));
      expect(bodies.last['pending_id'], 'pend-xyz-1234567890');
      expect(bodies.last['location'], {'lat': 21.03, 'lng': 105.85});
      expect(bodies.last.containsKey('location_skipped'), isFalse);
      expect(rec.status, AssistantStatus.recommend);
      expect(rec.tabs!.defaultTab, RecommendTab.personal);
      expect(rec.tabs!.personal.single.price, 17000);
      expect(rec.tabs!.popular, isEmpty);
      expect(rec.tabs!.note, isNull); // backend cũ không có based_on

      reply['based_on'] = ['purchases'];
      final used = await s.send('gợi ý món', 'req00002b', locationSkipped: true);
      expect(used.tabs!.note, 'Gợi ý dựa trên các món bạn từng mua');

      await s.send('gợi ý món', 'req00003', locationSkipped: true);
      expect(bodies.last['location_skipped'], isTrue);
      expect(bodies.last.containsKey('location'), isFalse);
    });

    test('lịch sử có cursor; lỗi 401 / mất kết nối thành câu tiếng Việt', () async {
      final urls = <Uri>[];
      final client = MockClient((req) async {
        urls.add(req.url);
        if (req.url.queryParameters['cursor'] == 'bad') return http.Response('', 401);
        return http.Response(jsonEncode({'items': [], 'next_cursor': null}), 200);
      });
      final s = AssistantService(baseUrl: 'http://h', client: client, token: () async => 't');
      await s.history(cursor: 'c9');
      expect(urls.last.queryParameters, {'limit': '20', 'cursor': 'c9'});
      expect(s.history(cursor: 'bad'), throwsA(isA<AssistantError>()));

      final down = AssistantService(
          baseUrl: 'http://h',
          client: MockClient((_) async => throw http.ClientException('refused')),
          token: () async => 't');
      expect(down.clear(), throwsA(isA<AssistantError>()));
    });

    test('chờ quá ASSISTANT_TIMEOUT_SECONDS → báo "quá lâu"; giá trị lạ → 7 s', () async {
      final slow = AssistantService(
          baseUrl: 'http://h',
          client: MockClient((_) async {
            await Future<void>.delayed(const Duration(milliseconds: 200));
            return http.Response('{}', 200);
          }),
          token: () async => 't',
          sendTimeout: const Duration(milliseconds: 50));
      expect(
          slow.send('chào', 'r1'),
          throwsA(isA<AssistantError>()
              .having((e) => e.message, 'message', contains('quá lâu'))));

      expect(EnvConfig.parseAssistantTimeout('25'), const Duration(seconds: 25));
      for (final raw in ['', 'abc', '0', '2', '500']) {
        expect(EnvConfig.parseAssistantTimeout(raw), const Duration(seconds: 7), reason: raw);
      }
    });

    test('chưa đăng nhập / chưa cấu hình → báo lỗi, không gọi mạng', () async {
      var calls = 0;
      final client = MockClient((_) async {
        calls++;
        return http.Response('{}', 200);
      });
      expect(AssistantService(baseUrl: 'http://h', client: client, token: () async => null)
          .history(), throwsA(isA<AssistantError>()));
      expect(AssistantService(baseUrl: '', client: client, token: () async => 't').history(),
          throwsA(isA<AssistantError>()));
      await Future<void>.delayed(Duration.zero);
      expect(calls, 0);
    });
  });

  group('Nút Trợ lý AI ở Trang chủ', () {
    Future<void> show(WidgetTester t, UserRole role, {String env = 'http://localhost:8000'}) async {
      dotenv.testLoad(fileInput: 'ASSISTANT_API=$env');
      await t.pumpWidget(ChangeNotifierProvider<SessionProvider>.value(
        value: _Session(role),
        child: MaterialApp(
          home: const Scaffold(body: AssistantButton()),
          routes: {'/assistant': (_) => const Text('màn trợ lý')},
        ),
      ));
    }

    testWidgets('khách bấm → mở màn trợ lý', (t) async {
      await show(t, UserRole.customer);
      await t.tap(find.text('Trợ lý AI'));
      await t.pumpAndSettle();
      expect(find.text('màn trợ lý'), findsOneWidget);
    });

    testWidgets('admin, nhân viên không thấy nút', (t) async {
      for (final role in [UserRole.admin, UserRole.staff]) {
        await show(t, role);
        expect(find.text('Trợ lý AI'), findsNothing);
      }
    });

    testWidgets('chưa cấu hình ASSISTANT_API → ẩn', (t) async {
      await show(t, UserRole.customer, env: '');
      expect(find.text('Trợ lý AI'), findsNothing);
    });
  });

  test('chỉ khách mở được màn trợ lý', () {
    expect(guardRoute('/assistant', UserRole.customer), isNull);
    expect(guardRoute('/assistant', UserRole.staff), isNotNull);
    expect(guardRoute('/assistant', null), '/login');
  });
}
