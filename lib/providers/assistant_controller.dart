import 'package:flutter/foundation.dart';

import 'package:latlong2/latlong.dart';

import '../services/assistant_location_store.dart';
import '../services/assistant_service.dart';
import '../services/place_search_service.dart';
import '../widgets/map_location_picker.dart' show LocationError, getCurrentPosition;

/// Lấy vị trí hiện tại (GPS); lỗi / từ chối quyền → ném [LocationError]. Test thay bằng bản giả.
typedef Locate = Future<AssistantLocation> Function();

/// Tên chỗ của một vị trí cho thanh vị trí; không biết → null. Test thay bằng bản giả.
typedef Describe = Future<String?> Function(AssistantLocation at);

Future<AssistantLocation> _gps() async {
  final pos = await getCurrentPosition();
  return AssistantLocation(pos.latitude, pos.longitude, fromGps: true);
}

Future<String?> _vietmapName(AssistantLocation at) async {
  final search = PlaceSearchService.instance;
  if (!search.enabled) return null;
  return search.reverse(LatLng(at.lat, at.lng));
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
  final Describe describe;

  /// Nhiệt độ trên thanh vị trí cũ hơn chừng này thì đọc lại sau câu trả lời kế tiếp
  /// (backend cũng chỉ giữ thời tiết 10 phút).
  static const weatherMaxAge = Duration(minutes: 10);

  AssistantController(this.api,
      {required this.uid, Locate? locate, Describe? describe, AssistantLocationStore? store})
      : locate = locate ?? _gps,
        describe = describe ?? _vietmapName,
        store = store ?? AssistantLocationStore.instance;

  /// Nơi nhớ vị trí đã chọn theo tài khoản (thoát màn / tắt app vẫn còn, đăng xuất thì xóa).
  final AssistantLocationStore store;

  /// Vị trí giữ nguyên tới khi khách tự đổi (kể cả vị trí GPS), nhớ cả khi thoát màn / tắt app
  /// ([restoreLocation]); nhiệt độ thì đọc lại (16/12/2026). Đã có thì gửi kèm mọi câu → không bị
  /// hỏi vị trí lần 2. Lựa chọn "Bỏ qua" chỉ nhớ trong lần mở màn này.
  AssistantLocation? location;
  bool locationSkipped = false;
  bool locating = false; // đang lấy GPS

  /// Thời tiết chỗ [location] cho thanh vị trí; null = chưa đọc / thời tiết tắt / lỗi.
  AssistantWeather? weather;
  bool weatherLoading = false;

  /// Lần đọc gần nhất không được (mất mạng, backend tắt thời tiết…): thanh ghi "chưa xem được thời tiết".
  bool weatherFailed = false;
  DateTime? _weatherAt;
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
      _setLocation(location);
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

  /// Thanh vị trí: khách chọn / đổi vị trí. Dùng cho các câu gợi ý sau; đang có câu hỏi vị trí
  /// chưa trả lời thì trả lời luôn bằng vị trí này.
  Future<void> setLocation(AssistantLocation value) async {
    final asks = messages.where((m) => m.status == AssistantStatus.askLocation);
    final ask = asks.isEmpty ? null : asks.last;
    if (ask != null && !sending && _questionOf(ask) != null) {
      await answerLocation(ask, location: value);
      return;
    }
    _setLocation(value);
    _notify();
  }

  /// Thanh vị trí: "Dùng vị trí hiện tại". Trả về lỗi tiếng Việt; null = đã đặt.
  Future<String?> locateHere() async {
    if (locating) return null;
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
    if (_disposed) return null;
    await setLocation(here);
    return null;
  }

  void _setLocation(AssistantLocation value) {
    location = value;
    locationSkipped = false;
    weather = null;
    weatherFailed = false;
    _weatherAt = null;
    store.save(uid, value);
    refreshWeather(force: true);
    if (value.label == null) _describe(value);
  }

  /// Mở màn: lấy lại vị trí đã chọn lần trước (kể cả từ lần mở app trước). Nhiệt độ đọc trong
  /// 10 phút gần đây cho đúng chỗ đó thì dùng luôn, không thì đọc lại.
  Future<void> restoreLocation() async {
    if (location != null) return;
    final saved = await store.load(uid);
    if (_disposed || saved == null || location != null) return;
    location = saved;
    final memo = store.weatherFor(uid, saved);
    if (memo != null && DateTime.now().difference(memo.readAt) < weatherMaxAge) {
      weather = memo.weather;
      _weatherAt = memo.readAt;
      _notify();
    } else {
      _notify();
      refreshWeather(force: true);
    }
    if (saved.label == null) _describe(saved);
  }

  /// Chưa có tên chỗ (GPS / kéo bản đồ) → hỏi tên; vị trí đã đổi trong lúc chờ thì bỏ.
  Future<void> _describe(AssistantLocation at) async {
    String? name;
    try {
      name = await describe(at);
    } catch (_) {
      name = null;
    }
    if (name == null || !identical(location, at)) return;
    location = at.withLabel(name);
    store.save(uid, location!); // thoát màn trong lúc chờ tên vẫn lưu
    _notify();
  }

  /// Đọc nhiệt độ cho thanh vị trí. Không ép ([force] = false): chỉ đọc khi số cũ hơn [weatherMaxAge].
  Future<void> refreshWeather({bool force = false}) async {
    final at = location;
    if (at == null || weatherLoading) return;
    final last = _weatherAt;
    if (!force && last != null && DateTime.now().difference(last) < weatherMaxAge) return;
    weatherLoading = true;
    _notify();
    AssistantWeather? now;
    try {
      now = await api.weather(at);
    } catch (_) {
      now = null;
    }
    weatherLoading = false;
    if (now != null) store.rememberWeather(uid, at, now, DateTime.now()); // vào lại màn khỏi đọc lại
    if (_disposed) return;
    // vị trí đã đổi trong lúc chờ → kết quả này của chỗ cũ (lần đổi đã gọi đọc lại)
    if (location?.lat == at.lat && location?.lng == at.lng) {
      weather = now;
      weatherFailed = now == null;
      _weatherAt = now == null ? null : DateTime.now();
    } else {
      refreshWeather(force: true);
    }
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
      // Nhiệt độ trên thanh vị trí đã cũ (đổi buổi, để màn mở lâu) → đọc lại.
      if (location != null) refreshWeather();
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
