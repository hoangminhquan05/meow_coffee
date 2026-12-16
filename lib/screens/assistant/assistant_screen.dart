import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:latlong2/latlong.dart';
import 'package:provider/provider.dart';

import '../../models/chat.dart';
import '../../providers/assistant_controller.dart';
import '../../providers/session_provider.dart';
import '../../services/assistant_service.dart';
import '../../theme/app_theme.dart';
import '../../widgets/assistant_recommend.dart';
import '../../widgets/chat_buttons.dart';
import '../../widgets/chat_day_chip.dart';
import '../../widgets/map_location_picker.dart';
import '../../widgets/meow_ui.dart';

/// Màn "Hỏi trợ lý AI": hỏi giá, size, thành phần, nóng/đá, còn bán, địa chỉ, giờ nhận đơn;
/// giai đoạn 2: gợi ý món (2 tab thẻ món, hỏi vị trí để xem thời tiết). Câu khó → "Chat với nhân viên".
class AssistantScreen extends StatefulWidget {
  /// Thay backend thật bằng bản giả khi test.
  final AssistantApi? api;

  /// Thay GPS / tên chỗ (Vietmap) bằng bản giả khi test.
  final Locate? locate;
  final Describe? describe;

  const AssistantScreen({super.key, this.api, this.locate, this.describe});

  @override
  State<AssistantScreen> createState() => _AssistantScreenState();
}

class _AssistantScreenState extends State<AssistantScreen> {
  static const _suggestions = [
    'Bạc xỉu size L bao nhiêu?',
    'Trà đào cam sả có gì?',
    'Trà atiso có nóng không?',
    'Mấy giờ quán đóng cửa?',
    'Cách quán 5km ship bao nhiêu?',
    'Gợi ý món mát dưới 30k',
    'Món nào bán chạy nhất?',
  ];

  final _input = TextEditingController();
  final _scroll = ScrollController();
  final _focus = FocusNode();
  AssistantController? _ctrl;

  @override
  void initState() {
    super.initState();
    _scroll.addListener(_onScroll);
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    // Đổi tài khoản / đăng xuất → bỏ hẳn danh sách cũ trong bộ nhớ.
    final uid = Provider.of<SessionProvider>(context).uid;
    if (_ctrl?.uid == uid) return;
    _ctrl?.dispose();
    _ctrl = null;
    if (uid.isEmpty) return;
    _ctrl = AssistantController(widget.api ?? AssistantService(),
        uid: uid, locate: widget.locate, describe: widget.describe)
      ..addListener(_changed)
      ..restoreLocation()
      ..loadInitial();
  }

  void _changed() {
    if (!mounted) return;
    setState(() {});
    // Trang đầu chưa đủ dài để cuộn (màn hình cao) → tự tải tiếp trang cũ hơn.
    WidgetsBinding.instance.addPostFrameCallback((_) {
      final c = _ctrl;
      if (!mounted || c == null || !c.hasMore || c.loadingMore || !_scroll.hasClients) return;
      if (_scroll.position.maxScrollExtent <= 0) c.loadMore();
    });
  }

  void _onScroll() {
    // reverse: true → mép trên của danh sách là maxScrollExtent
    if (_scroll.position.pixels >= _scroll.position.maxScrollExtent - 80) {
      _ctrl?.loadMore();
    }
  }

  @override
  void dispose() {
    _ctrl?.dispose();
    _input.dispose();
    _scroll.dispose();
    _focus.dispose();
    super.dispose();
  }

  Future<void> _send([String? text]) async {
    final c = _ctrl;
    final message = (text ?? _input.text).trim();
    if (c == null || message.isEmpty || c.sending) return;
    _input.clear();
    if (_scroll.hasClients) _scroll.jumpTo(0);
    await c.send(message);
  }

