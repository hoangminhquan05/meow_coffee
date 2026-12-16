import 'package:flutter/material.dart';

/// Gắn vào `arguments` khi đổi tab ở thanh dưới của nhân viên / admin
/// (Trang chủ, Sản phẩm, Giỏ hàng, Đơn online, Tài khoản).
///
/// Mỗi tab ở đó là một trang riêng (`pushReplacementNamed`), nên đổi tab bị
/// trượt như mở trang mới. Có dấu này thì trang tab hiện ngay, không hiệu ứng,
/// giống app khách (các tab nằm trong `IndexedStack`, bấm là đổi).
class TabSwitch {
  const TabSwitch();
}

/// Trang đổi tab: như [MaterialPageRoute] (vẫn có nền họa tiết của theme)
/// nhưng không có thời gian chuyển cảnh.
class TabPageRoute<T> extends MaterialPageRoute<T> {
  TabPageRoute({required super.builder, super.settings});

  @override
  Duration get transitionDuration => Duration.zero;

  @override
  Duration get reverseTransitionDuration => Duration.zero;
}

/// Bọc `onGenerateRoute`: lần mở trang có [TabSwitch] thì dùng [TabPageRoute].
Route<dynamic>? tabAwareRoute(
  RouteSettings settings,
  Route<dynamic>? Function(RouteSettings settings) build,
) {
  final route = build(settings);
  if (settings.arguments is TabSwitch && route is MaterialPageRoute) {
    return TabPageRoute<dynamic>(builder: route.builder, settings: route.settings);
  }
  return route;
}
