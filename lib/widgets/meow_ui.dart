import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../theme/app_theme.dart';
import 'count_badge.dart';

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
    this.height = 48,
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
                              fontSize: 14,
                              fontWeight: FontWeight.w700,
                              color: Colors.white,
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
        color: backgroundColor ?? AppColors.surface,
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
                Flexible(
                  child: Text(
                    label,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(
                      fontSize: 14,
                      fontWeight: FontWeight.w600,
                      color: fg,
                    ),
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

/// Tiêu đề của một mục trong trang ("Giao đến", "Món"…).
const meowSectionStyle = TextStyle(
  fontSize: 15,
  fontWeight: FontWeight.w700,
  color: AppColors.ink,
);

/// Nhãn nằm trên ô nhập / nhóm lựa chọn.
const meowLabelStyle = TextStyle(
  fontSize: 13,
  fontWeight: FontWeight.w600,
  color: AppColors.inkSlate,
);

/// Viền ô nhập tin nhắn (khung chat và trợ lý AI).
const meowChatInputBorder = OutlineInputBorder(
  borderRadius: BorderRadius.all(Radius.circular(20)),
  borderSide: BorderSide(color: AppColors.border),
);

/// Ô nhập có nhãn phía trên.
class MeowFormField extends StatelessWidget {
  final String label;
  final TextEditingController controller;
  final String? hintText;
  final String? errorText;
  final bool obscureText;
  final bool readOnly;
  final bool enabled;
  final TextInputType? keyboardType;
  final TextCapitalization textCapitalization;
  final int? minLines;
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
    this.errorText,
    this.obscureText = false,
    this.readOnly = false,
    this.enabled = true,
    this.keyboardType,
    this.textCapitalization = TextCapitalization.none,
    this.minLines,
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
        Text(label, style: meowLabelStyle),
        const SizedBox(height: 8),
        TextField(
          controller: controller,
          obscureText: obscureText,
          readOnly: readOnly,
          enabled: enabled,
          keyboardType: keyboardType,
          textCapitalization: textCapitalization,
          minLines: minLines,
          maxLines: maxLines,
          onChanged: onChanged,
          onSubmitted: onSubmitted,
          textInputAction: textInputAction,
          onTap: onTap,
          style: TextStyle(
            fontSize: 14,
            color: enabled ? AppColors.ink : AppColors.muted,
            fontWeight: FontWeight.w500,
          ),
          decoration: InputDecoration(
            fillColor: enabled ? null : AppColors.bg,
            hintText: hintText,
            errorText: errorText,
            prefixIcon: prefixIcon,
            suffixIcon: suffixIcon,
          ),
        ),
      ],
    );
  }
}

/// Ô mật khẩu: chữ ẩn, có nút con mắt để xem.
class MeowPasswordField extends StatefulWidget {
  final String label;
  final TextEditingController controller;
  final String hintText;
  final String? errorText;
  final bool enabled;
  final ValueChanged<String>? onChanged;
  final ValueChanged<String>? onSubmitted;

  const MeowPasswordField({
    super.key,
    required this.label,
    required this.controller,
    this.hintText = '••••••••',
    this.errorText,
    this.enabled = true,
    this.onChanged,
    this.onSubmitted,
  });

  @override
  State<MeowPasswordField> createState() => _MeowPasswordFieldState();
}

class _MeowPasswordFieldState extends State<MeowPasswordField> {
  bool _hidden = true;

  @override
  Widget build(BuildContext context) => MeowFormField(
        label: widget.label,
        controller: widget.controller,
        hintText: widget.hintText,
        errorText: widget.errorText,
        enabled: widget.enabled,
        onChanged: widget.onChanged,
        onSubmitted: widget.onSubmitted,
        obscureText: _hidden,
        suffixIcon: IconButton(
          tooltip: _hidden ? 'Hiện mật khẩu' : 'Ẩn mật khẩu',
          icon: Icon(
            _hidden ? Icons.visibility_outlined : Icons.visibility_off_outlined,
            color: AppColors.muted,
            size: 20,
          ),
          onPressed: () => setState(() => _hidden = !_hidden),
        ),
      );
}

