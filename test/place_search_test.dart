import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:latlong2/latlong.dart';
import 'package:meow_coffee/services/place_search_service.dart';
import 'package:meow_coffee/widgets/map_location_picker.dart';

http.Response _json(Object body, [int status = 200]) =>
    http.Response.bytes(utf8.encode(jsonEncode(body)), status);

const _suggestions = [
  {
    'ref_id': 'auto:cau-rong',
    'name': 'Cầu Rồng',
    'address': 'Phường An Hải,Thành Phố Đà Nẵng',
    'display': 'Cầu Rồng Phường An Hải,Thành Phố Đà Nẵng',
  },
  {'ref_id': '', 'name': 'bỏ vì không có ref_id'},
  {'ref_id': 'auto:cho-han', 'name': '', 'address': '', 'display': 'Chợ Hàn'},
];

/// Vietmap giả: autocomplete / place / reverse; ghi lại các URL đã gọi.
MockClient _vietmap(List<Uri> seen, {int status = 200}) => MockClient((req) async {
      seen.add(req.url);
      if (status != 200) return http.Response('Your request is limited', status);
      final path = req.url.path;
      if (path.endsWith('/autocomplete/v4')) return _json(_suggestions);
      if (path.endsWith('/place/v4')) {
        return _json({'display': 'Cầu Rồng', 'lat': 16.0612, 'lng': 108.2275});
      }
      if (path.endsWith('/reverse/v4')) {
        return _json([
          {'name': '197 Trần Phú', 'address': 'Phường Hải Châu,Thành Phố Đà Nẵng', 'lat': 16.07, 'lng': 108.22},
        ]);
      }
      return http.Response('', 404);
    });

void main() {
  group('PlaceSearchService (Vietmap)', () {
    test('gợi ý: gửi khóa + chữ + vị trí ưu tiên; bỏ mục thiếu ref_id', () async {
      final seen = <Uri>[];
      final s = PlaceSearchService(apiKey: 'k-test', client: _vietmap(seen));
      final found = await s.autocomplete('  cầu rồng ', focus: const LatLng(16.05, 108.2));
      final q = seen.single.queryParameters;
      expect(seen.single.path, '/api/autocomplete/v4');
      expect(q['apikey'], 'k-test');
      expect(q['text'], 'cầu rồng');
      expect(q['focus'], '16.05,108.2');
      expect(q['display_type'], '1');
      expect(found.map((f) => f.name), ['Cầu Rồng', 'Chợ Hàn']);
      expect(found.first.label, 'Cầu Rồng, Phường An Hải');
      expect(found.last.label, 'Chợ Hàn');
    });

    test('gõ dưới 2 ký tự → không gọi (mỗi lần gọi tốn 1 lượt)', () async {
      final seen = <Uri>[];
      final s = PlaceSearchService(apiKey: 'k', client: _vietmap(seen));
      expect(await s.autocomplete(' c '), isEmpty);
      expect(seen, isEmpty);
    });

    test('chọn gợi ý → tọa độ từ Place v4; tên chỗ từ Reverse v4', () async {
      final seen = <Uri>[];
      final s = PlaceSearchService(apiKey: 'k', client: _vietmap(seen));
      final suggestion = (await s.autocomplete('cầu rồng')).first;
      final place = await s.place(suggestion);
      expect(seen.last.queryParameters['refid'], 'auto:cau-rong');
      expect(place.point, const LatLng(16.0612, 108.2275));
      expect(place.label, 'Cầu Rồng, Phường An Hải');
      expect(await s.reverse(const LatLng(16.07, 108.22)), '197 Trần Phú, Phường Hải Châu');
    });

    test('khóa sai / hết lượt / mất mạng → lỗi tiếng Việt, không lộ khóa', () async {
      for (final (status, message) in [(401, 'Khóa Vietmap không hợp lệ'), (423, 'Đã hết lượt tìm kiếm miễn phí')]) {
        final s = PlaceSearchService(apiKey: 'bi-mat', client: _vietmap([], status: status));
        await expectLater(s.autocomplete('cầu rồng'),
            throwsA(isA<PlaceSearchError>().having((e) => e.message, 'message', message)));
        expect(await s.reverse(const LatLng(16, 108)), isNull);
      }
      final offline = PlaceSearchService(
          apiKey: 'bi-mat', client: MockClient((_) async => throw const SocketException('x bi-mat')));
      await expectLater(offline.autocomplete('cầu rồng'),
          throwsA(isA<PlaceSearchError>().having((e) => e.message, 'message', isNot(contains('bi-mat')))));
    });

    test('chưa có khóa → tắt, không gọi', () async {
      final seen = <Uri>[];
      final s = PlaceSearchService(apiKey: '', client: _vietmap(seen));
      expect(s.enabled, isFalse);
      expect(await s.reverse(const LatLng(16, 108)), isNull);
      expect(seen, isEmpty);
    });
  });

  group('Màn chọn bản đồ: ô tìm kiếm', () {
    HttpOverrides? previous;
    setUpAll(() {
      previous = HttpOverrides.current;
      HttpOverrides.global = _OfflineTiles();
    });
    tearDownAll(() => HttpOverrides.global = previous);

    Future<Future<PickedPlace?>> open(WidgetTester t, PlaceSearchService search) async {
      late Future<PickedPlace?> result;
      await t.pumpWidget(MaterialApp(
        home: Builder(
          builder: (context) => TextButton(
            onPressed: () => result = pickPlaceOnMap(context,
                initial: const LatLng(16.0544, 108.2022), title: 'Chọn vị trí', search: search),
            child: const Text('mở'),
          ),
        ),
      ));
      await t.tap(find.text('mở'));
      await t.pumpAndSettle();
      return result;
    }

    testWidgets('gõ tên chỗ → chọn gợi ý → ghim tới đúng chỗ, xác nhận trả kèm tên', (t) async {
      final seen = <Uri>[];
      final result = await open(t, PlaceSearchService(apiKey: 'k', client: _vietmap(seen)));
      await t.enterText(find.byKey(const Key('map-search')), 'cầu rồng');
      await t.pump(const Duration(milliseconds: 200));
      expect(seen, isEmpty); // chờ khách ngưng gõ
      await t.pump(const Duration(milliseconds: 300));
      await t.pumpAndSettle();
      expect(seen.length, 1);
      expect(find.text('Cầu Rồng'), findsOneWidget);
      await t.tap(find.text('Cầu Rồng'));
      await t.pumpAndSettle();
      final camera = MapCamera.of(t.element(find.byType(TileLayer)));
      expect(camera.center.latitude, closeTo(16.0612, 1e-6));
      expect(camera.center.longitude, closeTo(108.2275, 1e-6));
      expect(find.text('📍 Cầu Rồng, Phường An Hải'), findsOneWidget);
      await t.tap(find.text('Xác nhận vị trí này'));
      await t.pumpAndSettle();
      final picked = await result;
      expect(picked!.label, 'Cầu Rồng, Phường An Hải');
      expect(picked.point.latitude, closeTo(16.0612, 1e-6));
    });

    testWidgets('hết lượt → báo lỗi ngay dưới ô tìm kiếm', (t) async {
      await open(t, PlaceSearchService(apiKey: 'k', client: _vietmap([], status: 423)));
      await t.enterText(find.byKey(const Key('map-search')), 'cầu rồng');
      await t.pump(const Duration(milliseconds: 500));
      await t.pumpAndSettle();
      expect(find.text('Đã hết lượt tìm kiếm miễn phí'), findsOneWidget);
    });

    testWidgets('chưa có khóa Vietmap → không có ô tìm kiếm', (t) async {
      await open(t, PlaceSearchService(apiKey: ''));
      expect(find.byKey(const Key('map-search')), findsNothing);
      expect(find.text('Xác nhận vị trí này'), findsOneWidget);
    });
  });
}

