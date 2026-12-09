import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../providers/assistant_controller.dart';
import '../../providers/session_provider.dart';
import '../../services/assistant_service.dart';
import '../../theme/app_theme.dart';
import '../../widgets/chat_buttons.dart';
import '../../widgets/meow_ui.dart';

/// Màn "Hỏi trợ lý AI" (chatbot giai đoạn 1): hỏi giá, size, thành phần, nóng/đá,
/// còn bán, địa chỉ, giờ nhận đơn. Câu khó → nút "Chat với nhân viên".
class AssistantScreen extends StatefulWidget {
  /// Thay backend thật bằng bản giả khi test.
  final AssistantApi? api;

  const AssistantScreen({super.key, this.api});

  @override
  State<AssistantScreen> createState() => _AssistantScreenState();
}

class _AssistantScreenState extends State<AssistantScreen> {
  static const _suggestions = [
    'Bạc xỉu size L bao nhiêu?',
    'Trà đào cam sả có gì?',
    'Trà atiso có nóng không?',
    'Quán mở nhận đơn mấy giờ?',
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
    _ctrl = AssistantController(widget.api ?? AssistantService(), uid: uid)
      ..addListener(_changed)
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
      backgroundColor: AppColors.bg,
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
      return _Notice(
        icon: Icons.cloud_off_rounded,
        text: c.loadError!,
        action: TextButton(onPressed: c.loadInitial, child: const Text('Thử lại')),
      );
    }
    if (c.messages.isEmpty && !c.sending) {
      return _Notice(
        icon: Icons.smart_toy_outlined,
        text: 'Hỏi mình về giá, size, thành phần, nóng/đá của món, '
            'địa chỉ hay giờ nhận đơn của quán nhé.',
        action: Wrap(
          spacing: 8,
          runSpacing: 8,
          alignment: WrapAlignment.center,
          children: [
            for (final s in _suggestions)
              ActionChip(
                label: Text(s),
                backgroundColor: AppColors.soft,
                side: const BorderSide(color: AppColors.softBorder),
                onPressed: () => _send(s),
              ),
          ],
        ),
      );
    }

    final msgs = c.messages;
    final top = c.hasMore || c.loadingMore ? 1 : 0;
    final typing = c.sending ? 1 : 0;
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
        final m = msgs[msgs.length - 1 - k];
        return _Bubble(
          message: m,
          onRetry: m.error == null || c.sending ? null : () => c.retry(m),
          // Không gửi kèm lịch sử AI sang kênh chat nhân viên.
          onHandoff: () => ChatNav.shopAsCustomer(context),
        );
      },
    );
  }
}

class _Bubble extends StatelessWidget {
  final AssistantMessage message;
  final VoidCallback? onRetry;
  final VoidCallback onHandoff;

  const _Bubble({required this.message, required this.onRetry, required this.onHandoff});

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
          fontSize: 14.5,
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

class _Notice extends StatelessWidget {
  final IconData icon;
  final String text;
  final Widget action;

  const _Notice({required this.icon, required this.text, required this.action});

  @override
  Widget build(BuildContext context) => Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(28),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(icon, size: 44, color: AppColors.brand),
              const SizedBox(height: 12),
              Text(text,
                  textAlign: TextAlign.center,
                  style: const TextStyle(color: AppColors.muted, height: 1.4)),
              const SizedBox(height: 16),
              action,
            ],
          ),
        ),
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
          padding: const EdgeInsets.fromLTRB(12, 8, 8, 8),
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
                    border: InputBorder.none,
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
