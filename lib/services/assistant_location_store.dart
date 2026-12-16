import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'assistant_service.dart';

/// Vị trí xem thời tiết khách đã chọn ở màn trợ lý, nhớ theo tài khoản (16/12/2026): thoát màn
/// hoặc tắt app mở lại vẫn còn; đăng xuất thì xóa. Chỉ lưu trên máy này, không gửi đi đâu.
///
/// Nhiệt độ thì chỉ nhớ trong lúc app đang chạy (vào lại màn trong 10 phút không phải đọc lại);
/// mở app lại thì đọc nhiệt độ mới.
abstract class AssistantLocationStore {
  /// Bản dùng trong app; test thay bằng [MemoryLocationStore].
  static AssistantLocationStore instance = PrefsLocationStore();

  final Map<String, ({AssistantLocation at, AssistantWeather weather, DateTime readAt})> _weather = {};

  Future<AssistantLocation?> load(String uid);

  Future<void> save(String uid, AssistantLocation value);

  /// Xóa của mọi tài khoản trên máy (đăng xuất).
  Future<void> clearAll() async => _weather.clear();

  /// Nhiệt độ đã đọc cho đúng chỗ [at] (khác chỗ → null).
  ({AssistantWeather weather, DateTime readAt})? weatherFor(String uid, AssistantLocation at) {
    final w = _weather[uid];
    if (w == null || w.at.lat != at.lat || w.at.lng != at.lng) return null;
    return (weather: w.weather, readAt: w.readAt);
  }

  void rememberWeather(String uid, AssistantLocation at, AssistantWeather weather, DateTime readAt) =>
      _weather[uid] = (at: at, weather: weather, readAt: readAt);
}

/// Lưu bằng shared_preferences (iPhone/Android: bộ nhớ của app; web: localStorage).
/// Lỗi đọc / ghi thì bỏ qua: không nhớ được chỉ là lần sau phải chọn lại.
class PrefsLocationStore extends AssistantLocationStore {
  static const _prefix = 'assistant_location_v1_';

  @override
  Future<AssistantLocation?> load(String uid) async {
    try {
      final raw = (await SharedPreferences.getInstance()).getString('$_prefix$uid');
      return raw == null ? null : _decode(raw);
    } catch (e) {
      debugPrint('AssistantLocationStore.load: ${e.runtimeType}');
      return null;
    }
  }

  @override
  Future<void> save(String uid, AssistantLocation value) async {
    try {
      await (await SharedPreferences.getInstance()).setString('$_prefix$uid', _encode(value));
    } catch (e) {
      debugPrint('AssistantLocationStore.save: ${e.runtimeType}');
    }
  }

  @override
  Future<void> clearAll() async {
    await super.clearAll();
    try {
      final prefs = await SharedPreferences.getInstance();
      for (final key in prefs.getKeys().where((k) => k.startsWith(_prefix)).toList()) {
        await prefs.remove(key);
      }
    } catch (e) {
      debugPrint('AssistantLocationStore.clearAll: ${e.runtimeType}');
    }
  }
}

/// Bản trong bộ nhớ cho test.
class MemoryLocationStore extends AssistantLocationStore {
  final Map<String, String> saved = {};

  @override
  Future<AssistantLocation?> load(String uid) async {
    final raw = saved[uid];
    return raw == null ? null : _decode(raw);
  }

  @override
  Future<void> save(String uid, AssistantLocation value) async => saved[uid] = _encode(value);

  @override
  Future<void> clearAll() async {
    await super.clearAll();
    saved.clear();
  }
}

String _encode(AssistantLocation v) => jsonEncode({
      'lat': v.lat,
      'lng': v.lng,
      if (v.label != null) 'label': v.label,
      'gps': v.fromGps,
    });

AssistantLocation? _decode(String raw) {
  try {
    final j = jsonDecode(raw) as Map<String, dynamic>;
    final lat = (j['lat'] as num).toDouble();
    final lng = (j['lng'] as num).toDouble();
    if (lat < -90 || lat > 90 || lng < -180 || lng > 180) return null;
    return AssistantLocation(lat, lng, label: j['label'] as String?, fromGps: j['gps'] == true);
  } catch (_) {
    return null; // dữ liệu hỏng → coi như chưa chọn
  }
}
