import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../theme/app_theme.dart';

/// Đầu trang trắng của các tab chính bo hai góc dưới.
const meowHeaderRadius = BorderRadius.vertical(bottom: Radius.circular(20));

/// Đầu trang trắng, tiêu đề lệch trái của các tab chính (mọi vai trò). Màn con bên trong dùng [MeowHeader].
class MeowTabHeader extends StatelessWidget implements PreferredSizeWidget {
  final String title;
  final List<Widget>? actions;

  /// Thanh tab con (Đang xử lý / Lịch sử…), tab đang chọn màu nâu đồng.
  final TabBar? bottom;

  const MeowTabHeader({super.key, required this.title, this.actions, this.bottom});

  @override
  Size get preferredSize =>
      Size.fromHeight(kToolbarHeight + (bottom?.preferredSize.height ?? 0));

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return AppBar(
      title: Text(title),
      centerTitle: false,
      titleSpacing: 16,
      titleTextStyle: theme.appBarTheme.titleTextStyle?.copyWith(fontSize: 20),
      automaticallyImplyLeading: false,
      backgroundColor: AppColors.surface,
      foregroundColor: AppColors.ink,
      shape: const RoundedRectangleBorder(borderRadius: meowHeaderRadius),
      clipBehavior: Clip.antiAlias,
      systemOverlayStyle: SystemUiOverlayStyle.dark,
      actions: actions,
      bottom: bottom == null
          ? null
          : PreferredSize(
              preferredSize: bottom!.preferredSize,
              child: Theme(
                data: theme.copyWith(
                  tabBarTheme: theme.tabBarTheme.copyWith(
                    labelColor: AppColors.brand,
                    unselectedLabelColor: AppColors.ink,
                    indicatorColor: AppColors.brand,
                    dividerColor: Colors.transparent,
                  ),
                ),
                child: bottom!,
              ),
            ),
    );
  }
}

/// Logo quán trong khung vuông bo góc (ảnh có sẵn nền kem).
class MeowLogo extends StatelessWidget {
  final double size;

  const MeowLogo({super.key, this.size = 44});

  @override
  Widget build(BuildContext context) => ClipRRect(
        borderRadius: BorderRadius.circular(size * 0.25),
        child: Image.asset(
          'assets/images/logo.png',
          width: size,
          height: size,
          fit: BoxFit.cover,
          filterQuality: FilterQuality.medium,
          excludeFromSemantics: true,
        ),
      );
}

/// Ảnh đại diện tròn của quán trong tin nhắn.
class ShopAvatar extends StatelessWidget {
  final double radius;

  const ShopAvatar({super.key, this.radius = 24});

  @override
  Widget build(BuildContext context) => Container(
        width: radius * 2,
        height: radius * 2,
        clipBehavior: Clip.antiAlias,
        decoration: const BoxDecoration(
          color: AppColors.logoBg,
          shape: BoxShape.circle,
        ),
        // Viền vẽ đè lên ảnh để hiện rõ trên nền trắng.
        foregroundDecoration: BoxDecoration(
          shape: BoxShape.circle,
          border: Border.all(color: AppColors.softBorder),
        ),
        alignment: Alignment.center,
        child: Image.asset(
          'assets/images/logo.png',
          width: radius * 1.85,
          height: radius * 1.85,
          filterQuality: FilterQuality.medium,
          excludeFromSemantics: true,
        ),
      );
}

/// Đầu trang riêng của Trang chủ, Thực đơn, Tài khoản, gồm cả vùng thanh trạng thái.
class MeowTabBand extends StatelessWidget {
  final Widget child;
  final EdgeInsetsGeometry padding;
  final Color color;

  const MeowTabBand({
    super.key,
    required this.child,
    this.color = AppColors.surface,
    this.padding = const EdgeInsets.fromLTRB(16, 12, 16, 16),
  });

  @override
  Widget build(BuildContext context) => AnnotatedRegion<SystemUiOverlayStyle>(
        value: SystemUiOverlayStyle.dark,
        child: DecoratedBox(
          decoration: BoxDecoration(
            color: color,
            borderRadius: meowHeaderRadius,
          ),
          child: SafeArea(
            bottom: false,
            child: SizedBox(
              width: double.infinity,
              child: Padding(padding: padding, child: child),
            ),
          ),
        ),
      );
}

