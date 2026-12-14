import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';

import '../theme/app_theme.dart';
import 'meow_glyphs.dart';

class MeowNavItem {
  final IconData? icon;
  final IconData? selectedIcon;

  /// Biểu tượng vẽ riêng, thay cho [icon] / [selectedIcon].
  final MeowGlyph? glyph;
  final String label;

  /// Số trên biểu tượng; 0 = không hiện.
  final int badge;

  const MeowNavItem(
    IconData this.icon,
    IconData this.selectedIcon,
    this.label, {
    this.badge = 0,
  }) : glyph = null;

  const MeowNavItem.glyph(MeowGlyph this.glyph, this.label, {this.badge = 0})
      : icon = null,
        selectedIcon = null;
}

/// Thanh điều hướng dưới của mọi vai trò, kiểu app Phê La: nền trắng bo hai góc trên, hơi vồng lên ở giữa,
/// mục giữa ([centerIndex]) là nút tròn màu tối nhô lên khỏi thanh.
/// Phần nhô lên ([overhang]) đè lên nội dung phía trên, không chiếm chỗ của nội dung.
class MeowNavBar extends StatelessWidget {
  static const overhang = 24.0;
  static const _height = 62.0;
  static const _circle = 54.0;

  final int selectedIndex;
  final ValueChanged<int> onSelected;
  final List<MeowNavItem> items;

  /// null = thanh phẳng, không có nút tròn (shipper).
  final int? centerIndex;

  const MeowNavBar({
    super.key,
    required this.selectedIndex,
    required this.onSelected,
    required this.items,
    this.centerIndex,
  });

  @override
  Widget build(BuildContext context) {
    final safeBottom = MediaQuery.viewPaddingOf(context).bottom;
    return _Overhang(
      overhang: overhang,
      child: MediaQuery.withClampedTextScaling(
        maxScaleFactor: 1.3,
        child: Material(
          type: MaterialType.transparency,
          child: CustomPaint(
            painter: _BarPainter(notch: centerIndex != null),
            child: SizedBox(
              height: overhang + _height + safeBottom,
              child: Padding(
                padding: EdgeInsets.only(bottom: safeBottom),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    for (final (i, item) in items.indexed)
                      Expanded(child: _item(i, item)),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }

  Widget _item(int i, MeowNavItem item) {
    final selected = i == selectedIndex;
    final center = i == centerIndex;
    final color = selected ? AppColors.brand : AppColors.ink;
    final iconColor = center ? AppColors.navGold : color;
    final icon = Badge(
      isLabelVisible: item.badge > 0,
      backgroundColor: AppColors.danger,
      label: Text(item.badge > 99 ? '99+' : '${item.badge}'),
      child: item.glyph != null
          ? MeowGlyphIcon(
              item.glyph!,
              size: 25,
              color: iconColor,
              filled: selected,
            )
          : Icon(
              selected ? item.selectedIcon : item.icon,
              size: 25,
              color: iconColor,
            ),
    );
    final label = Padding(
      padding: const EdgeInsets.fromLTRB(2, 0, 2, 8),
      child: FittedBox(
        fit: BoxFit.scaleDown,
        child: Text(
          item.label,
          style: TextStyle(
            fontSize: 12,
            height: 1.3,
            letterSpacing: -0.2,
            fontWeight: selected ? FontWeight.w700 : FontWeight.w500,
            color: color,
          ),
        ),
      ),
    );
    return Semantics(
      button: true,
      selected: selected,
      child: GestureDetector(
        behavior: HitTestBehavior.opaque,
        onTap: () => onSelected(i),
        child: Column(
          children: [
            if (center)
              Container(
                width: _circle,
                height: _circle,
                decoration: const BoxDecoration(
                  color: AppColors.navCircle,
                  shape: BoxShape.circle,
                  boxShadow: AppColors.cardShadow,
                ),
                alignment: Alignment.center,
                child: icon,
              )
            else
              Padding(
                padding: const EdgeInsets.only(top: overhang + 11),
                child: icon,
              ),
            const Spacer(),
            label,
          ],
        ),
      ),
    );
  }
}

class _BarPainter extends CustomPainter {
  final bool notch;

  const _BarPainter({required this.notch});

  @override
  void paint(Canvas canvas, Size size) {
    const side = MeowNavBar.overhang; // mép trên ở hai bên
    const peak = side - 9; // mép trên sát nút tròn
    const corner = 18.0;
    const shoulder = 12.0;
    const cy = MeowNavBar._circle / 2;
    const r = cy + 4; // khe hở quanh nút tròn
    final w = size.width;
    final cx = w / 2;

    final path = Path()
      ..moveTo(0, side + corner)
      ..quadraticBezierTo(0, side, corner, side - 1);
    if (notch) {
      path
        ..lineTo(cx - r - shoulder, peak)
        ..quadraticBezierTo(cx - r, peak, cx - r, cy)
        ..arcToPoint(
          Offset(cx + r, cy),
          radius: const Radius.circular(r),
          clockwise: false,
        )
        ..quadraticBezierTo(cx + r, peak, cx + r + shoulder, peak);
    }
    path
      ..lineTo(w - corner, side - 1)
      ..quadraticBezierTo(w, side, w, side + corner)
      ..lineTo(w, size.height)
      ..lineTo(0, size.height)
      ..close();

    canvas
      ..drawPath(
        path.shift(const Offset(0, -2)),
        Paint()
          ..color = const Color(0x2E5A3E1E)
          ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 6),
      )
      ..drawPath(path, Paint()..color = AppColors.surface);
  }

  @override
  bool shouldRepaint(_BarPainter old) => old.notch != notch;
}

/// Cho [child] nhô lên trên khung bố cục [overhang] điểm ảnh mà phần nhô vẫn bấm được.
class _Overhang extends SingleChildRenderObjectWidget {
  final double overhang;

  const _Overhang({required this.overhang, required super.child});

  @override
  RenderObject createRenderObject(BuildContext context) =>
      _RenderOverhang(overhang);

  @override
  void updateRenderObject(BuildContext context, _RenderOverhang renderObject) {
    if (renderObject.overhang != overhang) {
      renderObject
        ..overhang = overhang
        ..markNeedsLayout();
    }
  }
}

class _RenderOverhang extends RenderShiftedBox {
  double overhang;

  _RenderOverhang(this.overhang) : super(null);

  @override
  void performLayout() {
    final child = this.child!;
    child.layout(
      BoxConstraints.tightFor(width: constraints.maxWidth),
      parentUsesSize: true,
    );
    (child.parentData! as BoxParentData).offset = Offset(0, -overhang);
    size = constraints.constrain(
      Size(child.size.width, child.size.height - overhang),
    );
  }

  @override
  bool hitTest(BoxHitTestResult result, {required Offset position}) {
    final p = position;
    if (p.dx < 0 || p.dx >= size.width || p.dy >= size.height) return false;
    if (p.dy < 0) {
      // Phần nhô lên: chỉ nút tròn nhận chạm, chỗ khác để nội dung bên dưới nhận.
      const r = MeowNavBar._circle / 2;
      final center = Offset(size.width / 2, r - overhang);
      if ((p - center).distance > r) return false;
    }
    if (!hitTestChildren(result, position: p)) return false;
    result.add(BoxHitTestEntry(this, p));
    return true;
  }
}