/// Tiêu đề lớn và câu giải thích ở đầu trang biểu mẫu.
class MeowEditorialHero extends StatelessWidget {
  /// Dòng nhỏ phía trên, ví dụ "Bước 1/3".
  final String? eyebrow;
  final String title;
  final String subtitle;

  const MeowEditorialHero({
    super.key,
    this.eyebrow,
    required this.title,
    required this.subtitle,
  });

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        if (eyebrow != null) ...[
          Text(
            eyebrow!,
            style: const TextStyle(
              fontSize: 13,
              fontWeight: FontWeight.w700,
              color: AppColors.brand,
            ),
          ),
          const SizedBox(height: 2),
        ],
        Text(
          title,
          style: const TextStyle(
            fontSize: 16,
            fontWeight: FontWeight.w700,
            color: AppColors.ink,
            height: 1.3,
          ),
        ),
        const SizedBox(height: 4),
        Text(
          subtitle,
          style: const TextStyle(fontSize: 13, color: AppColors.muted, height: 1.45),
        ),
      ],
    );
  }
}

/// Trang biểu mẫu: cuộn được, nội dung nằm trong một khung trắng.
class MeowFormPage extends StatelessWidget {
  final List<Widget> children;
  final double topPadding;

  const MeowFormPage({super.key, required this.children, this.topPadding = 12});

  @override
  Widget build(BuildContext context) => SingleChildScrollView(
        padding: EdgeInsets.fromLTRB(16, topPadding, 16, 28),
        child: MeowCard(
          padding: const EdgeInsets.all(20),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: children,
          ),
        ),
      );
}

/// Khung trắng có tên mục, dùng cho báo cáo, cài đặt và biểu mẫu nhiều phần.
class MeowSection extends StatelessWidget {
  final String title;
  final String? subtitle;
  final List<Widget> children;

  const MeowSection({
    super.key,
    required this.title,
    this.subtitle,
    required this.children,
  });

  @override
  Widget build(BuildContext context) => MeowCard(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(title, style: meowSectionStyle),
            if (subtitle != null) ...[
              const SizedBox(height: 2),
              Text(
                subtitle!,
                style: const TextStyle(
                    fontSize: 12, color: AppColors.muted, height: 1.4),
              ),
            ],
            const SizedBox(height: 12),
            ...children,
          ],
        ),
      );
}

/// Thanh tìm kiếm bo tròn, dùng chung cho các danh sách.
class MeowSearchField extends StatelessWidget {
  final TextEditingController controller;
  final String hintText;
  final ValueChanged<String> onChanged;

  const MeowSearchField({
    super.key,
    required this.controller,
    required this.hintText,
    required this.onChanged,
  });

  @override
  Widget build(BuildContext context) => Container(
        height: 42,
        alignment: Alignment.center,
        decoration: BoxDecoration(
          color: AppColors.surface,
          borderRadius: BorderRadius.circular(999),
          border: Border.all(color: AppColors.border),
        ),
        child: TextField(
          controller: controller,
          textAlignVertical: TextAlignVertical.center,
          textInputAction: TextInputAction.search,
          onChanged: onChanged,
          style: const TextStyle(fontSize: 14, color: AppColors.ink),
          decoration: InputDecoration(
            hintText: hintText,
            hintStyle: const TextStyle(fontSize: 14, color: AppColors.muted),
            prefixIcon: const Icon(
              Icons.search_rounded,
              color: AppColors.muted,
              size: 20,
            ),
            suffixIcon: controller.text.isEmpty
                ? null
                : IconButton(
                    tooltip: 'Xóa chữ tìm',
                    padding: EdgeInsets.zero,
                    style: IconButton.styleFrom(
                      fixedSize: const Size.square(38),
                      minimumSize: const Size.square(38),
                      tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                    ),
                    icon: const Icon(
                      Icons.close_rounded,
                      color: AppColors.muted,
                      size: 18,
                    ),
                    onPressed: () {
                      controller.clear();
                      onChanged('');
                    },
                  ),
            // Nền và viền bo góc là của khung bên ngoài.
            filled: false,
            isDense: true,
            prefixIconConstraints: const BoxConstraints(minWidth: 42),
            suffixIconConstraints: const BoxConstraints(minWidth: 42),
            border: InputBorder.none,
            enabledBorder: InputBorder.none,
            focusedBorder: InputBorder.none,
            contentPadding: const EdgeInsets.only(right: 14),
          ),
        ),
      );
}