  /// Enter trong ô nhập. Trên web, Enter đóng kết nối nhập liệu dù ô vẫn "trông như" đang
  /// focus → phím gõ sau đó bị mất. Bỏ focus rồi focus lại ở frame sau để mở kết nối mới.
  void _submitFromKeyboard() {
    _send();
    _focus.unfocus();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) _focus.requestFocus();
    });
  }

  /// "Dùng vị trí hiện tại"; lỗi (từ chối quyền, tắt GPS…) → báo rồi mở bản đồ.
  Future<void> _useCurrent(AssistantMessage ask) async {
    final c = _ctrl;
    if (c == null) return;
    final error = await c.useCurrentLocation(ask);
    if (error == null || !mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text('$error. Bạn chọn vị trí trên bản đồ nhé.')),
    );
    await _pickOnMap(ask);
  }

  Future<AssistantLocation?> _mapLocation() async {
    final old = _ctrl?.location;
    final picked = await pickPlaceOnMap(
      context,
      initial: old == null ? null : LatLng(old.lat, old.lng),
      title: 'Chọn vị trí xem thời tiết',
    );
    return picked == null
        ? null
        : AssistantLocation(picked.point.latitude, picked.point.longitude, label: picked.label);
  }

  Future<void> _pickOnMap(AssistantMessage ask) async {
    final loc = await _mapLocation();
    if (loc == null || !mounted) return; // hủy → giữ nguyên câu hỏi vị trí
    await _ctrl?.answerLocation(ask, location: loc);
  }

  /// Thanh vị trí (luôn hiện ở đầu màn): chọn / đổi vị trí xem thời tiết.
  Future<void> _changeLocation() async {
    final c = _ctrl;
    if (c == null || c.locating) return;
    c.refreshWeather(); // lần trước chưa xem được / đã cũ hơn 10 phút → đọc lại
    final choice = await showModalBottomSheet<String>(
      context: context,
      backgroundColor: AppColors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (ctx) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(8, 12, 8, 8),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const Padding(
                padding: EdgeInsets.fromLTRB(16, 0, 16, 4),
                child: Text('Vị trí xem thời tiết', style: meowSectionStyle),
              ),
              // Chỗ đang dùng + nhiệt độ (cập nhật ngay nếu thời tiết về trong lúc mở)
              ListenableBuilder(
                listenable: c,
                builder: (_, _) => Padding(
                  padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
                  child: Text(
                    _locationText(c) ?? 'Chưa chọn vị trí: gợi ý món chưa tính thời tiết',
                    key: const Key('location-current'),
                    style: const TextStyle(fontSize: 13.5, color: AppColors.muted),
                  ),
                ),
              ),
              ListTile(
                key: const Key('location-gps'),
                leading: const Icon(Icons.my_location_rounded, color: AppColors.brand),
                title: const Text('Dùng vị trí hiện tại'),
                onTap: () => Navigator.pop(ctx, 'gps'),
              ),
              ListTile(
                key: const Key('location-map'),
                leading: const Icon(Icons.map_outlined, color: AppColors.brand),
                title: const Text('Chọn trên bản đồ'),
                subtitle: const Text('Ví dụ đặt hộ bạn bè ở chỗ khác'),
                onTap: () => Navigator.pop(ctx, 'map'),
              ),
            ],
          ),
        ),
      ),
    );
    if (!mounted || choice == null) return;
    if (choice == 'gps') {
      final error = await c.locateHere();
      if (error == null || !mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('$error. Bạn chọn vị trí trên bản đồ nhé.')),
      );
    }
    final loc = await _mapLocation();
    if (loc == null || !mounted) return;
    await c.setLocation(loc);
  }

  Future<void> _clear() async {
    final c = _ctrl;
    if (c == null || c.messages.isEmpty) return;
    final ok = await showMeowConfirmDialog(
      context,
      title: 'Xóa lịch sử',
      message: 'Xóa toàn bộ tin nhắn với trợ lý AI? Không khôi phục được.',
      confirmLabel: 'Xóa',
      icon: Icons.delete_outline_rounded,
    );
    if (!ok || !mounted) return;
    final error = await c.clearHistory();
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(error ?? 'Đã xóa lịch sử trò chuyện với trợ lý')),
    );
  }

  @override
  Widget build(BuildContext context) {
    final c = _ctrl;
    return Scaffold(
      appBar: MeowHeader(
        title: 'Hỏi trợ lý AI',
        trailing: c == null || c.messages.isEmpty
            ? null
            : MeowCircleIconButton(
                key: const Key('assistant-clear'),
                icon: Icons.delete_outline_rounded,
                onTap: c.clearing ? null : _clear,
              ),
      ),
      body: c == null
          ? const Center(child: CircularProgressIndicator(color: AppColors.brand))
          : Column(
              children: [
                Align(
                  alignment: Alignment.centerRight,
                  child: Padding(
                    padding: const EdgeInsets.fromLTRB(16, 2, 16, 6),
                    child: _LocationPill(controller: c, onTap: _changeLocation),
                  ),
                ),
                Expanded(child: _body(c)),
                _Composer(
                  controller: _input,
                  focusNode: _focus,
                  sending: c.sending,
                  onSend: () => _send(),
                  onSubmit: _submitFromKeyboard,
                ),
              ],
            ),
    );
  }

  Widget _body(AssistantController c) {
    if (c.loading && c.messages.isEmpty) {
      return const Center(child: CircularProgressIndicator(color: AppColors.brand));
    }
    if (c.loadError != null && c.messages.isEmpty) {
      return MeowEmptyState(
        icon: Icons.cloud_off_rounded,
        title: c.loadError!,
        action: TextButton(onPressed: c.loadInitial, child: const Text('Thử lại')),
      );
    }
    if (c.messages.isEmpty && !c.sending) {
      return MeowEmptyState(
        icon: Icons.smart_toy_outlined,
        title: 'Mình giúp gì được cho bạn?',
        message: 'Hỏi mình về giá, size, thành phần, nóng/đá của món, '
            'địa chỉ, giờ mở cửa, phí giao hàng, hoặc nhờ mình gợi ý món nhé.',
        action: Wrap(
          spacing: 8,
          runSpacing: 8,
          alignment: WrapAlignment.center,
          children: [
            for (final s in _suggestions)
              ActionChip(
                label: Text(s),
                backgroundColor: AppColors.surface,
                side: const BorderSide(color: AppColors.softBorder),
                shape: const StadiumBorder(),
                onPressed: () => _send(s),
              ),
          ],
        ),
      );
    }

    final msgs = c.messages;
    final top = c.hasMore || c.loadingMore ? 1 : 0;
    final typing = c.sending ? 1 : 0;
    final now = DateTime.now();
    return ListView.builder(
      controller: _scroll,
      reverse: true, // tin mới nhất ở dưới cùng
      padding: const EdgeInsets.fromLTRB(14, 12, 14, 12),
      itemCount: typing + msgs.length + top,
      itemBuilder: (context, i) {
        if (i < typing) return const _Typing();
        final k = i - typing;
        if (k >= msgs.length) {
          return const Padding(
            padding: EdgeInsets.all(12),
            child: Center(
              child: SizedBox(
                width: 20,
                height: 20,
                child: CircularProgressIndicator(strokeWidth: 2, color: AppColors.brand),
              ),
            ),
          );
        }
        final at = msgs.length - 1 - k;
        final m = msgs[at];
        final older = at > 0 ? msgs[at - 1].at : null;
        final showDay = m.at != null && (older == null || !sameDay(older, m.at!));
        final bubble = _Bubble(
          message: m,
          onRetry: m.error == null || c.sending ? null : () => c.retry(m),
          // Không gửi kèm lịch sử AI sang kênh chat nhân viên.
          onHandoff: () => ChatNav.shopAsCustomer(context),
          location: m.status == AssistantStatus.askLocation
              ? AskLocationButtons(
                  busy: c.sending || c.locating,
                  onCurrent: () => _useCurrent(m),
                  onMap: () => _pickOnMap(m),
                  onSkip: () => c.answerLocation(m),
                )
              : null,
        );
        if (!showDay) return bubble;
        return Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [ChatDayChip(label: chatDayLabel(m.at!, now)), bubble],
        );
      },
    );
  }
}

