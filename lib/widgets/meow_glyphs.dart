import 'package:flutter/material.dart';

/// Biểu tượng vẽ riêng của quán (không có trong Material Icons).
enum MeowGlyph {
  /// Thanh dưới: quầy hàng có mái che (Trang chủ) và ly mang đi có ống hút (Thực đơn).
  shop(24),
  cup(24),

  /// Ngọn lửa cạnh "Món bán chạy", màu có sẵn.
  fire(32);

  /// Cạnh của khung vẽ gốc.
  final double grid;
  const MeowGlyph(this.grid);
}

class MeowGlyphIcon extends StatelessWidget {
  final MeowGlyph glyph;
  final double size;

  /// Chỉ dùng cho hình một màu của thanh dưới ([MeowGlyph.shop], [MeowGlyph.cup]).
  final Color color;
  final bool filled;

  const MeowGlyphIcon(
    this.glyph, {
    super.key,
    this.size = 24,
    this.color = Colors.black,
    this.filled = false,
  });

  @override
  Widget build(BuildContext context) => CustomPaint(
        size: Size.square(size),
        painter: _GlyphPainter(glyph, color, filled),
      );
}

class _GlyphPainter extends CustomPainter {
  final MeowGlyph glyph;
  final Color color;
  final bool filled;

  const _GlyphPainter(this.glyph, this.color, this.filled);

  @override
  void paint(Canvas canvas, Size size) {
    canvas.scale(size.width / glyph.grid);
    switch (glyph) {
      case MeowGlyph.shop:
        _shop(canvas);
      case MeowGlyph.cup:
        _cup(canvas);
      case MeowGlyph.fire:
        _fire(canvas);
    }
  }

  Paint _line(Color c, double width) => Paint()
    ..color = c
    ..style = PaintingStyle.stroke
    ..strokeWidth = width
    ..strokeCap = StrokeCap.round
    ..strokeJoin = StrokeJoin.round;

  Paint _fill(Color c) => Paint()..color = c;

  // ---------------------------------------------------------------- Thanh dưới

  void _shop(Canvas canvas) {
    final line = _line(color, 1.9);
    final awning = Path()
      ..moveTo(6.2, 3)
      ..lineTo(17.8, 3)
      ..lineTo(21, 8.4)
      ..cubicTo(22.6, 12.4, 17, 14.6, 15.1, 10.6)
      ..cubicTo(14, 13.6, 10, 13.6, 8.9, 10.6)
      ..cubicTo(7, 14.6, 1.4, 12.4, 3, 8.4)
      ..close();
    if (filled) {
      final body = Path()
        ..moveTo(4.4, 12)
        ..lineTo(4.4, 21)
        ..lineTo(19.6, 21)
        ..lineTo(19.6, 12)
        ..cubicTo(17.8, 13.2, 16, 12.4, 15.1, 10.6)
        ..cubicTo(14, 13.6, 10, 13.6, 8.9, 10.6)
        ..cubicTo(8, 12.4, 6.2, 13.2, 4.4, 12)
        ..close();
      canvas.drawPath(body, _fill(color));
    } else {
      canvas
        ..drawLine(const Offset(4.7, 13), const Offset(4.7, 21), line)
        ..drawLine(const Offset(19.3, 13), const Offset(19.3, 21), line);
    }
    canvas
      ..drawLine(const Offset(3.6, 21), const Offset(20.4, 21), line)
      ..drawPath(awning, line);
  }

  void _cup(Canvas canvas) {
    final line = _line(color, 1.9);
    final lid = Path()
      ..moveTo(6.2, 9.2)
      ..lineTo(7.3, 4.9)
      ..lineTo(16.7, 4.9)
      ..lineTo(17.8, 9.2);
    final body = Path()
      ..moveTo(6, 9.2)
      ..lineTo(7.5, 21.4)
      ..lineTo(16.5, 21.4)
      ..lineTo(18, 9.2);
    canvas
      ..drawLine(const Offset(14.6, 4.6), const Offset(14.6, 2.2), line)
      ..drawLine(const Offset(3.4, 9.2), const Offset(20.6, 9.2), line);
    if (filled) {
      final solid = Path()
        ..moveTo(6.4, 12.4)
        ..lineTo(7.5, 21.4)
        ..lineTo(16.5, 21.4)
        ..lineTo(17.6, 12.4)
        ..close();
      canvas
        ..drawPath(lid, _fill(color))
        ..drawPath(solid, _fill(color))
        ..drawPath(solid, _line(color, 1.2));
    } else {
      canvas.drawPath(body, line);
    }
    canvas.drawPath(lid, line);
  }

  /// Lửa kiểu biểu tượng cảm xúc: ngoài đỏ cam, lõi vàng, chuyển màu từ trên xuống.
  void _fire(Canvas canvas) {
    final outer = Path()
      ..moveTo(15.2, 1.2)
      ..cubicTo(21.6, 4, 23, 8.6, 22.2, 12.4)
      ..cubicTo(23.4, 11.8, 24.2, 10.6, 24.3, 9)
      ..cubicTo(27, 12, 28.2, 15.6, 28.2, 19)
      ..cubicTo(28.2, 26, 23, 31, 16, 31)
      ..cubicTo(9, 31, 3.8, 26, 3.8, 19.2)
      ..cubicTo(3.8, 14.6, 5.8, 11.2, 8.4, 8.2)
      ..cubicTo(8.6, 10.6, 9.2, 12.2, 10.6, 13.4)
      ..cubicTo(11, 8.4, 15.6, 6.4, 15.2, 1.2)
      ..close();
    final inner = Path()
      ..moveTo(16.4, 12.8)
      ..cubicTo(17, 16.6, 22.8, 18.4, 22.8, 23.8)
      ..cubicTo(22.8, 28, 19.8, 30.4, 16, 30.4)
      ..cubicTo(12.2, 30.4, 9.2, 28, 9.2, 24)
      ..cubicTo(9.2, 21.6, 10.2, 19.8, 11.6, 18.4)
      ..cubicTo(11.9, 19.8, 12.5, 20.6, 13.5, 21)
      ..cubicTo(13.1, 17.8, 16, 16.4, 16.4, 12.8)
      ..close();
    Paint shade(Color top, Color bottom, Rect box) => Paint()
      ..shader = LinearGradient(
        begin: Alignment.topCenter,
        end: Alignment.bottomCenter,
        colors: [top, bottom],
      ).createShader(box);
    canvas
      ..drawPath(
        outer,
        shade(const Color(0xFFF5402C), const Color(0xFFFF9A1F), outer.getBounds()),
      )
      ..drawPath(
        inner,
        shade(const Color(0xFFFFC02E), const Color(0xFFFFEE7A), inner.getBounds()),
      );
  }

  @override
  bool shouldRepaint(_GlyphPainter old) =>
      old.glyph != glyph || old.color != color || old.filled != filled;
}