/// Công tắc cỡ nhỏ (Switch mặc định của Material là 52 x 32).
class MeowSwitch extends StatelessWidget {
  final bool value;
  final Color? activeColor;
  final ValueChanged<bool>? onChanged;

  const MeowSwitch({
    super.key,
    required this.value,
    this.activeColor,
    required this.onChanged,
  });

  @override
  Widget build(BuildContext context) => SizedBox(
        width: 40,
        height: 36,
        child: FittedBox(
          child: Switch(
            value: value,
            activeTrackColor: activeColor,
            padding: EdgeInsets.zero,
            materialTapTargetSize: MaterialTapTargetSize.padded,
            onChanged: onChanged,
          ),
        ),
      );
}

/// Một dòng bật/tắt trong biểu mẫu: tên, giải thích, công tắc bên phải.
class MeowSwitchRow extends StatelessWidget {
  final String title;
  final String? subtitle;
  final Color? subtitleColor;
  final Color? activeColor;
  final bool value;
  final ValueChanged<bool>? onChanged;

  const MeowSwitchRow({
    super.key,
    required this.title,
    this.subtitle,
    this.subtitleColor,
    this.activeColor,
    required this.value,
    required this.onChanged,
  });

  @override
  Widget build(BuildContext context) => MergeSemantics(
        child: Padding(
          padding: const EdgeInsets.only(bottom: 14),
          child: Row(
            children: [
              Expanded(
                child: GestureDetector(
                  behavior: HitTestBehavior.opaque,
                  onTap: onChanged == null ? null : () => onChanged!(!value),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        title,
                        style: const TextStyle(
                          fontSize: 14,
                          fontWeight: FontWeight.w600,
                          color: AppColors.ink,
                        ),
                      ),
                      if (subtitle != null)
                        Text(
                          subtitle!,
                          style: TextStyle(
                            fontSize: 12,
                            color: subtitleColor ?? AppColors.muted,
                            height: 1.4,
                          ),
                        ),
                    ],
                  ),
                ),
              ),
              const SizedBox(width: 12),
              MeowSwitch(
                value: value,
                activeColor: activeColor,
                onChanged: onChanged,
              ),
            ],
          ),
        ),
      );
}

/// Số tiền tổng ở đầu các trang tiền.
class MeowTotalCard extends StatelessWidget {
  final String label;
  final String amount;

  const MeowTotalCard({super.key, required this.label, required this.amount});

  @override
  Widget build(BuildContext context) => MeowCard(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              label,
              style: const TextStyle(fontSize: 13, color: AppColors.muted),
            ),
            const SizedBox(height: 2),
            Text(
              amount,
              style: const TextStyle(
                fontSize: 20,
                fontWeight: FontWeight.w800,
                color: AppColors.brand,
              ),
            ),
          ],
        ),
      );
}

/// Một dòng bấm được trong [MeowActionGroup] (trang Tài khoản của mọi vai trò).
class MeowAction extends StatelessWidget {
  final IconData icon;
  final String title;
  final String? subtitle;
  final bool danger;

  /// Số việc đang chờ, hiện thành số đỏ trước mũi tên.
  final Stream<int> Function()? watchCount;
  final VoidCallback onTap;