class _Bubble extends StatelessWidget {
  final AssistantMessage message;
  final VoidCallback? onRetry;
  final VoidCallback onHandoff;

  /// 3 nút trả lời câu hỏi vị trí (chỉ với tin askLocation).
  final Widget? location;

  const _Bubble({
    required this.message,
    required this.onRetry,
    required this.onHandoff,
    this.location,
  });

  @override
  Widget build(BuildContext context) {
    final mine = message.fromUser;
    final maxWidth = MediaQuery.sizeOf(context).width * 0.78;
    final bubble = Container(
      constraints: BoxConstraints(maxWidth: maxWidth),
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
      decoration: BoxDecoration(
        color: mine ? AppColors.brand : AppColors.surface,
        border: mine ? null : Border.all(color: AppColors.border),
        borderRadius: BorderRadius.only(
          topLeft: const Radius.circular(18),
          topRight: const Radius.circular(18),
          bottomLeft: Radius.circular(mine ? 18 : 4),
          bottomRight: Radius.circular(mine ? 4 : 18),
        ),
      ),
      child: Text(
        message.text,
        style: TextStyle(
          color: mine ? Colors.white : AppColors.ink,
          fontSize: 15,
          height: 1.35,
        ),
      ),
    );
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Column(
        crossAxisAlignment: mine ? CrossAxisAlignment.end : CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: mine ? MainAxisAlignment.end : MainAxisAlignment.start,
            crossAxisAlignment: CrossAxisAlignment.end,
            children: [
              if (!mine) ...[
                const CircleAvatar(
                  radius: 14,
                  backgroundColor: AppColors.soft,
                  child: Icon(Icons.smart_toy_outlined, size: 16, color: AppColors.brand),
                ),
                const SizedBox(width: 6),
              ],
              Flexible(child: bubble),
            ],
          ),
          if (message.error != null)
            Padding(
              padding: const EdgeInsets.only(top: 4),
              child: Wrap(
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  Text(message.error!,
                      style: const TextStyle(color: AppColors.danger, fontSize: 12)),
                  if (onRetry != null)
                    TextButton(onPressed: onRetry, child: const Text('Gửi lại')),
                ],
              ),
            ),
          if (!mine && message.tabs != null)
            Padding(
              padding: const EdgeInsets.only(left: 34, top: 6),
              child: ConstrainedBox(
                constraints: BoxConstraints(maxWidth: maxWidth),
                child: RecommendCards(
                  // key theo nội dung: tin mới ở vị trí cũ của ListView không giữ tab đã chọn của tin khác
                  key: ObjectKey(message),
                  tabs: message.tabs!,
                  showNote: message.showNote,
                ),
              ),
            ),
          if (!mine && location != null)
            Padding(padding: const EdgeInsets.only(left: 34, top: 6), child: location),
          if (!mine && message.status == AssistantStatus.handoff)
            Padding(
              padding: const EdgeInsets.only(left: 34, top: 6),
              child: OutlinedButton.icon(
                onPressed: onHandoff,
                icon: const Icon(Icons.support_agent_rounded, size: 18),
                label: const Text('Chat với nhân viên'),
                style: OutlinedButton.styleFrom(
                  foregroundColor: AppColors.brand,
                  side: const BorderSide(color: AppColors.softBorder),
                ),
              ),
            ),
          if (message.at != null)
            Padding(
              // Tin trợ lý: thẳng mép bong bóng (avatar 28 + cách 6).
              padding: EdgeInsets.only(left: mine ? 6 : 40, right: 6, top: 2),
              child: Text(
                DateFormat('HH:mm').format(message.at!),
                style: const TextStyle(fontSize: 11, color: AppColors.mutedLight),
              ),
            ),
        ],
      ),
    );
  }
}

