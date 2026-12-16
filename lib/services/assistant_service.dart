import 'dart:async';
import 'dart:convert';
import 'dart:math';

import 'package:firebase_auth/firebase_auth.dart';
import 'package:http/http.dart' as http;

import '../config/env_config.dart';

/// Trạng thái một câu trả lời của trợ lý (giống backend).
enum AssistantStatus {
  reply('reply'),
  clarify('clarify'),
  handoff('handoff'),

  /// Gợi ý món: câu trả lời + 2 tab thẻ món (giai đoạn 2).
  recommend('recommend'),

  /// Hỏi vị trí để xem thời tiết trước khi gợi ý (không lưu vào lịch sử).
  askLocation('ask_location');

  const AssistantStatus(this.value);
  final String value;

  static AssistantStatus parse(Object? v) =>
      values.firstWhere((s) => s.value == v, orElse: () => AssistantStatus.reply);
}

/// Tab mở sẵn của khối gợi ý.
enum RecommendTab {
  personal,
  popular;

  static RecommendTab parse(Object? v) =>
      v == 'personal' ? RecommendTab.personal : RecommendTab.popular;
}

/// Một thẻ món trong câu gợi ý. Giá = size rẻ nhất hợp điều kiện khách nói.
class RecommendItem {
  final String productId;
  final String name;

  /// "S" | "M" | "L" | "default" (món 1 cỡ → không hiện size).
  final String size;
  final int price;
  final String imageUrl;
  final String reason;

  const RecommendItem({
    required this.productId,
    required this.name,
    required this.size,
    required this.price,
    this.imageUrl = '',
    this.reason = '',
  });

  factory RecommendItem.fromJson(Map<String, dynamic> j) => RecommendItem(
        productId: j['product_id'] as String? ?? '',
        name: j['name'] as String? ?? '',
        size: j['size'] as String? ?? '',
        price: (j['price'] as num?)?.toInt() ?? 0,
        imageUrl: j['image_url'] as String? ?? '',
        reason: j['reason'] as String? ?? '',
      );
}

/// 2 tab của câu gợi ý: "Dành cho bạn" (rỗng → ẩn) và "Bán chạy". Mỗi tab ≤ 5 món, không trùng.
class RecommendTabs {
  final List<RecommendItem> personal;
  final List<RecommendItem> popular;
  final RecommendTab defaultTab;

  /// Yếu tố backend thật sự đã dùng cho các thẻ "Dành cho bạn" (`based_on`).
  final bool usedWeather;
  final bool usedPurchases;

  const RecommendTabs({
    this.personal = const [],
    this.popular = const [],
    this.defaultTab = RecommendTab.popular,
    this.usedWeather = false,
    this.usedPurchases = false,
  });

  bool get isEmpty => personal.isEmpty && popular.isEmpty;

  /// Dòng chú thích dưới tab "Dành cho bạn"; null = không dùng yếu tố nào → không hiện.
  String? get note {
    if (personal.isEmpty) return null;
    final used = [if (usedWeather) 'thời tiết', if (usedPurchases) 'các món bạn từng mua'];
    return used.isEmpty ? null : 'Gợi ý dựa trên ${used.join(' và ')}';
  }

  /// `tabs` + `default_tab` + `based_on` trong JSON của backend; không có tabs → null.
  /// Lượt cũ (hoặc backend cũ) không có `based_on` → không biết đã dùng gì → không có chú thích.
  static RecommendTabs? fromJson(Object? tabs, Object? defaultTab, [Object? basedOn]) {
    if (tabs is! Map) return null;
    List<RecommendItem> list(Object? v) => [
          for (final e in v is List ? v : const [])
            if (e is Map<String, dynamic>) RecommendItem.fromJson(e),
        ];
    final used = basedOn is List ? basedOn : const [];
    final t = RecommendTabs(
      personal: list(tabs['personal']),
      popular: list(tabs['popular']),
      defaultTab: RecommendTab.parse(defaultTab),
      usedWeather: used.contains('weather'),
      usedPurchases: used.contains('purchases'),
    );
    return t.isEmpty ? null : t;
  }
}

/// Vị trí khách gửi kèm câu gợi ý (chỉ để xem thời tiết; backend không lưu).
class AssistantLocation {
  final double lat;
  final double lng;

  /// Tên chỗ cho thanh vị trí ("Cầu Rồng, Phường Hải Châu"); không gửi lên backend.
  final String? label;

  /// true = lấy từ GPS ("Dùng vị trí hiện tại"), false = khách tự ghim / tìm trên bản đồ.
  final bool fromGps;

