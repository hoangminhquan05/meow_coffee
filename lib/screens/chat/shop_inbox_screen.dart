import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../models/chat.dart';
import '../../models/order.dart';
import '../../providers/chat_provider.dart';
import '../../providers/session_provider.dart';
import '../../services/chat_service.dart';
import '../../theme/app_theme.dart';
import '../../utils/formatters.dart';
import '../../widgets/count_badge.dart';
import '../../widgets/customer_avatar.dart';
import '../../widgets/meow_ui.dart';

/// Hộp thư Meow Coffee (NV/admin): mọi cuộc chat của khách, tin mới nhất trước.
/// Ai trong quán cũng trả lời được; khách chỉ thấy tên "Meow Coffee" (O31).
class ShopInboxScreen extends StatefulWidget {
  const ShopInboxScreen({super.key});

  @override
  State<ShopInboxScreen> createState() => _ShopInboxScreenState();
}

class _ShopInboxScreenState extends State<ShopInboxScreen> {
  final Stream<List<ChatThread>> _stream = ChatService.watchShopInbox();
  final _search = TextEditingController();
  bool _unreadOnly = false;

  /// Ảnh lấy từ hồ sơ khách, cho cuộc chat chưa kèm ảnh. Chỉ admin có quyền.
  final Map<String, String> _avatars = {};

  void _loadAvatars(List<ChatThread> threads) {
    if (!context.read<SessionProvider>().isAdmin) return;
    for (final t in threads) {
      final uid = t.ref.id;
      if (t.customerAvatar.isNotEmpty || _avatars.containsKey(uid)) continue;
      _avatars[uid] = '';
      ChatService.fetchCustomerAvatar(uid).then((url) {
        if (mounted && url.isNotEmpty) setState(() => _avatars[uid] = url);
      }).catchError((Object e) {
        debugPrint('ShopInbox avatar($uid): $e');
      });
    }
  }

  @override
  void dispose() {
    _search.dispose();
    super.dispose();
  }

  bool _matches(ChatThread t, String q) {
    if (q.isEmpty) return true;
    final name = normalizeVietnamese(t.customerName).toLowerCase();
    return name.contains(q) || t.customerPhone.replaceAll(' ', '').contains(q);
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: const MeowHeader(title: 'Hộp thư'),
      body: StreamBuilder<List<ChatThread>>(
        stream: _stream,
        builder: (context, snap) {
          if (snap.hasError) {
            return MeowEmptyState(
              icon: Icons.error_outline_rounded,
              title: 'Không tải được hộp thư',
              message: '${snap.error}',
            );
          }
          if (!snap.hasData) {
            return const Center(child: CircularProgressIndicator(color: AppColors.brand));
          }
          final all = snap.data!;
          _loadAvatars(all);
          final unreadCount = all.where((t) => t.unreadFor(ChatRole.shop) > 0).length;
          final q = normalizeVietnamese(_search.text.trim()).toLowerCase();
          final list = all
              .where((t) => !_unreadOnly || t.unreadFor(ChatRole.shop) > 0)
              .where((t) => _matches(t, q))
              .toList();
          final now = DateTime.now();
          return Column(
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(16, 8, 16, 10),
                child: MeowSearchField(
                  controller: _search,
                  hintText: 'Tìm theo tên hoặc SĐT khách',
                  onChanged: (_) => setState(() {}),
                ),
              ),
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 16),
                child: Row(
                  children: [
                    MeowChoiceChip(
                      label: 'Tất cả',
                      selected: !_unreadOnly,
                      onSelected: (_) => setState(() => _unreadOnly = false),
                    ),
                    const SizedBox(width: 8),
                    MeowChoiceChip(
                      label: 'Chưa đọc ($unreadCount)',
                      selected: _unreadOnly,
                      onSelected: (_) => setState(() => _unreadOnly = true),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 10),
              Expanded(
                child: list.isEmpty
                    ? MeowEmptyState(
                        icon: Icons.forum_outlined,
                        title: all.isEmpty
                            ? 'Chưa có khách nào nhắn tin'
                            : 'Không có cuộc chat phù hợp',
                      )
                    : ListView.separated(
                        padding: const EdgeInsets.fromLTRB(16, 0, 16, 24),
                        itemCount: list.length,
                        separatorBuilder: (_, _) => const SizedBox(height: 8),
                        itemBuilder: (context, i) => _InboxTile(
                          thread: list[i],
                          now: now,
                          avatarUrl: list[i].customerAvatar.isNotEmpty
                              ? list[i].customerAvatar
                              : _avatars[list[i].ref.id] ?? '',
                        ),
                      ),
              ),
            ],
          );
        },
      ),
    );
  }
}

class _InboxTile extends StatelessWidget {
  final ChatThread thread;
  final DateTime now;
  final String avatarUrl;

  const _InboxTile({
    required this.thread,
    required this.now,
    required this.avatarUrl,
  });

  @override
  Widget build(BuildContext context) {
    final t = thread;
    final unread = t.unreadFor(ChatRole.shop);
    final name = t.customerName.isEmpty ? 'Khách hàng' : t.customerName;
    final preview = t.lastSender == ChatRole.shop ? 'Meow Coffee: ${t.lastText}' : t.lastText;
    return MeowCard(
      padding: const EdgeInsets.all(12),
      onTap: () => Navigator.pushNamed(
        context,
        '/chat',
        arguments: ChatArgs(
          ref: t.ref,
          title: name,
          subtitle: t.customerPhone,
          avatarUrl: avatarUrl,
          customer: OrderCustomer(id: t.ref.id, name: t.customerName, phone: t.customerPhone),
        ),
      ),
      child: Row(
        children: [
          CustomerAvatar(url: avatarUrl, name: name),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: Text(
                        name,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(
                          fontSize: 14,
                          color: AppColors.ink,
                          fontWeight: unread > 0 ? FontWeight.w800 : FontWeight.w600,
                        ),
                      ),
                    ),
                    if (t.lastMessageAt != null)
                      Text(
                        chatListTime(t.lastMessageAt!, now),
                        style: TextStyle(
                          fontSize: 12,
                          color: unread > 0 ? AppColors.brand : AppColors.muted,
                          fontWeight: unread > 0 ? FontWeight.w700 : FontWeight.w400,
                        ),
                      ),
                  ],
                ),
                const SizedBox(height: 2),
                Row(
                  children: [
                    Expanded(
                      child: Text(
                        t.customerPhone.isEmpty ? preview : '${t.customerPhone} · $preview',
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(
                          fontSize: 13,
                          color: unread > 0 ? AppColors.ink : AppColors.muted,
                        ),
                      ),
                    ),
                    if (unread > 0) ...[
                      const SizedBox(width: 8),
                      CountBadge(count: unread),
                    ],
                  ],
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
