import 'dart:async';
import 'dart:io';

import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:latlong2/latlong.dart';
import 'package:meow_coffee/widgets/map_location_picker.dart';

/// 1x1 transparent PNG so OSM tile requests succeed offline in widget tests.
const List<int> _transparentPng = <int>[
  0x89,
  0x50,
  0x4E,
  0x47,
  0x0D,
  0x0A,
  0x1A,
  0x0A,
  0x00,
  0x00,
  0x00,
  0x0D,
  0x49,
  0x48,
  0x44,
  0x52,
  0x00,
  0x00,
  0x00,
  0x01,
  0x00,
  0x00,
  0x00,
  0x01,
  0x08,
  0x06,
  0x00,
  0x00,
  0x00,
  0x1F,
  0x15,
  0xC4,
  0x89,
  0x00,
  0x00,
  0x00,
  0x0A,
  0x49,
  0x44,
  0x41,
  0x54,
  0x78,
  0x9C,
  0x63,
  0x00,
  0x01,
  0x00,
  0x00,
  0x05,
  0x00,
  0x01,
  0x0D,
  0x0A,
  0x2D,
  0xB4,
  0x00,
  0x00,
  0x00,
  0x00,
  0x49,
  0x45,
  0x4E,
  0x44,
  0xAE,
  0x42,
  0x60,
  0x82,
];

class _OfflineTileHttpOverrides extends HttpOverrides {
  @override
  HttpClient createHttpClient(SecurityContext? context) => _FakeHttpClient();
}

class _FakeHttpClient implements HttpClient {
  @override
  bool autoUncompress = true;

  @override
  Future<HttpClientRequest> getUrl(Uri url) async => _FakeHttpClientRequest();

  @override
  Future<HttpClientRequest> openUrl(String method, Uri url) async =>
      _FakeHttpClientRequest();

