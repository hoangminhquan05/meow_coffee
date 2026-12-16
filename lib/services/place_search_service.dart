import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:latlong2/latlong.dart';

import '../config/env_config.dart';

/// Một gợi ý khi khách gõ tên chỗ / địa chỉ (chưa có tọa độ).
class PlaceSuggestion {
  final String refId;
  final String name;
  final String address;

  const PlaceSuggestion({required this.refId, required this.name, required this.address});

  /// Chữ ghi lên thanh vị trí sau khi chọn: tên chỗ, thêm phường/quận nếu có.
  String get label => address.isEmpty ? name : '$name, ${address.split(',').first.trim()}';
}

/// Chỗ đã chọn: tọa độ + chữ để hiện.
class PlaceResult {
  final LatLng point;
  final String label;

  const PlaceResult(this.point, this.label);
}

class PlaceSearchError implements Exception {
  final String message;
  const PlaceSearchError(this.message);

  @override
  String toString() => message;
}

/// Tìm địa điểm bằng Vietmap Maps API (16/12/2026, khách chọn Vietmap vì dữ liệu Việt Nam tốt,
/// 60.000 lượt miễn phí). Mỗi lời gọi tính 1 lượt:
/// - Autocomplete v4: gợi ý khi gõ (không có tọa độ, chỉ `ref_id`);
/// - Place v4: tọa độ của gợi ý đã chọn (gọi 1 lần khi bấm);
/// - Reverse v4: tên chỗ của một tọa độ (GPS / kéo bản đồ) cho thanh vị trí.
/// Khóa `VIETMAP_API_KEY` trong .env; chưa có khóa → [enabled] = false, app ẩn ô tìm kiếm.
class PlaceSearchService {
  static const base = 'https://maps.vietmap.vn/api';
  static const timeout = Duration(seconds: 8);

  final String apiKey;
  final http.Client _client;

  PlaceSearchService({String? apiKey, http.Client? client})
      : apiKey = apiKey ?? EnvConfig.vietmapApiKey,
        _client = client ?? http.Client();

  static final PlaceSearchService instance = PlaceSearchService();

  bool get enabled => apiKey.isNotEmpty;

  Future<http.Response> _get(String path, Map<String, String> params) async {
    if (!enabled) throw const PlaceSearchError('Chưa cấu hình tìm kiếm địa điểm');
    final uri = Uri.parse('$base/$path').replace(queryParameters: {'apikey': apiKey, ...params});
    final http.Response res;
    try {
      res = await _client.get(uri).timeout(timeout);
    } on TimeoutException {
      throw const PlaceSearchError('Tìm kiếm quá lâu, bạn thử lại nhé');
    } catch (_) {
      // không đưa lỗi gốc ra ngoài: thông điệp có thể chứa URL kèm khóa
      throw const PlaceSearchError('Không kết nối được dịch vụ tìm kiếm');
    }
    if (res.statusCode == 401) throw const PlaceSearchError('Khóa Vietmap không hợp lệ');
    if (res.statusCode == 423) throw const PlaceSearchError('Đã hết lượt tìm kiếm miễn phí');
    if (res.statusCode != 200) throw PlaceSearchError('Tìm kiếm lỗi (${res.statusCode})');
    return res;
  }

  static dynamic _decode(http.Response res) {
    try {
      return jsonDecode(utf8.decode(res.bodyBytes));
    } catch (_) {
      throw const PlaceSearchError('Dữ liệu tìm kiếm không đọc được');
    }
  }

  /// Gợi ý cho [text] (ít nhất 2 ký tự), ưu tiên chỗ gần [focus].
  Future<List<PlaceSuggestion>> autocomplete(String text, {LatLng? focus}) async {
    final q = text.trim();
    if (q.length < 2) return const [];
    final res = await _get('autocomplete/v4', {
      'text': q,
      'display_type': '1', // địa chỉ mới 2 cấp: phường, tỉnh/thành
      if (focus != null) 'focus': '${focus.latitude},${focus.longitude}',
    });
    final data = _decode(res);
    if (data is! List) return const [];
    return [
      for (final e in data)
        if (e is Map && e['ref_id'] is String && (e['ref_id'] as String).isNotEmpty)
          PlaceSuggestion(
            refId: e['ref_id'] as String,
            name: (e['name'] as String?)?.trim().isNotEmpty == true
                ? (e['name'] as String).trim()
                : (e['display'] as String? ?? '').trim(),
            address: (e['address'] as String? ?? '').trim(),
          ),
    ];
  }

  /// Tọa độ của gợi ý đã chọn.
  Future<PlaceResult> place(PlaceSuggestion s) async {
    final data = _decode(await _get('place/v4', {'refid': s.refId}));
    final lat = data is Map ? data['lat'] : null;
    final lng = data is Map ? data['lng'] : null;
    if (lat is! num || lng is! num) throw const PlaceSearchError('Không lấy được tọa độ chỗ này');
    return PlaceResult(LatLng(lat.toDouble(), lng.toDouble()), s.label);
  }

  /// Tên chỗ gần [point] ("197 Trần Phú, Phường Chợ Quán"); lỗi / không có → null.
  Future<String?> reverse(LatLng point) async {
    try {
      final data = _decode(await _get('reverse/v4', {
        'lat': '${point.latitude}',
        'lng': '${point.longitude}',
        'display_type': '1',
      }));
      if (data is! List || data.isEmpty || data.first is! Map) return null;
      final first = data.first as Map;
      final name = (first['name'] as String? ?? '').trim();
      final ward = (first['address'] as String? ?? '').split(',').first.trim();
      final parts = [if (name.isNotEmpty) name, if (ward.isNotEmpty) ward];
      return parts.isEmpty ? null : parts.join(', ');
    } on PlaceSearchError {
      return null;
    }
  }
}