  const AssistantLocation(this.lat, this.lng, {this.label, this.fromGps = false});

  AssistantLocation withLabel(String? label) =>
      AssistantLocation(lat, lng, label: label, fromGps: fromGps);

  Map<String, dynamic> toJson() => {'lat': lat, 'lng': lng};
}

/// Thời tiết chỗ khách đang chọn (POST /assistant/weather), hiện trên thanh vị trí.
class AssistantWeather {
  final double tempC;
  final bool rainy;
  final String? description;

  const AssistantWeather({required this.tempC, this.rainy = false, this.description});

  factory AssistantWeather.fromJson(Map<String, dynamic> j) => AssistantWeather(
        tempC: (j['temp_c'] as num).toDouble(),
        rainy: j['rainy'] == true,
        description: (j['description'] as String?)?.trim().isEmpty == true
            ? null
            : (j['description'] as String?)?.trim(),
      );

  /// "24°C, mưa nhẹ"
  String get text => description == null ? '${tempC.round()}°C' : '${tempC.round()}°C, $description';
}

/// Một cặp hỏi–đáp đã lưu trong lịch sử.
class AssistantPair {
  final String id;
  final String user;
  final String assistant;
  final AssistantStatus status;
  final DateTime? createdAt;

  /// Thẻ món nếu đây là lượt gợi ý.
  final RecommendTabs? tabs;

  const AssistantPair({
    required this.id,
    required this.user,
    required this.assistant,
    required this.status,
    this.createdAt,
    this.tabs,
  });

  factory AssistantPair.fromJson(Map<String, dynamic> j) => AssistantPair(
        id: j['id'] as String? ?? '',
        user: j['user'] as String? ?? '',
        assistant: j['assistant'] as String? ?? '',
        status: AssistantStatus.parse(j['status']),
        createdAt: DateTime.tryParse(j['created_at'] as String? ?? ''),
        tabs: RecommendTabs.fromJson(j['tabs'], j['default_tab'], j['based_on']),
      );
}

/// Câu trả lời cho một lần hỏi.
class AssistantTurn {
  final AssistantStatus status;
  final String text;

  /// id cặp trong lịch sử; null nếu không lưu (AI lỗi / lịch sử vừa bị xóa / hỏi vị trí).
  final String? id;

  /// Chỉ khi [status] = recommend.
  final RecommendTabs? tabs;

  /// Chỉ khi [status] = askLocation: gửi lại câu hỏi kèm mã này + vị trí / bỏ qua.
  final String? pendingId;

  /// Giờ trả lời theo máy chủ (UTC); null nếu backend không gửi.
  final DateTime? createdAt;

  const AssistantTurn({
    required this.status,
    required this.text,
    this.id,
    this.tabs,
    this.pendingId,
    this.createdAt,
  });

  factory AssistantTurn.fromJson(Map<String, dynamic> j) => AssistantTurn(
        status: AssistantStatus.parse(j['status']),
        text: j['text'] as String? ?? '',
        id: j['id'] as String?,
        tabs: RecommendTabs.fromJson(j['tabs'], j['default_tab'], j['based_on']),
        pendingId: j['pending_id'] as String?,
        createdAt: DateTime.tryParse(j['created_at'] as String? ?? ''),
      );
}

/// Một trang lịch sử, mới → cũ.
class AssistantPage {
  final List<AssistantPair> items;
  final String? nextCursor;

  const AssistantPage(this.items, this.nextCursor);
}

class AssistantError implements Exception {
  final String message;
  const AssistantError(this.message);
  @override
  String toString() => message;
}

/// Mã chống gửi trùng: 32 ký tự hex ngẫu nhiên (backend nhận [A-Za-z0-9_-]{8,64}).
String newRequestId() {
  final r = Random.secure();
  return List.generate(16, (_) => r.nextInt(256).toRadixString(16).padLeft(2, '0')).join();
}

/// Phần giao tiếp với backend, tách ra để test bằng bản giả.
abstract class AssistantApi {
  /// [pendingId]: trả lời câu hỏi vị trí; [location] / [locationSkipped]: vị trí trong phiên chat.
  Future<AssistantTurn> send(
    String message,
    String requestId, {
    String? pendingId,
    AssistantLocation? location,
    bool locationSkipped = false,
  });
  Future<AssistantPage> history({String? cursor});
  Future<void> clear();

