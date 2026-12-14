import 'dart:math' as math;
import 'dart:ui' as ui;

import 'package:flutter/material.dart';

import '../theme/app_theme.dart';

/// Nền họa tiết mèo (dấu chân, cuộn len, tim, sao, bông tuyết) đứng yên phía sau [child].
/// Vẽ bằng code theo ảnh mẫu của người dùng: một ô họa tiết lặp lại nên lấp đầy được mọi cỡ màn hình mà không
/// méo hay vỡ như ảnh.
class MeowBackground extends StatelessWidget {
  final Widget child;

  const MeowBackground({super.key, required this.child});

  @override
  Widget build(BuildContext context) => Stack(
        fit: StackFit.passthrough,
        children: [
          const Positioned.fill(
            child: RepaintBoundary(
              child: CustomPaint(isComplex: true, painter: _PatternPainter()),
            ),
          ),
          child,
        ],
      );
}

/// Đặt [MeowBackground] sau mọi trang (Scaffold trong app để nền trong suốt), giữ hiệu ứng chuyển trang gốc.
class MeowPageTransitions extends PageTransitionsBuilder {
  final PageTransitionsBuilder base;

  const MeowPageTransitions(this.base);

  static final theme = PageTransitionsTheme(
    builders: {
      for (final MapEntry(:key, :value)
          in const PageTransitionsTheme().builders.entries)
        key: MeowPageTransitions(value),
    },
  );

  @override
  Duration get transitionDuration => base.transitionDuration;

  @override
  Duration get reverseTransitionDuration => base.reverseTransitionDuration;

  @override
  DelegatedTransitionBuilder? get delegatedTransition =>
      base.delegatedTransition;

  @override
  Widget buildTransitions<T>(
    PageRoute<T> route,
    BuildContext context,
    Animation<double> animation,
    Animation<double> secondaryAnimation,
    Widget child,
  ) =>
      base.buildTransitions(
        route,
        context,
        animation,
        secondaryAnimation,
        MeowBackground(child: child),
      );
}

class _PatternPainter extends CustomPainter {
  const _PatternPainter();

  static final ui.Picture _tile = _recordTile();

  @override
  void paint(Canvas canvas, Size size) {
    canvas
      ..clipRect(Offset.zero & size)
      ..drawColor(AppColors.bg, BlendMode.src);
    if (size.isEmpty) return;
    // Số cột tròn theo bề ngang: điện thoại 1 cột, web nhiều cột; mỗi cột rộng gần 390.
    final columns = math.max(1, (size.width / 390).round());
    final scale = size.width / columns / _tileSize.width;
    final tileHeight = _tileSize.height * scale;
    for (var c = 0; c < columns; c++) {
      // Cột lẻ lệch nửa ô để mắt không thấy họa tiết lặp.
      for (var y = c.isOdd ? -tileHeight / 2 : 0.0;
          y < size.height;
          y += tileHeight) {
        canvas
          ..save()
          ..translate(c * _tileSize.width * scale, y)
          ..scale(scale)
          ..drawPicture(_tile)
          ..restore();
      }
    }
  }

  @override
  bool shouldRepaint(_PatternPainter old) => false;
}

// Tọa độ bên dưới là điểm ảnh trong ảnh mẫu 852 × 1846.
const _tileSize = Size(852, 1846);

const _tan = Color(0xFFE5C5A1);
const _light = Color(0xFFEED1AC);
const _white = Color(0xFFFEFAF4);

