import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:latlong2/latlong.dart';
import 'package:meow_coffee/services/route_service.dart';
import 'package:meow_coffee/widgets/delivery_route_map.dart';

const shop = LatLng(16.0544, 108.2022);
const customer = LatLng(16.0325, 108.2437);
const shipper = LatLng(16.0601, 108.2105);

/// Trả lời /route của Valhalla: mỗi chặng một shape (polyline 6 chữ số).
String valhalla(List<List<LatLng>> legs, {double km = 6.829, double seconds = 874.96, int status = 0}) => jsonEncode({
      'trip': {
        'status': status,
        'units': 'kilometers',
        'legs': [for (final leg in legs) {'shape': encode6(leg)}],
        'summary': {'length': km, 'time': seconds},
      },
    });

String encode6(List<LatLng> points) {
  final out = StringBuffer();
  var lat = 0, lng = 0;
  void put(int v) {
    var n = v < 0 ? ~(v << 1) : v << 1;
    while (n >= 0x20) {
      out.writeCharCode((0x20 | (n & 0x1f)) + 63);
      n >>= 5;
    }
    out.writeCharCode(n + 63);
  }

  for (final p in points) {
    final la = (p.latitude * 1e6).round(), ln = (p.longitude * 1e6).round();
    put(la - lat);
    put(ln - lng);
    lat = la;
    lng = ln;
  }
  return out.toString();
}