  const MeowAction({
    super.key,
    required this.icon,
    required this.title,
    this.subtitle,
    this.danger = false,
    this.watchCount,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
        child: Row(
          children: [
            Icon(icon, size: 22, color: danger ? AppColors.danger : AppColors.brand),
            const SizedBox(width: 14),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    title,
                    style: TextStyle(
                      fontSize: 14,
                      fontWeight: FontWeight.w600,
                      color: danger ? AppColors.danger : AppColors.ink,
                    ),
                  ),
                  if (subtitle != null)
                    Text(
                      subtitle!,
                      style: const TextStyle(fontSize: 12, color: AppColors.muted),
                    ),
                ],
              ),
            ),
            if (watchCount != null) ...[
              const SizedBox(width: 8),
              LiveCountBadge(watch: watchCount!),
              const SizedBox(width: 4),
            ],
            const Icon(Icons.chevron_right_rounded, size: 22, color: AppColors.mutedLight),
          ],
        ),
      ),
    );
  }
}

/// Các mục cùng nhóm nằm chung một thẻ, ngăn nhau bằng đường kẻ.
class MeowActionGroup extends StatelessWidget {
  final List<MeowAction> actions;
  final String? title;

  const MeowActionGroup(this.actions, {super.key, this.title});

  @override
  Widget build(BuildContext context) => MeowCard(
        padding: EdgeInsets.zero,
        child: Material(
          type: MaterialType.transparency,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              if (title != null)
                Padding(
                  padding: const EdgeInsets.fromLTRB(16, 16, 16, 4),
                  child: Text(title!, style: meowSectionStyle),
                ),
              for (final (i, a) in actions.indexed) ...[
                if (i > 0) const Divider(height: 1, indent: 52),
                a,
              ],
            ],
          ),
        ),
      );
}

/// Khung nhắc việc hoặc báo lỗi; mặc định là lỗi.
class MeowNotice extends StatelessWidget {
  final String text;
  final bool warning;

  const MeowNotice(this.text, {super.key, this.warning = false});

  @override
  Widget build(BuildContext context) {
    final color = warning ? AppColors.warning : AppColors.danger;
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: warning ? AppColors.warningSoft : AppColors.dangerSoft,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: color.withValues(alpha: 0.35)),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(Icons.info_outline_rounded, color: color, size: 20),
          const SizedBox(width: 10),
          Expanded(
            child: Text(
              text,
              style: TextStyle(fontSize: 13, color: color, height: 1.4),
            ),
          ),
        ],
      ),
    );
  }
}

/// Thanh tab con trong khung trắng, nằm dưới [MeowHeader].
class MeowTabStrip extends StatelessWidget {
  final List<Widget> tabs;

  const MeowTabStrip({super.key, required this.tabs});

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.fromLTRB(16, 4, 16, 4),
        child: MeowCard(
          padding: EdgeInsets.zero,
          child: Material(
            type: MaterialType.transparency,
            child: TabBar(
              labelColor: AppColors.brand,
              unselectedLabelColor: AppColors.ink,
              indicatorColor: AppColors.brand,
              dividerColor: Colors.transparent,
              tabs: tabs,
            ),
          ),
        ),
      );
}

/// Thanh trắng cố định ở đáy màn, chứa nút chính.
class MeowBottomBar extends StatelessWidget {
  final Widget child;

  const MeowBottomBar({super.key, required this.child});

  @override
  Widget build(BuildContext context) => Container(
        decoration: const BoxDecoration(
          color: AppColors.surface,
          border: Border(top: BorderSide(color: AppColors.borderSubtle)),
        ),
        child: SafeArea(
          top: false,
          child: Padding(
            padding: const EdgeInsets.fromLTRB(16, 12, 16, 14),
            child: SizedBox(width: double.infinity, child: child),
          ),
        ),
      );
}

/// Nhãn chọn một: đang chọn thì nền nâu đồng, chữ trắng.
class MeowChoiceChip extends StatelessWidget {
  final String label;
  final bool selected;
  final IconData? icon;
  final ValueChanged<bool>? onSelected;