ui.Picture _recordTile() {
  final recorder = ui.PictureRecorder();
  final canvas = Canvas(recorder);
  Paint fill(Color c) => Paint()
    ..color = c
    ..isAntiAlias = true;

  /// Vẽ [draw] quanh gốc tọa độ rồi đặt vào (x, y), xoay [degrees].
  void at(num x, num y, num degrees, VoidCallback draw) {
    canvas
      ..save()
      ..translate(x.toDouble(), y.toDouble())
      ..rotate(degrees * math.pi / 180);
    draw();
    canvas.restore();
  }

  for (final (x, y, deg, color) in const [
    (108, 228, -6, _tan),
    (768, 380, 0, _tan),
    (589, 634, -8, _tan),
    (89, 744, -8, _tan),
    (404, 922, 0, _tan),
    (787, 987, -3, _light),
    (103, 1191, -6, _light),
    (85, 1477, -8, _tan),
    (713, 1606, 12, _tan),
    (292, 1766, -10, _light),
  ]) {
    at(x, y, deg, () => _paw(canvas, fill(color)));
  }
  for (final (x, y, deg) in const [
    (431, 43, -4),
    (388, 385, 18),
    (360, 637, -6),
    (538, 863, 0),
    (524, 1226, 0),
    (193, 1395, -20),
    (477, 1565, -16),
    (757, 1792, 12),
  ]) {
    at(x, y, deg, () => _heart(canvas, fill(_light)));
  }
  for (final (x, y, r, color) in const [
    (365, 210, 17, _tan),
    (173, 330, 12, _light),
    (475, 564, 15, _tan),
    (206, 713, 15, _tan),
    (664, 1109, 15, _tan),
    (460, 1399, 15, _tan),
    (397, 1672, 16, _tan),
    (805, 1667, 15, _tan),
    (792, 66, 16, _white),
    (44, 165, 13, _white),
    (295, 376, 13, _white),
    (661, 473, 16, _white),
    (40, 643, 12, _white),
    (458, 729, 12, _white),
    (697, 894, 19, _white),
    (39, 1087, 11, _white),
    (261, 1133, 19, _white),
    (94, 1323, 15, _white),
    (346, 1474, 15, _white),
    (806, 1497, 12, _white),
    (59, 1614, 13, _white),
    (140, 1806, 13, _white),
  ]) {
    at(x, y, 0, () => _star(canvas, r.toDouble(), fill(color)));
  }
  for (final (x, y, r) in const [
    (255, 94, 32),
    (511, 259, 30),
    (275, 514, 26),
    (794, 646, 25),
    (266, 833, 32),
    (552, 1006, 30),
    (364, 1292, 30),
    (620, 1465, 33),
    (512, 1751, 31),
  ]) {
    at(x, y, 0, () => _snowflake(canvas, r.toDouble()));
  }
  for (final (x, y, r) in const [
    (69, 62, 6),
    (574, 155, 5),
    (694, 257, 8),
    (574, 405, 6),
    (786, 548, 10),
    (667, 750, 8),
    (64, 866, 8),
    (251, 987, 6),
    (432, 1102, 8),
    (820, 1117, 6),
    (221, 1251, 6),
    (635, 1331, 5),
    (265, 1491, 8),
    (587, 1687, 6),
    (72, 1743, 6),
    (659, 1810, 5),
  ]) {
    canvas.drawCircle(
      Offset(x.toDouble(), y.toDouble()),
      r.toDouble(),
      fill(_light),
    );
  }
  // Cặp vạch bo tròn.
  for (final (x, y, deg) in const [
    (783, 217, 10),
    (808, 225, 35),
    (48, 424, -45),
    (71, 409, -22),
    (792, 823, 25),
    (816, 837, 48),
    (783, 1326, 20),
    (807, 1338, 42),
  ]) {
    at(
      x,
      y,
      deg,
      () => canvas.drawRRect(
        RRect.fromRectAndRadius(
          Rect.fromCenter(center: Offset.zero, width: 14, height: 34),
          const Radius.circular(7),
        ),
        fill(_tan),
      ),
    );
  }
  for (final (x, y, r, tailLeft) in const [
    (659, 108, 27, false),
    (138, 522, 23, true),
    (130, 992, 23, true),
    (726, 1204, 22, false),
    (173, 1657, 23, false),
  ]) {
    at(x, y, 0, () {
      canvas.scale((tailLeft ? -1 : 1) * r / 27, r / 27);
      _yarn(canvas);
    });
  }
  return recorder.endRecording();
}

