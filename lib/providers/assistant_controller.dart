import 'package:flutter/foundation.dart';

import '../services/assistant_service.dart';
import '../widgets/map_location_picker.dart' show LocationError, getCurrentPosition;

/// Lấy vị trí hiện tại (GPS); lỗi / từ chối quyền → ném [LocationError]. Test thay bằng bản giả.
typedef Locate = Future<AssistantLocation> Function();

Future<AssistantLocation> _gps() async {
  final pos = await getCurrentPosition();
  return AssistantLocation(pos.latitude, pos.longitude);
}

/// Một bong bóng trong màn trợ lý.
class AssistantMessage {
  final bool fromUser;
  final String text;
  final AssistantStatus status;

  /// Tin của khách: mã chống trùng để "Thử lại" gửi đúng mã cũ (backend không lưu 2 lần).
  final String? requestId;

  /// Tin của khách gửi lỗi → hiện "Gửi lại".
  final String? error;

  /// Tin của khách: gửi lại sau câu hỏi vị trí (backend dùng ý định đã đọc, không gọi model lần 2).
  /// Tin trợ lý `askLocation`: mã để trả lời.
  final String? pendingId;

  /// Tin trợ lý `recommend`: thẻ món 2 tab.
  final RecommendTabs? tabs;

  /// Hiện dòng chú thích "Gợi ý dựa trên…" (lần đầu trong phiên, dưới tab "Dành cho bạn").
  final bool showNote;

  /// Giờ máy của tin (hiện HH:mm + nhãn ngày); null = không biết → không hiện.
  final DateTime? at;

  const AssistantMessage({
    required this.fromUser,
    required this.text,
    this.status = AssistantStatus.reply,
    this.requestId,
    this.error,
    this.pendingId,
    this.tabs,
    this.showNote = false,
    this.at,
  });

  AssistantMessage copyWith({
    String? error,
    bool clearError = false,
    String? requestId,
    String? pendingId,
  }) =>
      AssistantMessage(
        fromUser: fromUser,
        text: text,
        status: status,
        requestId: requestId ?? this.requestId,
        error: clearError ? null : (error ?? this.error),
        pendingId: pendingId ?? this.pendingId,
        tabs: tabs,
        showNote: showNote,
        at: at,
      );
}

/// Trạng thái màn "Hỏi trợ lý AI" của MỘT tài khoản (tạo mới khi đổi tài khoản).
class AssistantController extends ChangeNotifier {
  final AssistantApi api;
  final String uid;
  final Locate locate;

  AssistantController(this.api, {required this.uid, Locate? locate}) : locate = locate ?? _gps;

  /// Vị trí / lựa chọn "Bỏ qua" chỉ nhớ trong phiên chat này (controller tạo mới khi vào lại màn
  /// hoặc đổi tài khoản → quên). Đã có thì gửi kèm mọi câu → không bao giờ bị hỏi vị trí lần 2.
  AssistantLocation? location;
  bool locationSkipped = false;
  bool locating = false; // đang lấy GPS
  bool _noteShown = false;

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
          AssistantMessage(fromUser: true, text: p.user, at: p.createdAt?.toLocal()),
          AssistantMessage(
            fromUser: false,
            text: p.assistant,
            status: p.status,
            tabs: p.tabs,
            at: p.createdAt?.toLocal(),
          ),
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
    // Câu hỏi vị trí chưa trả lời không còn ý nghĩa khi khách hỏi câu khác.
    messages.removeWhere((m) => m.status == AssistantStatus.askLocation);
    final mine = AssistantMessage(
      fromUser: true,
      text: message,
      requestId: newRequestId(),
      at: DateTime.now(),
    );
    messages.add(mine);
    await _deliver(mine);
  }

  /// Câu hỏi của khách ngay trước tin hỏi vị trí [ask].
  AssistantMessage? _questionOf(AssistantMessage ask) {
    final i = messages.indexOf(ask);
    if (i <= 0 || !messages[i - 1].fromUser) return null;
    return messages[i - 1];
  }

  /// Trả lời câu hỏi vị trí: [location] null = "Bỏ qua". Gửi lại câu hỏi với request_id MỚI
  /// (request_id cũ sẽ trả lại đúng câu hỏi vị trí) + pending_id.
  Future<void> answerLocation(AssistantMessage ask, {AssistantLocation? location}) async {
    final question = _questionOf(ask);
    if (question == null || sending) return;
    if (location != null) {
      this.location = location;
      locationSkipped = false;
    } else {
      locationSkipped = true;
    }
    messages.remove(ask);
    final again = question.copyWith(
        clearError: true, requestId: newRequestId(), pendingId: ask.pendingId);
    messages[messages.indexOf(question)] = again;
    await _deliver(again);
  }

  /// "Dùng vị trí hiện tại". Trả về lỗi tiếng Việt (từ chối quyền, tắt GPS…) để màn hình mở bản đồ;
  /// null = đã gửi.
  Future<String?> useCurrentLocation(AssistantMessage ask) async {
    if (locating || sending) return null;
    locating = true;
    _notify();
    final AssistantLocation here;
    try {
      here = await locate();
    } on LocationError catch (e) {
      return e.message;
    } catch (_) {
      return 'Không lấy được vị trí hiện tại';
    } finally {
      locating = false;
      _notify();
    }
    if (_disposed || !messages.contains(ask)) return null;
    await answerLocation(ask, location: here);
    return null;
  }

  /// Nút "Cập nhật vị trí" trên thanh tiêu đề: đổi vị trí cho các câu gợi ý sau.
  void setLocation(AssistantLocation value) {
    location = value;
    locationSkipped = false;
    _notify();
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
      final turn = await api.send(
        mine.text,
        mine.requestId!,
        pendingId: mine.pendingId,
        location: location,
        locationSkipped: locationSkipped,
      );
      if (gen != _generation || _disposed) return; // lịch sử đã bị xóa trong lúc chờ
      final note = !_noteShown && turn.tabs?.note != null;
      if (note) _noteShown = true;
      messages.add(AssistantMessage(
        fromUser: false,
        text: turn.text,
        status: turn.status,
        tabs: turn.tabs,
        pendingId: turn.pendingId,
        showNote: note,
        at: turn.createdAt?.toLocal() ?? DateTime.now(),
      ));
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