/// Shared Figma Page 3 Header (`Meow / Header`).
class MeowHeader extends StatelessWidget implements PreferredSizeWidget {
  final String title;
  final VoidCallback? onBack;
  final bool showBack;
  final Widget? trailing;

  const MeowHeader({
    super.key,
    required this.title,
    this.onBack,
    this.showBack = true,
    this.trailing,
  });

  @override
  Size get preferredSize => const Size.fromHeight(60);

  @override
  Widget build(BuildContext context) {
    return Material(
      type: MaterialType.transparency,
      child: SafeArea(
        bottom: false,
        child: SizedBox(
          height: 56,
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16),
            child: Stack(
              alignment: Alignment.center,
              children: [
                if (showBack)
                  Align(
                    alignment: Alignment.centerLeft,
                    child: MeowCircleIconButton(
                      icon: Icons.arrow_back_ios_new_rounded,
                      backgroundColor: AppColors.surface,
                      onTap: onBack ?? () => Navigator.maybePop(context),
                    ),
                  ),
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 52),
                  child: Text(
                    title,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    textAlign: TextAlign.center,
                    style: const TextStyle(
                      fontSize: 18,
                      fontWeight: FontWeight.w700,
                      color: AppColors.ink,
                      letterSpacing: -0.35,
                    ),
                  ),
                ),
                if (trailing != null)
                  Align(
                    alignment: Alignment.centerRight,
                    child: trailing!,
                  ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// Circular soft-lavender icon button (40x40) used in headers.
class MeowCircleIconButton extends StatelessWidget {
  final IconData icon;
  final VoidCallback? onTap;
  final Color? backgroundColor;
  final Color? iconColor;
  final double size;

  const MeowCircleIconButton({
    super.key,
    required this.icon,
    this.onTap,
    this.backgroundColor,
    this.iconColor,
    this.size = 40,
  });

  @override
  Widget build(BuildContext context) {
    return Material(
      color: backgroundColor ?? AppColors.soft,
      shape: const CircleBorder(),
      child: InkWell(
        customBorder: const CircleBorder(),
        onTap: onTap,
        child: SizedBox(
          width: size,
          height: size,
          child: Icon(
            icon,
            size: 18,
            color: iconColor ?? AppColors.brand,
          ),
        ),
      ),
    );
  }
}

/// Shared Figma Page 3 Primary Button (`Meow / Primary button`).
class MeowPrimaryButton extends StatelessWidget {
  final String label;
  final VoidCallback? onPressed;
  final bool isLoading;
  final IconData? icon;
  final double height;
  final Color? solidColor;

  const MeowPrimaryButton({
    super.key,
    required this.label,
    required this.onPressed,
    this.isLoading = false,
    this.icon,
    this.height = 54,
    this.solidColor,
  });

  @override
  Widget build(BuildContext context) {
    final enabled = onPressed != null && !isLoading;
    return Opacity(
      opacity: enabled ? 1.0 : 0.6,
      child: Container(
        height: height,
        width: double.infinity,
        decoration: BoxDecoration(
          color: solidColor ?? AppColors.action,
          borderRadius: BorderRadius.circular(12),
          boxShadow: enabled
              ? (solidColor == null
                  ? AppColors.buttonShadow
                  : [
                      BoxShadow(
                        color: solidColor!.withValues(alpha: 0.25),
                        blurRadius: 12,
                        offset: const Offset(0, 5),
                      ),
                    ])
              : null,
        ),
        child: Material(
          color: Colors.transparent,
          borderRadius: BorderRadius.circular(12),
          child: InkWell(
            borderRadius: BorderRadius.circular(12),
            onTap: enabled ? onPressed : null,
            child: Center(
              child: isLoading
                  ? const SizedBox(
                      width: 22,
                      height: 22,
                      child: CircularProgressIndicator(
                        color: Colors.white,
                        strokeWidth: 2.4,
                      ),
                    )
                  : Row(
                      mainAxisSize: MainAxisSize.min,
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        if (icon != null) ...[
                          Icon(icon, color: Colors.white, size: 19),
                          const SizedBox(width: 8),
                        ],
                        Flexible(
                          child: Text(
                            label,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: const TextStyle(
                              fontSize: 16,
                              fontWeight: FontWeight.w700,
                              color: Colors.white,
                              letterSpacing: 0.1,
                            ),
                          ),
                        ),
                      ],
                    ),
            ),
          ),
        ),
      ),
    );
  }
}

/// Shared Figma Page 3 Secondary Button (`Meow / Secondary button`).
class MeowSecondaryButton extends StatelessWidget {
  final String label;
  final VoidCallback? onPressed;
  final IconData? icon;
  final double height;
  final Color? textColor;
  final Color? backgroundColor;
  final Color? borderColor;

  const MeowSecondaryButton({
    super.key,
    required this.label,
    required this.onPressed,
    this.icon,
    this.height = 48,
    this.textColor,
    this.backgroundColor,
    this.borderColor,
  });

  @override
  Widget build(BuildContext context) {
    final fg = textColor ?? AppColors.action;
    return Container(
      height: height,
      width: double.infinity,
      decoration: BoxDecoration(
        color: backgroundColor ?? AppColors.soft,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: borderColor ?? AppColors.softBorder),
      ),
      child: Material(
        color: Colors.transparent,
        borderRadius: BorderRadius.circular(12),
        child: InkWell(
          borderRadius: BorderRadius.circular(12),
          onTap: onPressed,
          child: Center(
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                if (icon != null) ...[
                  Icon(icon, color: fg, size: 18),
                  const SizedBox(width: 8),
                ],
                Text(
                  label,
                  style: TextStyle(
                    fontSize: 14,
                    fontWeight: FontWeight.w600,
                    color: fg,
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// Shared Figma Page 3 Card (`Meow / Detail row` style).
class MeowCard extends StatelessWidget {
  final Widget child;
  final EdgeInsetsGeometry padding;
  final double borderRadius;
  final Color? color;
  final Color? borderColor;
  final double borderWidth;
  final VoidCallback? onTap;

  const MeowCard({
    super.key,
    required this.child,
    this.padding = const EdgeInsets.all(16),
    this.borderRadius = 16,
    this.color,
    this.borderColor,
    this.borderWidth = 1,
    this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    final content = Container(
      decoration: BoxDecoration(
        color: color ?? AppColors.surface,
        borderRadius: BorderRadius.circular(borderRadius),
        border: Border.all(
          color: borderColor ?? AppColors.border,
          width: borderWidth,
        ),
        boxShadow: AppColors.cardShadow,
      ),
      clipBehavior: Clip.antiAlias,
      child: onTap != null
          ? Material(
              color: Colors.transparent,
              child: InkWell(
                onTap: onTap,
                child: Padding(padding: padding, child: child),
              ),
            )
          : Padding(padding: padding, child: child),
    );
    return content;
  }
}

/// Shared Figma Page 3 Labeled Input Field (`Meow / Form field`).
class MeowFormField extends StatelessWidget {
  final String label;
  final TextEditingController controller;
  final String? hintText;
  final bool obscureText;
  final bool readOnly;
  final TextInputType? keyboardType;
  final int maxLines;
  final Widget? prefixIcon;
  final Widget? suffixIcon;
  final ValueChanged<String>? onChanged;
  final ValueChanged<String>? onSubmitted;
  final TextInputAction? textInputAction;
  final VoidCallback? onTap;

  const MeowFormField({
    super.key,
    required this.label,
    required this.controller,
    this.hintText,
    this.obscureText = false,
    this.readOnly = false,
    this.keyboardType,
    this.maxLines = 1,
    this.prefixIcon,
    this.suffixIcon,
    this.onChanged,
    this.onSubmitted,
    this.textInputAction,
    this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          label.toUpperCase(),
          style: const TextStyle(
            fontSize: 12,
            fontWeight: FontWeight.w600,
            color: AppColors.muted,
            letterSpacing: 0.5,
          ),
        ),
        const SizedBox(height: 8),
        Container(
          decoration: BoxDecoration(
            color: AppColors.surface,
            borderRadius: BorderRadius.circular(12),
            boxShadow: AppColors.inputShadow,
          ),
          child: TextField(
            controller: controller,
            obscureText: obscureText,
            readOnly: readOnly,
            keyboardType: keyboardType,
            maxLines: maxLines,
            onChanged: onChanged,
            onSubmitted: onSubmitted,
            textInputAction: textInputAction,
            onTap: onTap,
            style: const TextStyle(
              fontSize: 14,
              color: AppColors.ink,
              fontWeight: FontWeight.w500,
            ),
            decoration: InputDecoration(
              hintText: hintText,
              prefixIcon: prefixIcon,
              suffixIcon: suffixIcon,
            ),
          ),
        ),
      ],
    );
  }
}

/// Shared Figma Page 3 Editorial Hero (`Meow / Editorial hero`).
class MeowEditorialHero extends StatelessWidget {
  final String eyebrow;
  final String title;
  final String subtitle;

  const MeowEditorialHero({
    super.key,
    this.eyebrow = 'MEOW COFFEE',
    required this.title,
    required this.subtitle,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      height: 152,
      decoration: BoxDecoration(
        color: AppColors.brand,
        borderRadius: BorderRadius.circular(16),
        boxShadow: AppColors.cardShadow,
      ),
      clipBehavior: Clip.antiAlias,
      child: Stack(
        children: [
          Positioned(
            right: -32,
            top: -52,
            child: Container(
              width: 156,
              height: 156,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: Colors.white.withValues(alpha: 0.14),
              ),
            ),
          ),
          Positioned(
            right: -14,
            bottom: -36,
            child: Container(
              width: 92,
              height: 92,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: AppColors.storyGold.withValues(alpha: 0.24),
              ),
            ),
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(22, 20, 22, 20),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Text(
                  eyebrow.toUpperCase(),
                  style: const TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w600,
                    color: Colors.white,
                    letterSpacing: 1.6,
                  ),
                ),
                const SizedBox(height: 6),
                Text(
                  title,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    fontSize: 22,
                    fontWeight: FontWeight.w700,
                    color: Colors.white,
                    height: 1.25,
                  ),
                ),
                const SizedBox(height: 6),
                Text(
                  subtitle,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    fontSize: 12.5,
                    color: Color(0xFFFFF3E3),
                    height: 1.4,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// Shared Figma Page 3 Confirmation Overlay Dialog.
Future<bool> showMeowConfirmDialog(
  BuildContext context, {
  required String title,
  required String message,
  String confirmLabel = 'Xác nhận',
  String cancelLabel = 'Hủy',
  bool isDanger = true,
  IconData icon = Icons.warning_amber_rounded,
}) async {
  final result = await showDialog<bool>(
    context: context,
    builder: (dialogContext) => Dialog(
      backgroundColor: AppColors.surface,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(24)),
      insetPadding: const EdgeInsets.symmetric(horizontal: 24),
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Container(
              width: 52,
              height: 52,
              decoration: BoxDecoration(
                color: isDanger ? AppColors.dangerSoft : AppColors.soft,
                shape: BoxShape.circle,
              ),
              child: Icon(
                icon,
                color: isDanger ? AppColors.danger : AppColors.brand,
                size: 26,
              ),
            ),
            const SizedBox(height: 16),
            Text(
              title,
              textAlign: TextAlign.center,
              style: const TextStyle(
                fontSize: 18,
                fontWeight: FontWeight.w700,
                color: AppColors.ink,
              ),
            ),
            const SizedBox(height: 8),
            Text(
              message,
              textAlign: TextAlign.center,
              style: const TextStyle(
                fontSize: 13.5,
                color: AppColors.muted,
                height: 1.45,
              ),
            ),
            const SizedBox(height: 22),
            MeowPrimaryButton(
              label: confirmLabel,
              height: 48,
              solidColor: isDanger ? AppColors.danger : null,
              onPressed: () => Navigator.pop(dialogContext, true),
            ),
            const SizedBox(height: 10),
            MeowSecondaryButton(
              label: cancelLabel,
              height: 46,
              onPressed: () => Navigator.pop(dialogContext, false),
            ),
          ],
        ),
      ),
    ),
  );
  return result ?? false;
}