class _Typing extends StatelessWidget {
  const _Typing();

  @override
  Widget build(BuildContext context) => const Padding(
        padding: EdgeInsets.only(left: 34, top: 6, bottom: 6),
        child: Text('Đang trả lời…',
            style: TextStyle(color: AppColors.muted, fontStyle: FontStyle.italic)),
      );
}

class _Composer extends StatelessWidget {
  final TextEditingController controller;
  final FocusNode focusNode;
  final bool sending;
  final VoidCallback onSend;
  final VoidCallback onSubmit;

  const _Composer({
    required this.controller,
    required this.focusNode,
    required this.sending,
    required this.onSend,
    required this.onSubmit,
  });

  @override
  Widget build(BuildContext context) => SafeArea(
        top: false,
        child: Container(
          padding: const EdgeInsets.fromLTRB(12, 6, 6, 6),
          decoration: const BoxDecoration(
            color: AppColors.surface,
            border: Border(top: BorderSide(color: AppColors.border)),
          ),
          child: Row(
            children: [
              Expanded(
                child: TextField(
                  key: const Key('assistant-input'),
                  controller: controller,
                  focusNode: focusNode,
                  maxLength: 300,
                  minLines: 1,
                  maxLines: 4,
                  textInputAction: TextInputAction.send,
                  onSubmitted: (_) => onSubmit(),
                  onEditingComplete: () {}, // focus do onSubmit xử lý
                  decoration: const InputDecoration(
                    hintText: 'Nhập câu hỏi…',
                    counterText: '',
                    isDense: true,
                    fillColor: AppColors.bg,
                    contentPadding: EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                    border: meowChatInputBorder,
                    enabledBorder: meowChatInputBorder,
                    focusedBorder: meowChatInputBorder,
                  ),
                ),
              ),
              IconButton(
                key: const Key('assistant-send'),
                onPressed: sending ? null : onSend,
                icon: const Icon(Icons.send_rounded),
                color: AppColors.brand,
              ),
            ],
          ),
        ),
      );
}


