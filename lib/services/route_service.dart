import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:latlong2/latlong.dart';

/// Đường đi xe máy trên bản đồ của shipper.
///
/// Lấy từ máy chủ Valhalla công cộng của OpenStreetMap (FOSSGIS), chế độ
/// `motor_scooter` (xe tay ga: tránh cao tốc, đi đường xe máy được phép).
/// Không cần đăng ký hay khóa. Máy chủ cộng đồng: khoảng 1 yêu cầu/giây mỗi
/// người, không cam kết luôn chạy → lỗi / quá giờ thì trả null, bản đồ nối
/// thẳng các điểm và shipper vẫn còn nút mở Google Maps.
///
/// Gửi đi chỉ có tọa độ các điểm (shipper, quán, khách), không có tên hay số
/// điện thoại.
class DeliveryRoute {
  /// Các điểm của đường đi, theo thứ tự đi.
  final List<LatLng> points;

  /// Tổng quãng đường (km).
  final double km;

  /// Thời gian đi ước tính.
  final Duration time;

  const DeliveryRoute({required this.points, required this.km, required this.time});

  /// "6,8 km · khoảng 15 phút"
  String get summary {
    final minutes = (time.inSeconds / 60).ceil().clamp(1, 24 * 60);
    final distance = km < 1
        ? '${(km * 1000).round()} m'
        : '${km.toStringAsFixed(1).replaceAll('.', ',')} km';
    return '$distance · khoảng $minutes phút';
  }
}

class RouteService {
  static final Uri valhalla = Uri.parse('https://valhalla1.openstreetmap.de/route');

  /// Dùng chung cho cả app (bộ nhớ đệm chung).
  static final RouteService instance = RouteService();

  final http.Client _client;
  final Uri _endpoint;
  /// Chờ máy chủ tối đa bấy lâu rồi nối thẳng.
  final Duration timeout;

  /// Đường đã tìm, theo các điểm làm tròn khoảng 100 m: shipper gửi vị trí
  /// 30 giây một lần, đứng gần chỗ cũ thì không hỏi lại máy chủ.
  final Map<String, DeliveryRoute> _cache = {};
  final Map<String, Future<DeliveryRoute?>> _inflight = {};
  static const _cacheSize = 30;

  RouteService({http.Client? client, Uri? endpoint, this.timeout = const Duration(seconds: 10)})
      : _client = client ?? http.Client(),
        _endpoint = endpoint ?? valhalla;

  static String keyOf(List<LatLng> stops) =>
      stops.map((p) => '${p.latitude.toStringAsFixed(3)},${p.longitude.toStringAsFixed(3)}').join(';');

  /// Đường đã có trong bộ nhớ đệm (không gọi mạng).
  DeliveryRoute? cached(List<LatLng> stops) => stops.length < 2 ? null : _cache[keyOf(stops)];

  /// Đường xe máy đi qua [stops] theo thứ tự (≥ 2 điểm). null = không tìm được.
  Future<DeliveryRoute?> route(List<LatLng> stops) {
    if (stops.length < 2) return Future.value(null);
    final key = keyOf(stops);
    final hit = _cache[key];
    if (hit != null) return Future.value(hit);
    return _inflight[key] ??= _fetch(stops).then((r) {
      _inflight.remove(key);
      if (r != null) {
        if (_cache.length >= _cacheSize) _cache.remove(_cache.keys.first);
        _cache[key] = r;
      }
      return r;
    });
  }

  Future<DeliveryRoute?> _fetch(List<LatLng> stops) async {
    try {
      final res = await _client
          .post(
            _endpoint,
            headers: {'Content-Type': 'application/json'},
            body: jsonEncode({
              'locations': [
                for (final p in stops) {'lat': p.latitude, 'lon': p.longitude},
              ],
              'costing': 'motor_scooter',
              'units': 'kilometers',
              'directions_type': 'none', // chỉ cần đường vẽ, không cần chỉ dẫn từng ngã rẽ
            }),
          )
          .timeout(timeout);
      if (res.statusCode != 200) return null;
      return parseValhalla(utf8.decode(res.bodyBytes));
    } catch (_) {
      return null; // mất mạng, quá giờ, máy chủ lỗi → bản đồ nối thẳng
    }
  }
}

/// Đọc trả lời `/route` của Valhalla. null = không có đường.
DeliveryRoute? parseValhalla(String body) {
  try {
    final trip = (jsonDecode(body) as Map<String, dynamic>)['trip'] as Map<String, dynamic>?;
    if (trip == null || trip['status'] != 0) return null;
    final points = <LatLng>[];
    for (final leg in (trip['legs'] as List? ?? const [])) {
      final shape = (leg as Map<String, dynamic>)['shape'];
      if (shape is! String) return null;
      final part = decodePolyline6(shape);
      // Điểm cuối chặng trước trùng điểm đầu chặng sau.
      points.addAll(points.isNotEmpty && part.isNotEmpty && part.first == points.last ? part.skip(1) : part);
    }
    final summary = trip['summary'] as Map<String, dynamic>? ?? const {};
    final km = (summary['length'] as num?)?.toDouble();
    final seconds = (summary['time'] as num?)?.toDouble();
    if (points.length < 2 || km == null || seconds == null) return null;
    return DeliveryRoute(points: points, km: km, time: Duration(seconds: seconds.round()));
  } catch (_) {
    return null;
  }
}

/// Giải mã "encoded polyline" độ chính xác 6 chữ số (định dạng `shape` của Valhalla).
///
/// Chỉ dùng cộng / nhân / chia nguyên, không dùng `~` hay `<<`: trên web các
/// phép toán bit của Dart trả số không âm 32 bit, đoạn đường đi về phía nam /
/// tây (độ lệch âm) thành tọa độ ở tận đâu đâu và bản đồ thu nhỏ ra cả thế giới.
List<LatLng> decodePolyline6(String encoded) {
  final out = <LatLng>[];
  var index = 0, lat = 0, lng = 0;
  int next() {
    var result = 0, factor = 1, b = 0;
    do {
      b = encoded.codeUnitAt(index++) - 63;
      result += (b % 32) * factor;
      factor *= 32;
    } while (b >= 32);
    return result.isOdd ? -((result + 1) ~/ 2) : result ~/ 2;
  }

  while (index < encoded.length) {
    lat += next();
    lng += next();
    out.add(LatLng(lat / 1e6, lng / 1e6));
  }
  return out;
}
