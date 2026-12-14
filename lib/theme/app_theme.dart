import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../widgets/meow_background.dart';

class AppColors {
  // Bảng màu kiểu app Phê La (12/2026, người dùng chọn): nền kem, thẻ trắng, một màu nâu đồng cho mọi thứ bấm được.
  static const Color bg = Color(0xFFFCF0DA);

  /// Nâu đồng sáng, chỉ để trang trí (trắng trên nền này chỉ đạt 3,3).
  static const Color latte = Color(0xFFB98150);

  /// Nền thẻ món khi thẻ nằm trên mảng trắng.
  static const Color cream = Color(0xFFFAF5E9);

  /// Trùng màu nền của assets/images/logo.png.
  static const Color logoBg = Color(0xFFFCF2E0);

  /// Nút tròn giữa thanh điều hướng dưới và biểu tượng trên nó.
  static const Color navCircle = Color(0xFF332B26);
  static const Color navGold = Color(0xFFD9AE80);

  /// Nhãn "Top" trên ảnh món, xanh ô liu, chữ trắng.
  static const Color tag = Color(0xFF6B7030);

  /// Điểm nhấn duy nhất của app: nút chính, nút +, mục lọc và tab đang chọn; chữ trên nền này màu trắng.
  static const Color action = brand;
  static const Color surface = Color(0xFFFFFFFF);
  static const Color ink = Color(0xFF1C1410);
  static const Color inkSlate = ink;
  static const Color muted = Color(0xFF6E5A45);
  static const Color mutedLight = Color(0xFF75624E);

  /// Nâu đồng, dùng cho giá, liên kết, biểu tượng và viền trên nền sáng (đạt 4,8 trên nền kem).
  static const Color brand = Color(0xFF955726);
  static const Color brandDark = Color(0xFF6B4A30);
  static const Color brandLight = latte;
  static const Color soft = Color(0xFFF3E6D6);
  static const Color softBorder = Color(0xFFE6D3BC);
  static const Color border = Color(0xFFE8DDC6);
  static const Color borderSubtle = Color(0xFFF1E6D6);
  static const Color warmLabel = Color(0xFF9A7F5F);
  static const Color storyBg = Color(0xFF342344);
  static const Color storyGold = Color(0xFFE7C798);
  static const Color success = Color(0xFF04674D);
  static const Color successSoft = Color(0xFFECFDF5);
  static const Color danger = Color(0xFFBE123C);
  static const Color dangerSoft = Color(0xFFFFF1F2);
  static const Color warning = Color(0xFF92400E);
  static const Color warningSoft = Color(0xFFFEF3C7);

  static const LinearGradient brandGradient = LinearGradient(
    begin: Alignment.centerLeft,
    end: Alignment.centerRight,
    colors: [brandDark, brand],
  );

  static const List<BoxShadow> cardShadow = [
    BoxShadow(
      color: Color(0x145A3E1E),
      blurRadius: 10,
      offset: Offset(0, 3),
    ),
  ];

  static const List<BoxShadow> buttonShadow = [
    BoxShadow(
      color: Color(0x33955726),
      blurRadius: 12,
      offset: Offset(0, 5),
    ),
  ];

  static const List<BoxShadow> inputShadow = [
    BoxShadow(
      color: Color(0x0F5A3E1E),
      blurRadius: 8,
      offset: Offset(0, 2),
    ),
  ];

  // Legacy aliases kept for backwards compatibility across screens
  static const Color purple80 = Color(0xFFD0BCFF);
  static const Color purpleGrey80 = Color(0xFFCCC2DC);
  static const Color pink80 = Color(0xFFEFB8C8);
  static const Color purple40 = brand;
  static const Color purpleGrey40 = muted;
  static const Color pink40 = Color(0xFF7D5260);
  static const Color mutedPurple = muted;
  static const Color softPurple = brandLight;
  static const Color deepPurple = brand;
  static const Color coffeeBrown = ink;
}

class AppTheme {
  static const fontFamily = 'BeVietnamPro';

