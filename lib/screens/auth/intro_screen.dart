import 'dart:async';
import 'dart:math' as math;
import 'dart:ui' show PointerDeviceKind;

import 'package:flutter/material.dart';

import '../../config/env_config.dart';
import '../../theme/app_theme.dart';
import '../../widgets/meow_glyphs.dart';
import '../../widgets/meow_nav_bar.dart';
import '../../widgets/meow_ui.dart';

/// Màn giới thiệu, hiện mỗi lần mở app khi chưa đăng nhập (xem StartupScreen), trước màn đăng nhập.
class IntroScreen extends StatefulWidget {
  const IntroScreen({super.key});

  @override
  State<IntroScreen> createState() => _IntroScreenState();
}

class _IntroPage {
  final String title;
  final String text;
  final Widget art;

  const _IntroPage(this.title, this.text, this.art);
}

class _IntroScreenState extends State<IntroScreen> {
  final _controller = PageController();
  Timer? _timer;
  int _index = 0;

  final _pages = [
    const _IntroPage(
      'Đặt món nhanh chóng',
      'Chọn món, chọn size và đặt hàng chỉ với vài lần chạm. Meow Coffee luôn sẵn sàng phục vụ bạn.',
      _OrderArt(),
    ),
    const _IntroPage(
      'Thanh toán dễ dàng',
      'Quét mã VietQR bằng ứng dụng ngân hàng, hoặc trả tiền mặt khi nhận hàng.',
      _PaymentArt(),
    ),
    const _IntroPage(
      'Theo dõi đơn tận nơi',
      'Xem shipper đang ở đâu ngay trên bản đồ và nhắn tin trực tiếp khi cần.',
      _DeliveryArt(),
    ),
    // Chỉ giới thiệu trợ lý khi bản app này có bật trợ lý.
    if (EnvConfig.chatbotDemo)
      const _IntroPage(
        'Trợ lý AI gợi ý món',
        'Chưa biết uống gì? Hỏi trợ lý của Meow để được gợi ý món hợp với bạn.',
        _AssistantArt(),
      ),
  ];

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _schedule();
  }

  @override
  void dispose() {
    _timer?.cancel();
    _controller.dispose();
    super.dispose();
  }

  /// Tự sang trang sau 4 giây, dừng ở trang cuối. Máy bật "giảm chuyển động" thì không tự chạy.
  void _schedule() {
    _timer?.cancel();
    if (_index >= _pages.length - 1 || MediaQuery.disableAnimationsOf(context)) {
      return;
    }
    _timer = Timer(const Duration(seconds: 4), () => _goTo(_index + 1));
  }

  void _goTo(int page) {
    if (!_controller.hasClients || page < 0 || page >= _pages.length) return;
    _controller.animateToPage(
      page,
      duration: const Duration(milliseconds: 350),
      curve: Curves.easeInOut,
    );
  }

  void _login() => Navigator.pushReplacementNamed(context, '/login');

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: LayoutBuilder(
          builder: (context, box) => Column(
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(16, 12, 8, 0),
                child: Row(
                  children: [
                    const MeowLogo(size: 40),
                    const SizedBox(width: 10),
                    const Expanded(
                      child: Text(
                        'Meow Coffee',
                        style: TextStyle(
                          fontSize: 18,
                          fontWeight: FontWeight.w800,
                          color: AppColors.ink,
                          letterSpacing: -0.4,
                        ),
                      ),
                    ),
                    TextButton(
                      onPressed: _login,
                      child: const Text(
                        'Bỏ qua',
                        style: TextStyle(
                          fontSize: 15,
                          fontWeight: FontWeight.w700,
                          color: AppColors.brand,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
              Expanded(
                child: ScrollConfiguration(
                  // Web: cho kéo bằng chuột như vuốt tay.
                  behavior: ScrollConfiguration.of(context).copyWith(
                    dragDevices: PointerDeviceKind.values.toSet(),
                    scrollbars: false,
                  ),
                  child: PageView(
                    controller: _controller,
                    onPageChanged: (i) {
                      setState(() => _index = i);
                      _schedule();
                    },
                    children: [
                      for (final p in _pages)
                        ExcludeSemantics(
                          child: Padding(
                            padding: const EdgeInsets.fromLTRB(16, 12, 16, 16),
                            child: Center(
                              child: FittedBox(
                                child: SizedBox(
                                  width: _artSize.width,
                                  height: _artSize.height,
                                  child: p.art,
                                ),
                              ),
                            ),
                          ),
                        ),
                    ],
                  ),
                ),
              ),
              ConstrainedBox(
                constraints: BoxConstraints(maxHeight: box.maxHeight * 0.6),
                child: _bottomSheet(context),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _bottomSheet(BuildContext context) {
    final page = _pages[_index];
    return GestureDetector(
      // Vuốt trên phần chữ cũng sang trang.
      onHorizontalDragEnd: (d) {
        final v = d.primaryVelocity ?? 0;
        if (v.abs() > 100) _goTo(_index + (v < 0 ? 1 : -1));
      },
      child: Container(
        width: double.infinity,
        decoration: const BoxDecoration(
          color: AppColors.surface,
          borderRadius: BorderRadius.vertical(top: Radius.circular(28)),
          boxShadow: AppColors.cardShadow,
        ),
        child: SingleChildScrollView(
          padding: EdgeInsets.fromLTRB(
            20,
            16,
            20,
            20 + MediaQuery.paddingOf(context).bottom,
          ),
          child: Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 440),
              child: Column(
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      for (var i = 0; i < _pages.length; i++)
                        Semantics(
                          button: true,
                          selected: i == _index,
                          label: 'Trang ${i + 1}',
                          child: GestureDetector(
                            behavior: HitTestBehavior.opaque,
                            onTap: () => _goTo(i),
                            child: Padding(
                              padding: const EdgeInsets.symmetric(
                                horizontal: 3,
                                vertical: 10,
                              ),
                              child: AnimatedContainer(
                                duration: const Duration(milliseconds: 200),
                                width: 22,
                                height: 5,
                                decoration: BoxDecoration(
                                  color: i == _index
                                      ? AppColors.action
                                      : AppColors.softBorder,
                                  borderRadius: BorderRadius.circular(999),
                                ),
                              ),
                            ),
                          ),
                        ),
                    ],
                  ),
                  const SizedBox(height: 10),
                  Text(
                    page.title,
                    textAlign: TextAlign.center,
                    style: const TextStyle(
                      fontSize: 22,
                      height: 1.3,
                      fontWeight: FontWeight.w800,
                      color: AppColors.ink,
                      letterSpacing: -0.4,
                    ),
                  ),
                  const SizedBox(height: 8),
                  // Luôn chừa 3 dòng để nút không nhảy khi sang trang.
                  ConstrainedBox(
                    constraints: BoxConstraints(
                      minHeight: MediaQuery.textScalerOf(context).scale(66),
                    ),
                    child: Text(
                      page.text,
                      textAlign: TextAlign.center,
                      style: const TextStyle(
                        fontSize: 14.5,
                        height: 1.5,
                        color: AppColors.muted,
                      ),
                    ),
                  ),
                  const SizedBox(height: 18),
                  MeowPrimaryButton(label: 'Đăng nhập', onPressed: _login),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

// Các hình minh họa vẽ trên khung cố định rồi thu phóng theo màn hình.
const _artSize = Size(340, 330);

const _artShadow = [
  BoxShadow(color: Color(0x245A3E1E), blurRadius: 18, offset: Offset(0, 8)),
];

/// Khối trắng tròn hoặc vuông bo góc, có bóng.
class _Tile extends StatelessWidget {
  final double size;
  final bool circle;
  final double angle;
  final Widget child;

  const _Tile({
    required this.size,
    required this.child,
    this.circle = false,
    this.angle = 0,
  });

  @override
  Widget build(BuildContext context) => Transform.rotate(
        angle: angle,
        child: Container(
          width: size,
          height: size,
          alignment: Alignment.center,
          clipBehavior: Clip.antiAlias,
          decoration: BoxDecoration(
            color: AppColors.surface,
            shape: circle ? BoxShape.circle : BoxShape.rectangle,
            borderRadius: circle ? null : BorderRadius.circular(size * 0.16),
            boxShadow: _artShadow,
          ),
          child: child,
        ),
      );
}

Widget _photo(String asset) => Image.asset(
      asset,
      width: double.infinity,
      height: double.infinity,
      fit: BoxFit.cover,
    );

class _OrderArt extends StatelessWidget {
  const _OrderArt();

  static const _nav = [
    MeowNavItem.glyph(MeowGlyph.shop, 'Trang chủ'),
    MeowNavItem.glyph(MeowGlyph.cup, 'Thực đơn'),
    MeowNavItem(Icons.shopping_bag_outlined, Icons.shopping_bag_rounded, 'Giỏ'),
    MeowNavItem(Icons.receipt_long_outlined, Icons.receipt_long_rounded, 'Đơn'),
    MeowNavItem(Icons.person_outline_rounded, Icons.person_rounded, 'Tài khoản'),
  ];

  @override
  Widget build(BuildContext context) => Stack(
        children: [
          const Positioned.fill(child: CustomPaint(painter: _OrderLines())),
          const Positioned(
            left: 48,
            top: 14,
            child: _Tile(
              size: 76,
              circle: true,
              child: Icon(Icons.local_cafe_outlined, size: 38, color: AppColors.latte),
            ),
          ),
          Positioned(
            right: 34,
            top: 4,
            child: _Tile(size: 106, child: _photo('assets/images/cafe_den.jpg')),
          ),
          Positioned(
            left: 34,
            top: 110,
            child: _Tile(size: 106, child: _photo('assets/images/cafe_matcha.jpg')),
          ),
          const Positioned(
            right: 48,
            top: 130,
            child: _Tile(
              size: 76,
              circle: true,
              child: Icon(Icons.delivery_dining_rounded, size: 42, color: AppColors.latte),
            ),
          ),
          // Thanh điều hướng thật của app, chỉ để ngắm.
          Positioned(
            left: 6,
            right: 6,
            bottom: 6,
            child: IgnorePointer(
              child: MediaQuery.removeViewPadding(
                context: context,
                removeBottom: true,
                child: MediaQuery.withNoTextScaling(
                  child: ClipRRect(
                    borderRadius: const BorderRadius.vertical(bottom: Radius.circular(20)),
                    child: Padding(
                      padding: const EdgeInsets.only(top: MeowNavBar.overhang + 8),
                      child: MeowNavBar(
                        selectedIndex: 1,
                        onSelected: (_) {},
                        centerIndex: 2,
                        items: _nav,
                      ),
                    ),
                  ),
                ),
              ),
            ),
          ),
        ],
      );
}

class _PaymentArt extends StatelessWidget {
  const _PaymentArt();

  Widget _card(IconData icon, String label) => _Tile(
        size: 92,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 40, color: AppColors.latte),
            const SizedBox(height: 4),
            Text(
              label,
              textScaler: TextScaler.noScaling,
              style: const TextStyle(
                fontSize: 12,
                fontWeight: FontWeight.w700,
                color: AppColors.ink,
              ),
            ),
          ],
        ),
      );

  @override
  Widget build(BuildContext context) => Stack(
        children: [
          const Positioned.fill(child: CustomPaint(painter: _PaymentRing())),
          const Positioned(
            left: 154,
            top: 148,
            child: Icon(Icons.currency_exchange_rounded, size: 34, color: AppColors.latte),
          ),
          Positioned(left: 124, top: 34, child: _card(Icons.qr_code_2_rounded, 'VietQR')),
          Positioned(left: 8, top: 118, child: _card(Icons.account_balance_rounded, 'Ngân hàng')),
          Positioned(right: 8, top: 132, child: _card(Icons.payments_outlined, 'Tiền mặt')),
          Positioned(left: 138, top: 210, child: _card(Icons.receipt_long_rounded, 'Hóa đơn')),
          const Positioned(
            left: 44,
            top: 26,
            child: _Tile(
              size: 48,
              angle: -0.22,
              child: Icon(Icons.phone_iphone_rounded, size: 26, color: AppColors.brand),
            ),
          ),
          const Positioned(
            right: 30,
            top: 46,
            child: _Tile(
              size: 48,
              angle: 0.3,
              child: Icon(Icons.verified_user_rounded, size: 26, color: AppColors.tag),
            ),
          ),
          const Positioned(
            left: 56,
            bottom: 34,
            child: _Tile(
              size: 48,
              angle: -0.2,
              child: Icon(Icons.check_circle_rounded, size: 28, color: AppColors.success),
            ),
          ),
        ],
      );
}

class _DeliveryArt extends StatelessWidget {
  const _DeliveryArt();

  @override
  Widget build(BuildContext context) => Stack(
        children: [
          Positioned(
            left: 20,
            top: 16,
            child: Container(
              width: 300,
              height: 236,
              clipBehavior: Clip.antiAlias,
              decoration: BoxDecoration(
                color: AppColors.surface,
                borderRadius: BorderRadius.circular(24),
                border: Border.all(color: AppColors.surface, width: 6),
                boxShadow: _artShadow,
              ),
              child: const CustomPaint(painter: _MapPainter()),
            ),
          ),
          const Positioned(left: 46, top: 140, child: MeowLogo(size: 52)),
          const Positioned(
            left: 228,
            top: 40,
            child: Icon(Icons.location_on_rounded, size: 52, color: AppColors.danger),
          ),
          const Positioned(
            left: 140,
            top: 96,
            child: _Tile(
              size: 66,
              circle: true,
              child: Icon(Icons.delivery_dining_rounded, size: 38, color: AppColors.brand),
            ),
          ),
          Positioned(
            left: 44,
            right: 44,
            bottom: 26,
            child: Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: AppColors.surface,
                borderRadius: BorderRadius.circular(18),
                boxShadow: _artShadow,
              ),
              child: const Row(
                children: [
                  Icon(Icons.local_shipping_outlined, color: AppColors.brand, size: 26),
                  SizedBox(width: 10),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          'Đơn đang được giao',
                          textScaler: TextScaler.noScaling,
                          style: TextStyle(
                            fontSize: 13.5,
                            fontWeight: FontWeight.w700,
                            color: AppColors.ink,
                          ),
                        ),
                        Text(
                          'Shipper đang tới chỗ bạn',
                          textScaler: TextScaler.noScaling,
                          style: TextStyle(fontSize: 11.5, color: AppColors.muted),
                        ),
                      ],
                    ),
                  ),
                  Icon(Icons.chat_rounded, color: AppColors.latte, size: 22),
                ],
              ),
            ),
          ),
        ],
      );
}

class _AssistantArt extends StatelessWidget {
  const _AssistantArt();

  static const _text = TextStyle(fontSize: 13.5, height: 1.4, color: AppColors.ink);

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.symmetric(horizontal: 14),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Align(
              alignment: Alignment.centerRight,
              child: Container(
                padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
                decoration: const BoxDecoration(
                  color: AppColors.action,
                  borderRadius: BorderRadius.only(
                    topLeft: Radius.circular(18),
                    topRight: Radius.circular(18),
                    bottomLeft: Radius.circular(18),
                    bottomRight: Radius.circular(4),
                  ),
                  boxShadow: _artShadow,
                ),
                child: Text(
                  'Trời nóng uống gì cho mát?',
                  textScaler: TextScaler.noScaling,
                  style: _text.copyWith(color: Colors.white),
                ),
              ),
            ),
            const SizedBox(height: 18),
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const MeowLogo(size: 44),
                const SizedBox(width: 10),
                Expanded(
                  child: Container(
                    padding: const EdgeInsets.all(14),
                    decoration: const BoxDecoration(
                      color: AppColors.surface,
                      borderRadius: BorderRadius.only(
                        topLeft: Radius.circular(4),
                        topRight: Radius.circular(18),
                        bottomLeft: Radius.circular(18),
                        bottomRight: Radius.circular(18),
                      ),
                      boxShadow: _artShadow,
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Text(
                          'Meow gợi ý một ly matcha đá mát lạnh nhé!',
                          textScaler: TextScaler.noScaling,
                          style: _text,
                        ),
                        const SizedBox(height: 10),
                        ClipRRect(
                          borderRadius: BorderRadius.circular(12),
                          child: SizedBox(
                            height: 110,
                            child: _photo('assets/images/cafe_matcha.jpg'),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ],
            ),
          ],
        ),
      );
}

Paint _stroke(Color color, double width) => Paint()
  ..color = color
  ..style = PaintingStyle.stroke
  ..strokeWidth = width
  ..strokeCap = StrokeCap.round
  ..strokeJoin = StrokeJoin.round;

/// Hai mũi tên vẽ tay nối các hình ở trang đặt món.
class _OrderLines extends CustomPainter {
  const _OrderLines();

  @override
  void paint(Canvas canvas, Size size) {
    final p = _stroke(AppColors.latte, 2);
    canvas
      ..drawPath(
        Path()
          ..moveTo(186, 46)
          ..cubicTo(166, 40, 160, 14, 170, 14)
          ..cubicTo(182, 14, 170, 46, 144, 56)
          ..moveTo(146, 46)
          ..lineTo(143, 57)
          ..lineTo(155, 58),
        p,
      )
      ..drawPath(
        Path()
          ..moveTo(142, 182)
          ..cubicTo(166, 168, 190, 176, 186, 160)
          ..cubicTo(184, 148, 172, 152, 174, 162)
          ..cubicTo(176, 176, 196, 186, 206, 170)
          ..moveTo(196, 170)
          ..lineTo(207, 168)
          ..lineTo(210, 179),
        p,
      );
  }

  @override
  bool shouldRepaint(_OrderLines old) => false;
}

/// Vòng elip nét cọ sau các thẻ thanh toán.
class _PaymentRing extends CustomPainter {
  const _PaymentRing();

  @override
  void paint(Canvas canvas, Size size) {
    canvas
      ..translate(171, 166)
      ..rotate(-0.28);
    final rect = Rect.fromCenter(center: Offset.zero, width: 236, height: 124);
    canvas
      ..drawArc(rect, 0, 2 * math.pi, false, _stroke(const Color(0xFFDDBB93), 7))
      ..drawArc(rect.inflate(7), -1.9, 1.2, false, _stroke(const Color(0xFFDDBB93), 4));
  }

  @override
  bool shouldRepaint(_PaymentRing old) => false;
}

/// Bản đồ minh họa: khu nhà, đường, tuyến giao hàng nét đứt.
class _MapPainter extends CustomPainter {
  const _MapPainter();

  @override
  void paint(Canvas canvas, Size size) {
    canvas.drawRect(Offset.zero & size, Paint()..color = const Color(0xFFF3E7D2));
    final park = Paint()..color = const Color(0xFFDDE2BE);
    canvas
      ..drawRRect(
        RRect.fromRectAndRadius(const Rect.fromLTWH(14, 14, 78, 62), const Radius.circular(12)),
        park,
      )
      ..drawRRect(
        RRect.fromRectAndRadius(const Rect.fromLTWH(196, 130, 92, 60), const Radius.circular(12)),
        park,
      );
    final road = _stroke(Colors.white, 13);
    canvas
      ..drawLine(const Offset(108, -10), const Offset(92, 250), road)
      ..drawLine(const Offset(184, -10), const Offset(176, 250), road)
      ..drawLine(const Offset(-10, 100), const Offset(310, 84), road)
      ..drawLine(const Offset(-10, 200), const Offset(310, 206), road);

    final route = Path()
      ..moveTo(46, 150)
      ..cubicTo(70, 190, 96, 150, 100, 124)
      ..cubicTo(106, 84, 160, 110, 180, 84)
      ..cubicTo(198, 60, 214, 92, 228, 68);
    final paint = _stroke(AppColors.brand, 4);
    for (final m in route.computeMetrics()) {
      for (var d = 0.0; d < m.length; d += 13) {
        canvas.drawPath(m.extractPath(d, d + 6), paint);
      }
    }
  }

  @override
  bool shouldRepaint(_MapPainter old) => false;
}
