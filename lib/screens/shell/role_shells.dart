import 'dart:async';

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../models/shipper_status.dart';
import '../../providers/customer_cart_provider.dart';
import '../../providers/session_provider.dart';
import '../../services/shipper_service.dart';
import '../../widgets/chat_buttons.dart';
import '../../widgets/meow_glyphs.dart';
import '../../widgets/meow_nav_bar.dart';
import '../home/home_screen.dart';
import '../online/customer_cart_screen.dart';
import '../online/my_orders_screen.dart';
import '../product/product_screen.dart';
import '../shipper/offer_dialog.dart';
import '../shipper/shipper_home_screen.dart';
import '../shipper/shipper_history_screen.dart';
import 'account_screen.dart';

/// Khung app khách: Trang chủ · Thực đơn · Giỏ · Đơn của tôi · Tài khoản.
class CustomerShell extends StatefulWidget {
  const CustomerShell({super.key});

  @override
  State<CustomerShell> createState() => _CustomerShellState();
}

class _CustomerShellState extends State<CustomerShell> {
  int _index = 0;

  @override
  Widget build(BuildContext context) {
    final cartCount = context.select<CustomerCartProvider, int>((c) => c.totalItems);
    final pages = <Widget>[
      const HomeScreen(),
      const ProductScreen(),
      CustomerCartScreen(onBrowseMenu: () => setState(() => _index = 1)),
      const MyOrdersScreen(),
      const AccountScreen(),
    ];
    return Scaffold(
      // Bong bóng chat nổi (bước 10): Meow Coffee + shipper của đơn đang giao.
      body: CustomerChatBubble(
        bottomInset: _index == 2 && cartCount > 0
            ? CustomerCartScreen.checkoutBarHeight
            : 0,
        child: IndexedStack(index: _index, children: pages),
      ),
      bottomNavigationBar: MeowNavBar(
        selectedIndex: _index,
        onSelected: (i) => setState(() => _index = i),
        centerIndex: 2,
        items: [
          const MeowNavItem.glyph(MeowGlyph.shop, 'Trang chủ'),
          const MeowNavItem.glyph(MeowGlyph.cup, 'Thực đơn'),
          MeowNavItem(Icons.shopping_bag_outlined, Icons.shopping_bag_rounded, 'Giỏ', badge: cartCount),
          const MeowNavItem(Icons.receipt_long_outlined, Icons.receipt_long_rounded, 'Đơn'),
          const MeowNavItem(Icons.person_outline_rounded, Icons.person_rounded, 'Tài khoản'),
        ],
      ),
    );
  }
}

/// Khung app shipper: Giao hàng (ca, GPS, đơn đang giữ) · Lịch sử · Tài khoản.
/// Lời mời giao đơn (bước 9) bật lên toàn màn hình ở mọi tab.
class ShipperShell extends StatefulWidget {
  const ShipperShell({super.key});

  @override
  State<ShipperShell> createState() => _ShipperShellState();
}

class _ShipperShellState extends State<ShipperShell> {
  int _index = 0;
  StreamSubscription<ShipperStatus>? _sub;
  String? _shownOfferId;

  static const _pages = <Widget>[
    ShipperHomeScreen(),
    ShipperHistoryScreen(),
    AccountScreen(),
  ];

  @override
  void initState() {
    super.initState();
    // Lời mời giao đơn hiện toàn màn hình dù đang ở tab nào (bước 9).
    final uid = context.read<SessionProvider>().uid;
    _sub = ShipperService.watchMine(uid).listen(_onStatus, onError: (Object e) {
      debugPrint('ShipperShell status error: $e');
    });
  }

  @override
  void dispose() {
    _sub?.cancel();
    super.dispose();
  }

  Future<void> _onStatus(ShipperStatus s) async {
    final offer = s.liveOffer(DateTime.now());
    if (offer == null || offer.offerId == _shownOfferId || !mounted) return;
    _shownOfferId = offer.offerId;
    final accepted = await showOfferDialog(context, offer);
    if (accepted && mounted) {
      setState(() => _index = 0);
      Navigator.of(context).pushNamed('/shipper_order', arguments: offer.orderId);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: IndexedStack(index: _index, children: _pages),
      bottomNavigationBar: MeowNavBar(
        selectedIndex: _index,
        onSelected: (i) => setState(() => _index = i),
        items: const [
          MeowNavItem(Icons.delivery_dining_outlined, Icons.delivery_dining, 'Giao hàng'),
          MeowNavItem(Icons.history_outlined, Icons.history_rounded, 'Lịch sử'),
          MeowNavItem(Icons.person_outline_rounded, Icons.person_rounded, 'Tài khoản'),
        ],
      ),
    );
  }
}