  static ThemeData get lightTheme {
    return ThemeData(
      useMaterial3: true,
      fontFamily: fontFamily,
      // Nền họa tiết nằm sau mọi trang, xem MeowPageTransitions.
      scaffoldBackgroundColor: Colors.transparent,
      pageTransitionsTheme: MeowPageTransitions.theme,
      colorScheme: const ColorScheme.light(
        primary: AppColors.brand,
        onPrimary: Colors.white,
        primaryContainer: AppColors.soft,
        onPrimaryContainer: AppColors.ink,
        secondary: AppColors.brandLight,
        onSecondary: Colors.white,
        secondaryContainer: AppColors.bg,
        onSecondaryContainer: AppColors.ink,
        surface: AppColors.surface,
        onSurface: AppColors.ink,
        onSurfaceVariant: AppColors.muted,
        outline: AppColors.border,
        error: AppColors.danger,
        onError: Colors.white,
        errorContainer: AppColors.dangerSoft,
        onErrorContainer: AppColors.danger,
      ),
      appBarTheme: const AppBarTheme(
        backgroundColor: Colors.transparent,
        systemOverlayStyle: SystemUiOverlayStyle.dark,
        foregroundColor: AppColors.ink,
        elevation: 0,
        scrolledUnderElevation: 0,
        centerTitle: true,
        titleTextStyle: TextStyle(
          fontFamily: fontFamily,
          fontSize: 18,
          fontWeight: FontWeight.w700,
          color: AppColors.ink,
          letterSpacing: -0.3,
        ),
      ),
      // Cùng mũi tên với MeowHeader.
      actionIconTheme: ActionIconThemeData(
        backButtonIconBuilder: (_) =>
            const Icon(Icons.arrow_back_ios_new_rounded, size: 18, color: AppColors.brand),
      ),
      cardTheme: CardThemeData(
        color: AppColors.surface,
        elevation: 0,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(16),
          side: const BorderSide(color: AppColors.border),
        ),
      ),
      dividerTheme: const DividerThemeData(color: AppColors.border),
      // Mặc định của Material là 16: dòng danh sách, ô nhập, ô chọn.
      textTheme: const TextTheme(
        bodyLarge: TextStyle(fontSize: 14, letterSpacing: 0),
        bodyMedium: TextStyle(fontSize: 14, letterSpacing: 0),
        titleMedium: TextStyle(fontSize: 14, letterSpacing: 0),
      ),
      datePickerTheme: const DatePickerThemeData(
        headerHeadlineStyle: TextStyle(
            fontFamily: fontFamily, fontSize: 18, fontWeight: FontWeight.w700),
        rangePickerHeaderHeadlineStyle: TextStyle(
            fontFamily: fontFamily, fontSize: 18, fontWeight: FontWeight.w700),
      ),
      tabBarTheme: const TabBarThemeData(
        dividerColor: AppColors.border,
        labelStyle: TextStyle(
            fontFamily: fontFamily, fontSize: 14, fontWeight: FontWeight.w700),
        unselectedLabelStyle: TextStyle(
            fontFamily: fontFamily, fontSize: 14, fontWeight: FontWeight.w500),
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          backgroundColor: AppColors.action,
          foregroundColor: Colors.white,
        ),
      ),
      dialogTheme: DialogThemeData(
        backgroundColor: AppColors.surface,
        titleTextStyle: const TextStyle(
          fontFamily: fontFamily,
          fontSize: 16,
          fontWeight: FontWeight.w700,
          color: AppColors.ink,
        ),
        contentTextStyle: const TextStyle(
          fontFamily: fontFamily,
          fontSize: 14,
          color: AppColors.ink,
          height: 1.4,
        ),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(24),
        ),
      ),
      // Ô đang chọn của SegmentedButton phải nhìn ra được (B2): nền nâu nhạt,
      // chữ/viền nâu đậm. Mặc định Material dùng secondaryContainer (= màu nền).
      segmentedButtonTheme: SegmentedButtonThemeData(
        style: ButtonStyle(
          backgroundColor: WidgetStateProperty.resolveWith(
            (s) => s.contains(WidgetState.selected)
                ? AppColors.soft
                : AppColors.surface,
          ),
          foregroundColor: WidgetStateProperty.resolveWith(
            (s) => s.contains(WidgetState.selected)
                ? AppColors.brand
                : AppColors.ink,
          ),
          textStyle: WidgetStateProperty.resolveWith(
            (s) => TextStyle(
              fontFamily: fontFamily,
              fontSize: 13,
              fontWeight: s.contains(WidgetState.selected)
                  ? FontWeight.w700
                  : FontWeight.w500,
            ),
          ),
          side: WidgetStateProperty.resolveWith(
            (s) => BorderSide(
              color: s.contains(WidgetState.selected)
                  ? AppColors.brand
                  : AppColors.border,
            ),
          ),
        ),
      ),
      snackBarTheme: SnackBarThemeData(
        backgroundColor: AppColors.ink,
        contentTextStyle: const TextStyle(
            fontFamily: fontFamily, color: Colors.white, fontSize: 13),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
        behavior: SnackBarBehavior.floating,
        // Cao hơn nút tròn nhô lên của thanh điều hướng dưới.
        insetPadding: const EdgeInsets.fromLTRB(16, 4, 16, 34),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: AppColors.surface,
        hoverColor: Colors.transparent,
        hintStyle: const TextStyle(color: AppColors.mutedLight, fontSize: 14),
        contentPadding:
            const EdgeInsets.symmetric(horizontal: 16, vertical: 16),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: const BorderSide(color: AppColors.border),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: const BorderSide(color: AppColors.border),
        ),
        disabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: const BorderSide(color: AppColors.border),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: const BorderSide(color: AppColors.brand, width: 1.5),
        ),
      ),
    );
  }

  static ThemeData get darkTheme => lightTheme;
}