  @override
  void close({bool force = false}) {}

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _FakeHttpClientRequest implements HttpClientRequest {
  @override
  final HttpHeaders headers = _FakeHttpHeaders();

  @override
  Future<HttpClientResponse> close() async => _FakeHttpClientResponse();

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _FakeHttpHeaders implements HttpHeaders {
  @override
  void add(String name, Object value, {bool preserveHeaderCase = false}) {}

  @override
  void set(String name, Object value, {bool preserveHeaderCase = false}) {}

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _FakeHttpClientResponse extends Stream<List<int>>
    implements HttpClientResponse {
  @override
  int get statusCode => HttpStatus.ok;

  @override
  int get contentLength => _transparentPng.length;

  @override
  HttpClientResponseCompressionState get compressionState =>
      HttpClientResponseCompressionState.notCompressed;

  @override
  StreamSubscription<List<int>> listen(
    void Function(List<int> event)? onData, {
    Function? onError,
    void Function()? onDone,
    bool? cancelOnError,
  }) {
    return Stream<List<int>>.value(_transparentPng).listen(
      onData,
      onError: onError,
      onDone: onDone,
      cancelOnError: cancelOnError,
    );
  }

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

Widget _wrapMap({
  required LatLng location,
  bool interactive = false,
  double height = 180,
}) {
  return MaterialApp(
    home: Scaffold(
      body: Center(
        child: SizedBox(
          width: 500,
          child: MapPreview(
            location: location,
            height: height,
            interactive: interactive,
          ),
        ),
      ),
    ),
  );
}

MapCamera _cameraOf(WidgetTester tester) {
  final ctx = tester.element(find.byType(MarkerLayer));
  return MapCamera.of(ctx);
}

LatLng _markerPointOf(WidgetTester tester) {
  final layer = tester.widget<MarkerLayer>(find.byType(MarkerLayer));
  return layer.markers.single.point;
}

Future<void> _scrollWheelZoomIn(WidgetTester tester) async {
  final center = tester.getCenter(find.byType(FlutterMap));
  final pointer = TestPointer(1, PointerDeviceKind.mouse);
  tester.binding.handlePointerEvent(pointer.hover(center));
  await tester.pump();
  tester.binding.handlePointerEvent(pointer.scroll(const Offset(0, -120)));
  await tester.pump(const Duration(milliseconds: 50));
}

Future<void> _unmount(WidgetTester tester) async {
  await tester.pumpWidget(const SizedBox.shrink());
  await tester.pump(const Duration(milliseconds: 50));
}

void main() {
  HttpOverrides? previousOverrides;

  setUpAll(() {
    previousOverrides = HttpOverrides.current;
    HttpOverrides.global = _OfflineTileHttpOverrides();
  });

  tearDownAll(() {
    HttpOverrides.global = previousOverrides;
  });

  const locA = LatLng(16.0544, 108.2022);
  const locB = LatLng(16.0680, 108.2210);

  testWidgets(
    'default MapPreview is static and recenters when location changes',
    (tester) async {
      await tester.pumpWidget(_wrapMap(location: locA));
      await tester.pump(const Duration(milliseconds: 50));

      final map = tester.widget<FlutterMap>(find.byType(FlutterMap));
      expect(map.options.interactionOptions.flags, InteractiveFlag.none);
      expect(_cameraOf(tester).center, locA);
      expect(_cameraOf(tester).zoom, 16);
      expect(_markerPointOf(tester), locA);

      await _scrollWheelZoomIn(tester);
      await tester.drag(find.byType(FlutterMap), const Offset(80, 60));
      await tester.pump(const Duration(milliseconds: 50));

      expect(_cameraOf(tester).center, locA);
      expect(_cameraOf(tester).zoom, 16);

      // Static preview keeps ValueKey(location) so a new location recenters it.
      await tester.pumpWidget(_wrapMap(location: locB));
      await tester.pump(const Duration(milliseconds: 50));

      expect(_cameraOf(tester).center, locB);
      expect(_markerPointOf(tester), locB);
      expect(tester.takeException(), isNull);

      await _unmount(tester);
    },
  );

  testWidgets(
    'interactive MapPreview supports zoom/drag and preserves viewport on location updates',
    (tester) async {
      await tester.pumpWidget(_wrapMap(location: locA, interactive: true));
      await tester.pump(const Duration(milliseconds: 50));

      final map = tester.widget<FlutterMap>(find.byType(FlutterMap));
      final flags = map.options.interactionOptions.flags;
      expect(flags, InteractiveFlag.all);
      expect(InteractiveFlag.hasFlag(flags, InteractiveFlag.drag), isTrue);
      expect(InteractiveFlag.hasFlag(flags, InteractiveFlag.pinchZoom), isTrue);
      expect(InteractiveFlag.hasFlag(flags, InteractiveFlag.pinchMove), isTrue);
      expect(
        InteractiveFlag.hasFlag(flags, InteractiveFlag.doubleTapZoom),
        isTrue,
      );
      expect(
        InteractiveFlag.hasFlag(flags, InteractiveFlag.scrollWheelZoom),
        isTrue,
      );

      final initialZoom = _cameraOf(tester).zoom;
      final initialCenter = _cameraOf(tester).center;

      await _scrollWheelZoomIn(tester);
      final zoomedLevel = _cameraOf(tester).zoom;
      expect(zoomedLevel, greaterThan(initialZoom));

      await tester.drag(find.byType(FlutterMap), const Offset(80, 60));
      await tester.pump(const Duration(milliseconds: 50));
      final pannedCenter = _cameraOf(tester).center;
      expect(pannedCenter, isNot(equals(initialCenter)));

      // Simulate 30s GPS update on shipper home: marker moves, viewport stays.
      await tester.pumpWidget(_wrapMap(location: locB, interactive: true));
      await tester.pump(const Duration(milliseconds: 50));

      expect(_markerPointOf(tester), locB);
      expect(_cameraOf(tester).zoom, zoomedLevel);
      expect(_cameraOf(tester).center, pannedCenter);
      expect(tester.takeException(), isNull);

      await _unmount(tester);
    },
  );
}
