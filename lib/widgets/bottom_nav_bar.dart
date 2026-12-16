import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../core/tab_route.dart';
import '../providers/cart_provider.dart';
import '../providers/online_orders_provider.dart';
import 'meow_glyphs.dart';
import 'meow_nav_bar.dart';

class BottomNavBar extends StatelessWidget {
  final int currentIndex;

  const BottomNavBar({
    super.key,
    required this.currentIndex,
  });

  static const List<String> _routes = [
    '/home',
    '/product',
    '/cart',
    '/online_orders',
    '/profile',
  ];

  void _onTap(BuildContext context, int index) {
    if (index == currentIndex) return;
    Navigator.pushReplacementNamed(context, _routes[index], arguments: const TabSwitch());
  }

  @override
  Widget build(BuildContext context) {
    final cartCount =
        context.select<CartProvider, int>((cart) => cart.totalItems);
    final pendingOnline =
        context.select<OnlineOrdersProvider, int>((o) => o.pendingCount);

    return MeowNavBar(
      selectedIndex: currentIndex,
      onSelected: (i) => _onTap(context, i),
      centerIndex: 2,
      items: [
        const MeowNavItem.glyph(MeowGlyph.shop, 'Trang chủ'),
        const MeowNavItem.glyph(MeowGlyph.cup, 'Sản phẩm'),
        MeowNavItem(Icons.shopping_bag_outlined, Icons.shopping_bag_rounded, 'Giỏ hàng', badge: cartCount),
        MeowNavItem(Icons.delivery_dining_outlined, Icons.delivery_dining_rounded, 'Đơn online', badge: pendingOnline),
        const MeowNavItem(Icons.person_outline_rounded, Icons.person_rounded, 'Tài khoản'),
      ],
    );
  }
}