  /// Thời tiết tại [at]; thời tiết tắt / lỗi → null (thanh vị trí chỉ không ghi nhiệt độ).
  Future<AssistantWeather?> weather(AssistantLocation at);
}

/// Gọi FastAPI trợ lý AI kèm Firebase ID token (uid lấy từ token, không gửi uid).
class AssistantService implements AssistantApi {
  /// Lịch sử / xóa lịch sử không gọi model → giữ cố định.
  static const readTimeout = Duration(seconds: 15);

  final String baseUrl;

  /// Chờ một câu trả lời: ASSISTANT_TIMEOUT_SECONDS trong .env (mặc định 7 s = model Kaggle 5 s
  /// + 2 s mạng). Model local chạy CPU cần lâu hơn — xem EnvConfig.assistantTimeout.
  final Duration sendTimeout;
  final http.Client _client;
  final Future<String?> Function() _token;

  AssistantService(
      {String? baseUrl,
      http.Client? client,
      Future<String?> Function()? token,
      Duration? sendTimeout})
      : baseUrl = baseUrl ?? EnvConfig.assistantApi,
        sendTimeout = sendTimeout ?? EnvConfig.assistantTimeout,
        _client = client ?? http.Client(),
        _token = token ?? (() async => FirebaseAuth.instance.currentUser?.getIdToken());

  Future<Map<String, String>> _headers() async {
    if (baseUrl.isEmpty) throw const AssistantError('Chưa cấu hình ASSISTANT_API');
    final token = await _token();
    if (token == null) throw const AssistantError('Bạn chưa đăng nhập');
    return {'authorization': 'Bearer $token', 'content-type': 'application/json'};
  }

  Future<http.Response> _call(Future<http.Response> Function(Map<String, String>) go,
      Duration timeout) async {
    final headers = await _headers();
    final http.Response res;
    try {
      res = await go(headers).timeout(timeout);
    } on TimeoutException {
      throw const AssistantError('Trợ lý trả lời quá lâu, bạn thử lại nhé.');
    } catch (_) {
      throw const AssistantError('Không kết nối được trợ lý AI. Kiểm tra mạng rồi thử lại.');
    }
    if (res.statusCode == 401) {
      throw const AssistantError('Phiên đăng nhập hết hạn, bạn đăng nhập lại nhé.');
    }
    if (res.statusCode == 503) {
      throw const AssistantError('Trợ lý đang khởi động, thử lại sau vài giây.');
    }
    if (res.statusCode >= 300) {
      throw AssistantError('Trợ lý gặp lỗi (${res.statusCode}), bạn thử lại nhé.');
    }
    return res;
  }

  Map<String, dynamic> _json(http.Response res) =>
      jsonDecode(utf8.decode(res.bodyBytes)) as Map<String, dynamic>;

  @override
  Future<AssistantTurn> send(
    String message,
    String requestId, {
    String? pendingId,
    AssistantLocation? location,
    bool locationSkipped = false,
  }) async {
    final body = {
      'message': message,
      'request_id': requestId,
      'pending_id': ?pendingId,
      'location': ?location?.toJson(),
      if (location == null && locationSkipped) 'location_skipped': true,
    };
    final res = await _call(
      (h) => _client.post(Uri.parse('$baseUrl/assistant/chat'), headers: h, body: jsonEncode(body)),
      sendTimeout,
    );
    return AssistantTurn.fromJson(_json(res));
  }

  @override
  Future<AssistantPage> history({String? cursor}) async {
    final uri = Uri.parse('$baseUrl/assistant/history')
        .replace(queryParameters: {'limit': '20', 'cursor': ?cursor});
    final res = await _call((h) => _client.get(uri, headers: h), readTimeout);
    final j = _json(res);
    final items = (j['items'] as List? ?? const [])
        .map((e) => AssistantPair.fromJson(e as Map<String, dynamic>))
        .toList();
    return AssistantPage(items, j['next_cursor'] as String?);
  }

  @override
  Future<void> clear() async {
    await _call((h) => _client.delete(Uri.parse('$baseUrl/assistant/history'), headers: h),
        readTimeout);
  }

  @override
  Future<AssistantWeather?> weather(AssistantLocation at) async {
    try {
      final res = await _call(
        (h) => _client.post(Uri.parse('$baseUrl/assistant/weather'),
            headers: h, body: jsonEncode(at.toJson())),
        readTimeout,
      );
      return AssistantWeather.fromJson(_json(res));
    } catch (_) {
      return null; // 404 thời tiết tắt / 503 chưa đọc được / mạng lỗi
    }
  }
}
