import 'package:flutter/foundation.dart';

import '../services/assistant_service.dart';

/// Một bong bóng trong màn trợ lý.
class AssistantMessage {
  final bool fromUser;
  final String text;
  final AssistantStatus status;

  /// Tin của khách: mã chống trùng để "Thử lại" gửi đúng mã cũ (backend không lưu 2 lần).
  final String? requestId;

  /// Tin của khách gửi lỗi → hiện "Gửi lại".
  final String? error;

  const AssistantMessage({
    required this.fromUser,
    required this.text,
    this.status = AssistantStatus.reply,
    this.requestId,
    this.error,
  });

  AssistantMessage copyWith({String? error, bool clearError = false}) => AssistantMessage(
        fromUser: fromUser,
        text: text,
        status: status,
        requestId: requestId,
        error: clearError ? null : (error ?? this.error),
      );
}

/// Trạng thái màn "Hỏi trợ lý AI" của MỘT tài khoản (tạo mới khi đổi tài khoản).
class AssistantController extends ChangeNotifier {
  final AssistantApi api;
  final String uid;

  AssistantController(this.api, {required this.uid});

  /// Cũ → mới (tin đầu danh sách là tin cũ nhất).
  final List<AssistantMessage> messages = [];
  bool loading = false; // đang tải trang lịch sử đầu
  bool loadingMore = false;
  bool sending = false;
  bool clearing = false;
  String? loadError;
  String? _cursor;
  bool _loaded = false;

  /// Tăng mỗi lần xóa lịch sử → bỏ qua phản hồi của request gửi trước lúc xóa.
  int _generation = 0;
  bool _disposed = false;

  bool get hasMore => _cursor != null;
  bool get isEmpty => _loaded && messages.isEmpty && loadError == null;

  void _notify() {
    if (!_disposed) notifyListeners();
  }

  static List<AssistantMessage> _fromPairs(List<AssistantPair> newestFirst) => [
        for (final p in newestFirst.reversed) ...[
          AssistantMessage(fromUser: true, text: p.user),
          AssistantMessage(fromUser: false, text: p.assistant, status: p.status),
        ],
      ];

  Future<void> loadInitial() async {
    if (loading) return;
    final gen = _generation;
    loading = true;
    loadError = null;
    _notify();
    try {
      final page = await api.history();
      if (gen != _generation || _disposed) return;
      messages.insertAll(0, _fromPairs(page.items));
      _cursor = page.nextCursor;
      _loaded = true;
    } catch (e) {
      if (gen == _generation) loadError = e.toString();
    } finally {
      if (gen == _generation) loading = false;
      _notify();
    }
  }

  /// Cuộn lên đầu → tải trang cũ hơn.
  Future<void> loadMore() async {
    final cursor = _cursor;
    if (cursor == null || loadingMore || loading) return;
    final gen = _generation;
    loadingMore = true;
    _notify();
    try {
      final page = await api.history(cursor: cursor);
      if (gen != _generation || _disposed) return;
      messages.insertAll(0, _fromPairs(page.items));
      _cursor = page.nextCursor;
    } catch (_) {
      // giữ nguyên con trỏ: lần cuộn sau thử lại
    } finally {
      if (gen == _generation) loadingMore = false;
      _notify();
    }
  }

  Future<void> send(String text) async {
    final message = text.trim();
    if (message.isEmpty || sending) return;
    final mine = AssistantMessage(fromUser: true, text: message, requestId: newRequestId());
    messages.add(mine);
    await _deliver(mine);
  }

  /// Gửi lại tin lỗi với cùng request_id.
  Future<void> retry(AssistantMessage failed) async {
    final i = messages.indexOf(failed);
    if (i < 0 || sending) return;
    final again = failed.copyWith(clearError: true);
    messages[i] = again;
    await _deliver(again);
  }

  Future<void> _deliver(AssistantMessage mine) async {
    final gen = _generation;
    sending = true;
    _notify();
    try {
      final turn = await api.send(mine.text, mine.requestId!);
      if (gen != _generation || _disposed) return; // lịch sử đã bị xóa trong lúc chờ
      messages.add(AssistantMessage(fromUser: false, text: turn.text, status: turn.status));
    } catch (e) {
      if (gen != _generation || _disposed) return;
      final i = messages.indexOf(mine);
      if (i >= 0) messages[i] = mine.copyWith(error: e.toString());
    } finally {
      if (gen == _generation) sending = false;
      _notify();
    }
  }

  /// Xóa toàn bộ lịch sử trên server rồi trên màn hình. Trả về lỗi (nếu có).
  Future<String?> clearHistory() async {
    if (clearing) return null;
    clearing = true;
    _notify();
    try {
      await api.clear();
      _generation++;
      messages.clear();
      _cursor = null;
      sending = false;
      loading = false;
      loadingMore = false;
      loadError = null;
      _loaded = true;
      return null;
    } catch (e) {
      return e.toString();
    } finally {
      clearing = false;
      _notify();
    }
  }

  @override
  void dispose() {
    _disposed = true;
    super.dispose();
  }
}