/// "Cầu Rồng, Phường An Hải · 31°C, nắng nhẹ"; chưa có vị trí → null.
String? _locationText(AssistantController c) {
  final loc = c.location;
  if (loc == null) return null;
  final place = loc.label ?? (loc.fromGps ? 'Vị trí hiện tại' : 'Vị trí đã ghim');
  final detail = c.weather?.text ??
      (c.weatherLoading
          ? 'đang xem thời tiết…'
          : c.weatherFailed
              ? 'chưa xem được thời tiết'
              : null);
  return detail == null ? place : '$place · $detail';
}

/// Viên nhỏ ngay dưới tiêu đề màn trợ lý, dồn sang phải (luôn có): ghim + chỗ đang dùng + thời
/// tiết, rộng vừa đủ chữ. Bấm để xem và đổi vị trí (GPS hoặc ghim trên bản đồ, ví dụ đặt hộ bạn bè).
class _LocationPill extends StatelessWidget {
  final AssistantController controller;
  final VoidCallback onTap;

  const _LocationPill({required this.controller, required this.onTap});

  @override
  Widget build(BuildContext context) {
    final c = controller;
    final set = c.location != null;
    final text = c.locating
        ? 'Đang lấy vị trí hiện tại…'
        : _locationText(c) ?? 'Chọn vị trí xem thời tiết';
    return ConstrainedBox(
      constraints: BoxConstraints(maxWidth: MediaQuery.sizeOf(context).width - 32),
      child: Tooltip(
        message: text,
        child: Material(
          color: AppColors.surface,
          shape: const StadiumBorder(side: BorderSide(color: AppColors.borderSubtle)),
          child: InkWell(
            key: const Key('assistant-location'),
            customBorder: const StadiumBorder(),
            onTap: c.locating ? null : onTap,
            child: Padding(
              padding: const EdgeInsets.fromLTRB(10, 6, 6, 6),
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  if (c.locating)
                    const SizedBox(
                      width: 16,
                      height: 16,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  else
                    Icon(
                      set ? Icons.location_on_rounded : Icons.add_location_alt_outlined,
                      size: 18,
                      color: set ? AppColors.danger : AppColors.brand,
                    ),
                  const SizedBox(width: 6),
                  Flexible(
                    child: Text(
                      text,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(
                        fontSize: 13,
                        fontWeight: set ? FontWeight.w600 : FontWeight.w500,
                        color: set ? AppColors.ink : AppColors.brand,
                      ),
                    ),
                  ),
                  const Icon(Icons.chevron_right_rounded, size: 18, color: AppColors.muted),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