void main() {
  group('decode / parse', () {
    test('decodes a precision-6 polyline', () {
      // Ví dụ của Google (độ chính xác 5) đọc ở độ chính xác 6 → chia 10.
      final points = decodePolyline6('_p~iF~ps|U_ulLnnqC_mqNvxq`@');
      expect(points.length, 3);
      expect(points[0].latitude, closeTo(3.85, 1e-9));
      expect(points[0].longitude, closeTo(-12.02, 1e-9));
      expect(points[2].latitude, closeTo(4.3252, 1e-9));
      expect(points[2].longitude, closeTo(-12.6453, 1e-9));
    });

    test('round trip through the test encoder', () {
      final pts = [shop, shipper, customer];
      final back = decodePolyline6(encode6(pts));
      for (var i = 0; i < pts.length; i++) {
        expect(back[i].latitude, closeTo(pts[i].latitude, 1e-6));
        expect(back[i].longitude, closeTo(pts[i].longitude, 1e-6));
      }
    });

    test('joins legs without repeating the shared point', () {
      final r = parseValhalla(valhalla([
        [shipper, shop],
        [shop, customer],
      ]))!;
      expect(r.points.length, 3);
      expect(r.km, 6.829);
      expect(r.time, const Duration(seconds: 875));
      expect(r.summary, '6,8 km · khoảng 15 phút');
    });

    test('no route, bad status or broken body → null', () {
      expect(parseValhalla(valhalla([[shop, customer]], status: 442)), isNull);
      expect(parseValhalla('{"error_code":171,"error":"No suitable edges"}'), isNull);
      expect(parseValhalla('not json'), isNull);
      expect(parseValhalla(valhalla([[shop]])), isNull);
    });

    test('short trips show metres and at least one minute', () {
      const r = DeliveryRoute(points: [shop, customer], km: 0.42, time: Duration(seconds: 20));
      expect(r.summary, '420 m · khoảng 1 phút');
    });
  });

  group('RouteService', () {
    test('asks Valhalla for a motor scooter route through the stops in order', () async {
      Map<String, dynamic>? sent;
      final service = RouteService(client: MockClient((req) async {
        expect(req.method, 'POST');
        expect(req.url, RouteService.valhalla);
        sent = jsonDecode(req.body) as Map<String, dynamic>;
        return http.Response(valhalla([[shipper, shop], [shop, customer]]), 200);
      }));
      final r = await service.route([shipper, shop, customer]);
      expect(r, isNotNull);
      expect(sent!['costing'], 'motor_scooter');
      expect(sent!['locations'], [
        {'lat': shipper.latitude, 'lon': shipper.longitude},
        {'lat': shop.latitude, 'lon': shop.longitude},
        {'lat': customer.latitude, 'lon': customer.longitude},
      ]);
      expect(jsonEncode(sent).contains('name'), isFalse); // chỉ gửi tọa độ
    });

    test('remembers routes; moving under ~100 m does not ask again', () async {
      var calls = 0;
      final service = RouteService(client: MockClient((_) async {
        calls++;
        return http.Response(valhalla([[shipper, customer]]), 200);
      }));
      await service.route([shipper, customer]);
      await service.route([const LatLng(16.06012, 108.21048), customer]);
      expect(calls, 1);
      expect(service.cached([shipper, customer]), isNotNull);
      await service.route([const LatLng(16.0650, 108.2105), customer]); // ~550 m
      expect(calls, 2);
    });

    test('same request in flight is shared', () async {
      var calls = 0;
      final gate = Completer<void>();
      final service = RouteService(client: MockClient((_) async {
        calls++;
        await gate.future;
        return http.Response(valhalla([[shipper, customer]]), 200);
      }));
      final a = service.route([shipper, customer]);
      final b = service.route([shipper, customer]);
      gate.complete();
      expect(await a, isNotNull);
      expect(await b, isNotNull);
      expect(calls, 1);
    });

    test('server error, refused connection or timeout → null and not remembered', () async {
      var fail = true;
      final service = RouteService(
        timeout: const Duration(milliseconds: 50),
        client: MockClient((_) async {
          if (fail) return http.Response('busy', 503);
          return http.Response(valhalla([[shipper, customer]]), 200);
        }),
      );
      expect(await service.route([shipper, customer]), isNull);
      expect(service.cached([shipper, customer]), isNull);
      fail = false;
      expect(await service.route([shipper, customer]), isNotNull);

      final refused = RouteService(client: MockClient((_) async => throw http.ClientException('refused')));
      expect(await refused.route([shipper, customer]), isNull);

      final slow = RouteService(
        timeout: const Duration(milliseconds: 20),
        client: MockClient((_) async {
          await Future<void>.delayed(const Duration(milliseconds: 200));
          return http.Response(valhalla([[shipper, customer]]), 200);
        }),
      );
      expect(await slow.route([shipper, customer]), isNull);
    });

    test('fewer than two stops → no request', () async {
      final service = RouteService(client: MockClient((_) async => fail('no request expected')));
      expect(await service.route([customer]), isNull);
    });
  });

  group('stops', () {
    test('before pickup: shipper → shop → customer', () {
      expect(DeliveryRouteMap.stopsFor(customer: customer, shop: shop, shipper: shipper, viaShop: true),
          [shipper, shop, customer]);
    });

    test('after pickup: shipper → customer', () {
      expect(DeliveryRouteMap.stopsFor(customer: customer, shop: shop, shipper: shipper, viaShop: false),
          [shipper, customer]);
    });

    test('no shipper position yet: start at the shop', () {
      expect(DeliveryRouteMap.stopsFor(customer: customer, shop: shop, viaShop: true), [shop, customer]);
      expect(DeliveryRouteMap.stopsFor(customer: customer, shop: shop, viaShop: false), [shop, customer]);
      expect(DeliveryRouteMap.stopsFor(customer: customer, viaShop: false), [customer]);
    });
  });

  group('map', () {
    HttpOverrides? previous;
    setUpAll(() {
      previous = HttpOverrides.current;
      HttpOverrides.global = _OfflineTiles();
    });
    tearDownAll(() => HttpOverrides.global = previous);

    Widget wrap(Widget child) => MaterialApp(
          home: Scaffold(body: Center(child: SizedBox(width: 400, child: child))),
        );

    testWidgets('draws the route, shows distance and time, opens full screen', (tester) async {
      final service = RouteService(
        client: MockClient((_) async => http.Response(valhalla([[shipper, shop], [shop, customer]]), 200)),
      );
      await tester.pumpWidget(wrap(DeliveryRouteMap(
        customer: customer,
        shop: shop,
        shipper: shipper,
        viaShop: true,
        routes: service,
      )));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 50));
      expect(find.text('6,8 km · khoảng 15 phút (xe máy)'), findsOneWidget);
      final line = tester.widget<PolylineLayer>(find.byType(PolylineLayer)).polylines.single;
      expect(line.points.length, 3);
      expect(tester.widget<MarkerLayer>(find.byType(MarkerLayer)).markers.length, 3);

      await tester.tap(find.byTooltip('Phóng to bản đồ'));
      await tester.pumpAndSettle();
      expect(find.text('Đường đi'), findsOneWidget);
      expect(find.byTooltip('Xem toàn bộ đường đi'), findsOneWidget);
      expect(find.text('Quán'), findsOneWidget);
      await tester.tap(find.byTooltip('Xem toàn bộ đường đi'));
      await tester.pump();
    });

    testWidgets('server down → dashed straight line and a clear note', (tester) async {
      final service = RouteService(client: MockClient((_) async => http.Response('down', 502)));
      await tester.pumpWidget(wrap(DeliveryRouteMap(customer: customer, shop: shop, routes: service)));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 50));
      expect(find.text('Chưa lấy được đường đi, đang nối thẳng'), findsOneWidget);
      final line = tester.widget<PolylineLayer>(find.byType(PolylineLayer)).polylines.single;
      expect(line.points, [shop, customer]);
    });

    testWidgets('finished order: pins only, no request', (tester) async {
      final service = RouteService(client: MockClient((_) async => fail('no request expected')));
      await tester.pumpWidget(wrap(DeliveryRouteMap(
        customer: customer,
        shop: shop,
        showRoute: false,
        routes: service,
      )));
      await tester.pump();
      expect(find.byType(PolylineLayer), findsNothing);
      expect(find.textContaining('km'), findsNothing);
      expect(find.byTooltip('Phóng to bản đồ'), findsOneWidget);
    });

    testWidgets('shipper home map shows the shipper and the shop', (tester) async {
      await tester.pumpWidget(wrap(const ShipperPositionMap(shipper: shipper, shop: shop)));
      await tester.pump();
      final markers = tester.widget<MarkerLayer>(find.byType(MarkerLayer)).markers;
      expect(markers.map((m) => m.point), [shop, shipper]);
      expect(find.byIcon(Icons.storefront_rounded), findsOneWidget);
      expect(find.byIcon(Icons.two_wheeler_rounded), findsOneWidget);
      expect(find.byType(PolylineLayer), findsNothing);
      final camera = MapCamera.of(tester.element(find.byType(MarkerLayer)));
      expect(camera.visibleBounds.contains(shop), isTrue);
      expect(camera.visibleBounds.contains(shipper), isTrue);

      // Shipper đi xa (~2 km) → canh lại cho thấy cả hai.
      const far = LatLng(16.0750, 108.2300);
      await tester.pumpWidget(wrap(const ShipperPositionMap(shipper: far, shop: shop)));
      await tester.pump();
      await tester.pump();
      final moved = MapCamera.of(tester.element(find.byType(MarkerLayer)));
      expect(moved.visibleBounds.contains(far), isTrue);
      expect(moved.visibleBounds.contains(shop), isTrue);
    });

    testWidgets('shipper home map without a shop location shows only the shipper', (tester) async {
      await tester.pumpWidget(wrap(const ShipperPositionMap(shipper: shipper)));
      await tester.pump();
      expect(tester.widget<MarkerLayer>(find.byType(MarkerLayer)).markers.single.point, shipper);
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