/// Ảnh PNG 1x1 trong suốt để ô bản đồ OSM tải được khi không có mạng (như map_preview_test).
const List<int> _png = <int>[
  0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A, 0x00, 0x00, 0x00, 0x0D, 0x49, 0x48, 0x44, 0x52,
  0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x01, 0x08, 0x06, 0x00, 0x00, 0x00, 0x1F, 0x15, 0xC4,
  0x89, 0x00, 0x00, 0x00, 0x0A, 0x49, 0x44, 0x41, 0x54, 0x78, 0x9C, 0x63, 0x00, 0x01, 0x00, 0x00,
  0x05, 0x00, 0x01, 0x0D, 0x0A, 0x2D, 0xB4, 0x00, 0x00, 0x00, 0x00, 0x49, 0x45, 0x4E, 0x44, 0xAE,
  0x42, 0x60, 0x82,
];

class _OfflineTiles extends HttpOverrides {
  @override
  HttpClient createHttpClient(SecurityContext? context) => _Client();
}

class _Client implements HttpClient {
  @override
  bool autoUncompress = true;

  @override
  Future<HttpClientRequest> getUrl(Uri url) async => _Request();

  @override
  Future<HttpClientRequest> openUrl(String method, Uri url) async => _Request();

  @override
  void close({bool force = false}) {}

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _Request implements HttpClientRequest {
  @override
  final HttpHeaders headers = _Headers();

  @override
  Future<HttpClientResponse> close() async => _Response();

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _Headers implements HttpHeaders {
  @override
  void add(String name, Object value, {bool preserveHeaderCase = false}) {}

  @override
  void set(String name, Object value, {bool preserveHeaderCase = false}) {}

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _Response extends Stream<List<int>> implements HttpClientResponse {
  @override
  int get statusCode => HttpStatus.ok;

  @override
  int get contentLength => _png.length;

  @override
  HttpClientResponseCompressionState get compressionState => HttpClientResponseCompressionState.notCompressed;

  @override
  StreamSubscription<List<int>> listen(void Function(List<int> event)? onData,
          {Function? onError, void Function()? onDone, bool? cancelOnError}) =>
      Stream<List<int>>.value(_png).listen(onData, onError: onError, onDone: onDone, cancelOnError: cancelOnError);

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}
