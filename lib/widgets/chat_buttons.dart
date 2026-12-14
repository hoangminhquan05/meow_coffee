import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../models/chat.dart';
import '../models/order.dart';
import '../providers/chat_provider.dart';
import '../providers/session_provider.dart';
import '../theme/app_theme.dart';
import '../utils/formatters.dart';
import 'count_badge.dart';
import 'meow_ui.dart';

/// Mở các loại chat từ nhiều màn (chi tiết đơn, hoàn tiền, bong bóng…).
class ChatNav {
  ChatNav._();

  static Future<void> open(BuildContext context, ChatArgs args) =>
      Navigator.pushNamed(context, '/chat', arguments: args);

  /// Khách mở chat Meow Coffee của mình.
  static Future<void> shopAsCustomer(BuildContext context, {OrderCard? attach, String draft = ''}) {
    final uid = context.read<SessionProvider>().uid;
    return open(
      context,
      ChatArgs(ref: ChatRef.shop(uid), title: 'Meow Coffee', attach: attach, draft: draft),
    );
  }

  /// NV/admin nhắn khách của một đơn (kèm sẵn thẻ đơn).
  static Future<void> shopWithCustomer(BuildContext context, Order o, {String draft = ''}) {
    final c = o.customer;
    if (c == null || c.id.isEmpty) return Future.value();
    return open(
      context,
      ChatArgs(
        ref: ChatRef.shop(c.id),
        title: c.name.isEmpty ? 'Khách hàng' : c.name,
        subtitle: c.phone,
        customer: c,
        attach: OrderCard.of(o),
        draft: draft,
      ),
    );
  }

  /// Chat shipper–khách của đơn (khách hoặc shipper mở).
  static Future<void> orderChat(BuildContext context, Order o) {
    final isShipper = context.read<SessionProvider>().isShipper;
    final shipper = o.delivery?.shipper?.name ?? '';
    return open(
      context,
      ChatArgs(
        ref: ChatRef.order(o.id),
        title: isShipper ? 'Khách hàng' : (shipper.isEmpty ? 'Shipper' : 'Shipper $shipper'),
        subtitle: o.orderCode,
      ),
    );
  }
}

/// Nút "Nhắn …" có số tin chưa đọc của cuộc chat đó.
class ChatActionButton extends StatelessWidget {
  final String label;
  final ChatRef chat;
  final VoidCallback? onPressed;

  const ChatActionButton({super.key, required this.label, required this.chat, this.onPressed});

  @override
  Widget build(BuildContext context) {
    final unread = context.select<ChatProvider, int>((c) => c.unreadOf(chat));
    return OutlinedButton.icon(
      onPressed: onPressed,
      style: OutlinedButton.styleFrom(
        foregroundColor: AppColors.brand,
        backgroundColor: AppColors.surface,
        minimumSize: const Size(0, 48),
        side: const BorderSide(color: AppColors.softBorder),
        padding: const EdgeInsets.symmetric(horizontal: 10),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
      ),
      icon: CountBadge(count: unread, child: const Icon(Icons.chat_bubble_outline_rounded, size: 20)),
      // Hai nút nằm cạnh nhau trên máy hẹp: thu chữ lại thay vì xuống dòng.
      label: FittedBox(
        fit: BoxFit.scaleDown,
        child: Text(label, style: const TextStyle(fontWeight: FontWeight.w700)),
      ),
    );
  }
}

/// Bong bóng chat nổi của khách (trên mọi tab của app khách). Có đơn đang
/// giao → cho chọn nhắn Meow Coffee hay shipper.
class CustomerChatBubble extends StatelessWidget {
  final Widget child;

  /// Phần dưới màn có nút bấm mà bong bóng không được che.
  final double bottomInset;

  const CustomerChatBubble({super.key, required this.child, this.bottomInset = 0});

  Future<void> _onTap(BuildContext context) async {
    final chats = context.read<ChatProvider>();
    final orders = chats.activeShipperOrders;
    if (orders.isEmpty) {
      await ChatNav.shopAsCustomer(context);
      return;
    }
    final uid = context.read<SessionProvider>().uid;
    final choice = await showModalBottomSheet<Object>(
      context: context,
      showDragHandle: true,
      builder: (ctx) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Padding(
              padding: EdgeInsets.fromLTRB(16, 0, 16, 8),
              child: Text('Nhắn tin với', style: TextStyle(fontSize: 16, fontWeight: FontWeight.w800)),
            ),
            ListTile(
              leading: CountBadge(
                count: chats.unreadOf(ChatRef.shop(uid)),
                child: const ShopAvatar(),
              ),
              title: const Text('Meow Coffee', style: TextStyle(fontWeight: FontWeight.w700)),
              subtitle: const Text('Đổi món, hủy đơn, hoàn tiền, góp ý…'),
              onTap: () => Navigator.pop(ctx, 'shop'),
            ),
            for (final o in orders)
              ListTile(
                leading: CountBadge(
                  count: chats.unreadOf(ChatRef.order(o.id)),
                  child: const CircleAvatar(
                    radius: 24,
                    backgroundColor: AppColors.soft,
                    child: Icon(Icons.delivery_dining_rounded, color: AppColors.brand),
                  ),
                ),
                title: Text('Shipper ${o.delivery?.shipper?.name ?? ''}',
                    style: const TextStyle(fontWeight: FontWeight.w700)),
                subtitle: Text('Đơn ${o.orderCode} · ${o.status.label} · ${formatMoney(o.total)}'),
                onTap: () => Navigator.pop(ctx, o),
              ),
          ],
        ),
      ),
    );
    if (!context.mounted || choice == null) return;
    if (choice is Order) {
      await ChatNav.orderChat(context, choice);
    } else {
      await ChatNav.shopAsCustomer(context);
    }
  }

  @override
  Widget build(BuildContext context) => _FloatingChatBubble(
        label: 'Nhắn tin',
        onTap: () => _onTap(context),
        bottomInset: bottomInset,
        child: child,
      );
}

