import 'dart:async';
import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:meow_coffee/core/enums.dart';
import 'package:meow_coffee/core/route_guard.dart';
import 'package:meow_coffee/providers/assistant_controller.dart';
import 'package:meow_coffee/services/assistant_service.dart';

AssistantPair _pair(int i, {AssistantStatus status = AssistantStatus.reply}) =>
    AssistantPair(id: 't$i', user: 'hỏi $i', assistant: 'đáp $i', status: status);

/// Backend giả: lịch sử mới → cũ, phân trang 2 cặp, gửi có thể chặn để giả lập chờ model.
class FakeApi implements AssistantApi {
  List<AssistantPair> store; // mới → cũ
  Completer<AssistantTurn>? gate;
  Object? sendError;
  final sent = <(String, String)>[];
  int clears = 0;

  FakeApi([List<AssistantPair>? items]) : store = items ?? [];

  @override
  Future<AssistantPage> history({String? cursor}) async {
    final start = cursor == null ? 0 : store.indexWhere((p) => p.id == cursor) + 1;
    final page = store.skip(start).take(2).toList();
    final more = start + 2 < store.length;
    return AssistantPage(page, more ? page.last.id : null);
  }

  @override
  Future<AssistantTurn> send(String message, String requestId) async {
    sent.add((message, requestId));
    if (sendError != null) throw sendError!;
    if (gate != null) return gate!.future;
    return AssistantTurn(status: AssistantStatus.reply, text: 'Dạ, $message');
  }

  @override
  Future<void> clear() async {
    clears++;
    store = [];
  }
}

void main() {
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

  test('chỉ khách mở được màn trợ lý', () {
    expect(guardRoute('/assistant', UserRole.customer), isNull);
    expect(guardRoute('/assistant', UserRole.staff), isNotNull);
    expect(guardRoute('/assistant', null), '/login');
  });
}