  const MeowChoiceChip({
    super.key,
    required this.label,
    required this.selected,
    required this.onSelected,
    this.icon,
  });

  @override
  Widget build(BuildContext context) {
    final color = selected ? Colors.white : AppColors.ink;
    return ChoiceChip(
      avatar: icon == null ? null : Icon(icon, size: 16, color: color),
      label: Text(label),
      selected: selected,
      showCheckmark: false,
      materialTapTargetSize: MaterialTapTargetSize.shrinkWrap,
      labelStyle: TextStyle(
        fontSize: 13,
        fontWeight: FontWeight.w600,
        color: color,
      ),
      selectedColor: AppColors.brand,
      backgroundColor: AppColors.surface,
      side: BorderSide(color: selected ? AppColors.brand : AppColors.border),
      onSelected: onSelected,
    );
  }
}

/// Màn trống: hình tròn có biểu tượng, một câu nói rõ, có thể kèm nút.
class MeowEmptyState extends StatelessWidget {
  final IconData icon;
  final String title;
  final String? message;
  final Widget? action;
  final EdgeInsetsGeometry padding;

  const MeowEmptyState({
    super.key,
    required this.icon,
    required this.title,
    this.message,
    this.action,
    this.padding = const EdgeInsets.all(24),
  });

  /// Đặt giữa một danh sách: khung rộng bằng các khung khác.
  const MeowEmptyState.inList({
    super.key,
    required this.icon,
    required this.title,
    this.message,
  })  : action = null,
        padding = const EdgeInsets.only(bottom: 12);

  @override
  Widget build(BuildContext context) => Center(
        child: SingleChildScrollView(
          padding: padding,
          // Khung trắng để chữ không đè lên họa tiết nền.
          child: MeowCard(
            padding: const EdgeInsets.fromLTRB(24, 28, 24, 28),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const SizedBox(width: double.infinity),
                Container(
                  width: 80,
                  height: 80,
                  decoration: const BoxDecoration(
                    color: AppColors.soft,
                    shape: BoxShape.circle,
                  ),
                  child: Icon(icon, size: 36, color: AppColors.brand),
                ),
                const SizedBox(height: 16),
                Text(
                  title,
                  textAlign: TextAlign.center,
                  style: const TextStyle(
                    fontSize: 16,
                    fontWeight: FontWeight.w700,
                    color: AppColors.ink,
                  ),
                ),
                if (message != null) ...[
                  const SizedBox(height: 6),
                  Text(
                    message!,
                    textAlign: TextAlign.center,
                    style: const TextStyle(
                        fontSize: 14, color: AppColors.muted, height: 1.45),
                  ),
                ],
                if (action != null) ...[const SizedBox(height: 18), action!],
              ],
            ),
          ),
        ),
      );
}

/// Một món trong đơn: số lượng, tên, ghi chú, thành tiền.
class MeowOrderLine extends StatelessWidget {
  final String name;
  final int quantity;
  final String note;
  final String total;

  const MeowOrderLine({
    super.key,
    required this.name,
    required this.quantity,
    required this.note,
    required this.total,
  });

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 5),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            ConstrainedBox(
              constraints: const BoxConstraints(minWidth: 30),
              child: Text(
                '$quantity×',
                style: const TextStyle(
                    fontSize: 14, fontWeight: FontWeight.w700, color: AppColors.brand),
              ),
            ),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(name,
                      style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600)),
                  if (note.isNotEmpty)
                    Text(note,
                        style: const TextStyle(fontSize: 12, color: AppColors.muted)),
                ],
              ),
            ),
            const SizedBox(width: 10),
            Text(total, style: const TextStyle(fontSize: 14)),
          ],
        ),
      );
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
                fontSize: 16,
                fontWeight: FontWeight.w700,
                color: AppColors.ink,
              ),
            ),
            const SizedBox(height: 8),
            Text(
              message,
              textAlign: TextAlign.center,
              style: const TextStyle(
                fontSize: 14,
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