/// Bong bóng chat nổi của NV/admin (trên cả 5 tab): số cuộc chat khách đang
/// chờ trả lời, bấm mở Hộp thư Meow Coffee. Màn dùng chung với khách (Trang
/// chủ, Sản phẩm) gọi widget này cũng không sao: khách/shipper → trả về
/// nguyên nội dung (khách đã có bong bóng riêng của CustomerShell).
class SellerChatBubble extends StatelessWidget {
  final Widget child;

  const SellerChatBubble({super.key, required this.child});

  @override
  Widget build(BuildContext context) {
    if (!context.select<SessionProvider, bool>((s) => s.isSeller)) return child;
    return _FloatingChatBubble(
      label: 'Hộp thư Meow Coffee',
      onTap: () => Navigator.pushNamed(context, '/shop_inbox'),
      child: child,
    );
  }
}

/// Bong bóng tròn kéo được, thả ra tự dính vào mép trái/phải, kèm số tin
/// chưa đọc. Vị trí được nhớ chung cho cả phiên: app NV đổi tab bằng cách
/// thay màn, nên không nhớ thì bong bóng nhảy về góc mỗi lần đổi tab.
class _FloatingChatBubble extends StatefulWidget {
  final Widget child;
  final String label;
  final VoidCallback onTap;
  final double bottomInset;

  const _FloatingChatBubble({
    required this.child,
    required this.label,
    required this.onTap,
    this.bottomInset = 0,
  });

  @override
  State<_FloatingChatBubble> createState() => _FloatingChatBubbleState();
}

class _FloatingChatBubbleState extends State<_FloatingChatBubble> {
  static const _size = 56.0;
  static const _margin = 12.0;

  /// Vị trí góc trên-trái; null = mặc định góc phải dưới.
  static Offset? _savedPos;
  bool _dragging = false;

  Offset _clamp(Offset p, Size area, EdgeInsets pad) => Offset(
        p.dx.clamp(_margin, area.width - _size - _margin),
        p.dy.clamp(pad.top + _margin, area.height - _size - _margin),
      );

  @override
  Widget build(BuildContext context) {
    final count = context.select<ChatProvider, int>((c) => c.totalUnread);
    final pad = MediaQuery.of(context).padding;
    return LayoutBuilder(
      builder: (context, box) {
        final area = Size(box.maxWidth, box.maxHeight - widget.bottomInset);
        final pos = _clamp(
          _savedPos ?? Offset(area.width - _size - _margin, area.height - _size - 20),
          area,
          pad,
        );
        return Stack(
          children: [
            Positioned.fill(child: widget.child),
            AnimatedPositioned(
              duration: _dragging ? Duration.zero : const Duration(milliseconds: 220),
              curve: Curves.easeOut,
              left: pos.dx,
              top: pos.dy,
              child: GestureDetector(
                onPanStart: (_) => setState(() {
                  _dragging = true;
                  _savedPos = pos;
                }),
                onPanUpdate: (d) =>
                    setState(() => _savedPos = _clamp((_savedPos ?? pos) + d.delta, area, pad)),
                onPanEnd: (_) => setState(() {
                  _dragging = false;
                  final p = _savedPos ?? pos;
                  // Dính vào mép gần hơn cho khỏi che nội dung.
                  final left = p.dx + _size / 2 < area.width / 2;
                  _savedPos = Offset(left ? _margin : area.width - _size - _margin, p.dy);
                }),
                onTap: widget.onTap,
                child: Semantics(
                  button: true,
                  label: widget.label,
                  child: Tooltip(
                    message: widget.label,
                    child: CountBadge(
                      count: count,
                      child: Container(
                        width: _size,
                        height: _size,
                        decoration: const BoxDecoration(
                          // Nền đậm, viền trắng: nổi trên cả mảng trắng, nền kem và ảnh món.
                          color: AppColors.brand,
                          shape: BoxShape.circle,
                          border: Border.fromBorderSide(
                            BorderSide(color: Colors.white, width: 3),
                          ),
                          boxShadow: [
                            BoxShadow(
                              color: Color(0x595A3E1E),
                              blurRadius: 12,
                              offset: Offset(0, 4),
                            ),
                          ],
                        ),
                        child: const Icon(Icons.chat_rounded, color: Colors.white, size: 25),
                      ),
                    ),
                  ),
                ),
              ),
            ),
          ],
        );
      },
    );
  }
}
