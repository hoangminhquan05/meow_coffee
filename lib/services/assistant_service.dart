import 'dart:async';
import 'dart:convert';
import 'dart:math';

import 'package:firebase_auth/firebase_auth.dart';
import 'package:http/http.dart' as http;

import '../config/env_config.dart';

/// Trạng thái một câu trả lời của trợ lý (giống backend).
enum AssistantStatus {
  reply,
  clarify,
  handoff;

  static AssistantStatus parse(Object? v) =>
      values.firstWhere((s) => s.name == v, orElse: () => AssistantStatus.reply);
}

/// Một cặp hỏi–đáp đã lưu trong lịch sử.
class AssistantPair {
  final String id;
  final String user;
  final String assistant;
  final AssistantStatus status;
  final DateTime? createdAt;

  const AssistantPair({
    required this.id,
    required this.user,
    required this.assistant,
    required this.status,
    this.createdAt,
  });

  factory AssistantPair.fromJson(Map<String, dynamic> j) => AssistantPair(
        id: j['id'] as String? ?? '',
        user: j['user'] as String? ?? '',
        assistant: j['assistant'] as String? ?? '',
        status: AssistantStatus.parse(j['status']),
        createdAt: DateTime.tryParse(j['created_at'] as String? ?? ''),
      );
}

/// Câu trả lời cho một lần hỏi.
class AssistantTurn {
  final AssistantStatus status;
  final String text;

  /// id cặp trong lịch sử; null nếu không lưu (AI lỗi / lịch sử vừa bị xóa).
  final String? id;

  const AssistantTurn({required this.status, required this.text, this.id});

  factory AssistantTurn.fromJson(Map<String, dynamic> j) => AssistantTurn(
        status: AssistantStatus.parse(j['status']),
        text: j['text'] as String? ?? '',
        id: j['id'] as String?,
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
  Future<AssistantTurn> send(String message, String requestId);
  Future<AssistantPage> history({String? cursor});
  Future<void> clear();
}

/// Gọi FastAPI trợ lý AI kèm Firebase ID token (uid lấy từ token, không gửi uid).
class AssistantService implements AssistantApi {
  /// Thời gian chờ model đã chốt ở bước 9 (5 s) + 2 s cho mạng / Firestore.
  static const sendTimeout = Duration(seconds: 7);
  static const readTimeout = Duration(seconds: 15);

  final String baseUrl;
  final http.Client _client;
  final Future<String?> Function() _token;

  AssistantService({String? baseUrl, http.Client? client, Future<String?> Function()? token})
      : baseUrl = baseUrl ?? EnvConfig.assistantApi,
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
  Future<AssistantTurn> send(String message, String requestId) async {
    final res = await _call(
      (h) => _client.post(Uri.parse('$baseUrl/assistant/chat'),
          headers: h, body: jsonEncode({'message': message, 'request_id': requestId})),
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
}