void _paw(Canvas canvas, Paint paint) {
  for (final (x, y, deg) in const [
    (-20.0, 0.0, -18),
    (-7.5, -14.0, -6),
    (7.5, -14.0, 6),
    (20.0, 0.0, 18),
  ]) {
    canvas
      ..save()
      ..translate(x, y)
      ..rotate(deg * math.pi / 180)
      ..drawOval(
        Rect.fromCenter(center: Offset.zero, width: 12, height: 15),
        paint,
      )
      ..restore();
  }
  canvas.drawPath(
    Path()
      ..moveTo(0, -3)
      ..cubicTo(9, -3, 13, 4, 16, 9)
      ..cubicTo(20, 16, 14, 22, 8, 21)
      ..cubicTo(3, 20, -3, 20, -8, 21)
      ..cubicTo(-14, 22, -20, 16, -16, 9)
      ..cubicTo(-13, 4, -9, -3, 0, -3)
      ..close(),
    paint,
  );
}

void _heart(Canvas canvas, Paint paint) => canvas.drawPath(
      Path()
        ..moveTo(0, -7)
        ..cubicTo(4, -17, 19, -16, 18, -4)
        ..cubicTo(17, 5, 6, 12, 2, 16)
        ..quadraticBezierTo(0, 17.5, -2, 16)
        ..cubicTo(-6, 12, -17, 5, -18, -4)
        ..cubicTo(-19, -16, -4, -17, 0, -7)
        ..close(),
      paint,
    );

/// Sao bốn cánh, cạnh lõm.
void _star(Canvas canvas, double r, Paint paint) {
  final k = r * 0.16;
  canvas.drawPath(
    Path()
      ..moveTo(0, -r)
      ..quadraticBezierTo(k, -k, r, 0)
      ..quadraticBezierTo(k, k, 0, r)
      ..quadraticBezierTo(-k, k, -r, 0)
      ..quadraticBezierTo(-k, -k, 0, -r)
      ..close(),
    paint,
  );
}

void _snowflake(Canvas canvas, double r) {
  final paint = Paint()
    ..color = _white
    ..style = PaintingStyle.stroke
    ..strokeWidth = 3
    ..strokeCap = StrokeCap.round;
  for (var i = 0; i < 8; i++) {
    canvas
      ..save()
      ..rotate(i * math.pi / 4)
      ..drawLine(Offset.zero, Offset(0, -r), paint)
      ..drawLine(Offset(0, -r * 0.7), Offset(-r * 0.2, -r * 0.92), paint)
      ..drawLine(Offset(0, -r * 0.7), Offset(r * 0.2, -r * 0.92), paint)
      ..restore();
  }
}

/// Cuộn len bán kính 27, đuôi len về bên phải.
void _yarn(Canvas canvas) {
  Paint stroke(Color c, double w) => Paint()
    ..color = c
    ..style = PaintingStyle.stroke
    ..strokeWidth = w
    ..strokeCap = StrokeCap.round;
  const dark = Color(0xFFDDB88E);
  const ball = Color(0xFFEFD0AB);

  canvas
    ..drawPath(
      Path()
        ..moveTo(19, 18)
        ..cubicTo(34, 34, 48, 26, 60, 32)
        ..quadraticBezierTo(70, 37, 74, 45),
      stroke(const Color(0xFFE3C199), 3.5),
    )
    ..drawCircle(Offset.zero, 27, Paint()..color = ball)
    ..save()
    ..clipPath(
      Path()..addOval(Rect.fromCircle(center: Offset.zero, radius: 27)),
    );

  /// Một bó sợi cong song song, xoay [degrees], chỉ vẽ trong [area].
  void strands(double degrees, Rect area) {
    canvas
      ..save()
      ..rotate(degrees * math.pi / 180)
      ..clipRect(area)
      ..drawRect(area, Paint()..color = ball);
    for (var i = 0; i < 9; i++) {
      final y = -28.0 + i * 7;
      canvas.drawPath(
        Path()
          ..moveTo(-30, y + 6)
          ..quadraticBezierTo(0, y - 6, 30, y + 6),
        stroke(i.isOdd ? const Color(0xFFFAE6CC) : dark, 2.6),
      );
    }
    canvas.restore();
  }

  strands(-50, const Rect.fromLTRB(-30, -30, 30, 30));
  strands(20, const Rect.fromLTRB(-6, -4, 30, 30));
  strands(75, const Rect.fromLTRB(-30, 4, 4, 30));
  canvas
    ..restore()
    ..drawCircle(Offset.zero, 26, stroke(dark.withValues(alpha: 0.6), 2));
}
