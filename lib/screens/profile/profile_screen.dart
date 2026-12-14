import 'package:cached_network_image/cached_network_image.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../providers/cart_provider.dart';
import '../../providers/session_provider.dart';
import '../../services/cod_service.dart';
import '../../services/payment_review_service.dart';
import '../../services/staff_order_service.dart';
import '../../theme/app_theme.dart';
import '../../widgets/bottom_nav_bar.dart';
import '../../widgets/chat_buttons.dart';
import '../../widgets/meow_ui.dart';

class ProfileScreen extends StatefulWidget {
  const ProfileScreen({super.key});

  @override
  State<ProfileScreen> createState() => _ProfileScreenState();
}

class _ProfileScreenState extends State<ProfileScreen> {
  Future<void> _confirmLogout() async {
    final cart = context.read<CartProvider>();
    final session = context.read<SessionProvider>();
    final confirmed = await showMeowConfirmDialog(
      context,
      title: 'Xác nhận đăng xuất',
      message: 'Bạn có chắc chắn muốn đăng xuất khỏi Meow Coffee?',
      confirmLabel: 'Đăng xuất',
      cancelLabel: 'Hủy',
      isDanger: true,
      icon: Icons.logout_rounded,
    );

    if (confirmed) {
      await session.signOut();
      cart.clear();
      if (!mounted) return;
      Navigator.pushNamedAndRemoveUntil(context, '/login', (route) => false);
    }
  }

  @override
  Widget build(BuildContext context) {
    // Thông tin người dùng lấy realtime từ SessionProvider.
    final session = context.watch<SessionProvider>();
    final user = session.user;
    final uid = user?.uid;
    final displayName = (user?.name.trim().isNotEmpty ?? false)
        ? user!.name.trim()
        : (session.isLoading ? 'Đang tải...' : 'Người dùng');
    final isAdmin = session.isAdmin;

    void open(String route, {Object? arguments}) =>
        Navigator.pushNamed(context, route, arguments: arguments);
    void openInfo() {
      if (uid != null) open('/thongtincanhan', arguments: uid);
    }

    const gap = SizedBox(height: 12);

    return Scaffold(
      appBar: const MeowTabHeader(title: 'Tài khoản'),
      bottomNavigationBar: const BottomNavBar(currentIndex: 4),
      body: SellerChatBubble(
        child: ListView(
          padding: const EdgeInsets.fromLTRB(16, 16, 16, 24),
          children: [
            _ProfileHeroCard(
              avtUrl: user?.avtUrl,
              displayName: displayName,
              roleText: session.isLoading
                  ? 'Đang tải...'
                  : (user?.role.label ?? 'Nhân viên'),
              isAdmin: isAdmin,
              onEditAvatar: openInfo,
            ),
            const SizedBox(height: 16),
            MeowActionGroup(title: 'Bán hàng', [
              MeowAction(
                icon: Icons.receipt_long_outlined,
                title: 'Lịch sử đơn hàng',
                subtitle: isAdmin
                    ? 'Xem, in lại, hủy đơn của mọi nhân viên'
                    : 'Xem, in lại, hủy đơn của bạn',
                onTap: () => open('/order_history'),
              ),
              MeowAction(
                icon: Icons.bar_chart_rounded,
                title: 'Thống kê doanh thu',
                subtitle: 'Báo cáo doanh thu và đơn hàng',
                onTap: () => open('/statistics'),
              ),
              MeowAction(
                icon: Icons.table_bar_outlined,
                title: 'Quản lý bàn',
                subtitle: 'Sơ đồ bàn và trạng thái phục vụ',
                onTap: () => open('/table_management'),
              ),
            ]),
            gap,
            if (isAdmin) ...[
              MeowActionGroup(title: 'Tiền và giao hàng', [
                MeowAction(
                  icon: Icons.account_balance_outlined,
                  title: 'Giao dịch cần kiểm tra',
                  subtitle: 'Chuyển khoản không khớp đơn',
                  watchCount: PaymentReviewService.watchPendingCount,
                  onTap: () => open('/payment_reviews'),
                ),
                MeowAction(
                  icon: Icons.currency_exchange_rounded,
                  title: 'Cần hoàn tiền',
                  subtitle: 'Đơn đã trả trước bị hủy hoặc bỏ món',
                  watchCount: StaffOrderService.watchPendingRefundCount,
                  onTap: () => open('/refunds'),
                ),
                MeowAction(
                  icon: Icons.payments_outlined,
                  title: 'Đối soát COD',
                  subtitle: 'Tiền thu hộ shipper đang giữ',
                  watchCount: CodService.watchHolderCount,
                  onTap: () => open('/cod_settlement'),
                ),
                MeowAction(
                  icon: Icons.insights_rounded,
                  title: 'Hiệu suất shipper',
                  subtitle: 'Lời mời, tỉ lệ từ chối, đơn giao',
                  onTap: () => open('/shipper_performance'),
                ),
              ]),
              gap,
              MeowActionGroup(title: 'Quản lý quán', [
                MeowAction(
                  icon: Icons.local_cafe_outlined,
                  title: 'Quản lý sản phẩm',
                  subtitle: 'Thực đơn, thành phần, giá bán',
                  onTap: () => open('/adminproduct'),
                ),
                MeowAction(
                  icon: Icons.people_outline_rounded,
                  title: 'Quản lý nhân viên',
                  subtitle: 'Tài khoản nhân viên và shipper',
                  onTap: () => open('/staff_management'),
                ),
                MeowAction(
                  icon: Icons.collections_outlined,
                  title: 'Quản lý banner',
                  subtitle: 'Hình ảnh quảng bá ở Trang chủ',
                  onTap: () => open('/bannerManagement'),
                ),
                MeowAction(
                  icon: Icons.storefront_outlined,
                  title: 'Cài đặt quán',
                  subtitle: 'Vị trí, giờ nhận đơn online, phí giao',
                  onTap: () => open('/shop_settings'),
                ),
              ]),
              gap,
            ],
            MeowActionGroup(title: 'Cá nhân', [
              MeowAction(
                icon: Icons.person_outline_rounded,
                title: 'Thông tin tài khoản',
                onTap: openInfo,
              ),
              MeowAction(
                icon: Icons.lock_outline_rounded,
                title: 'Đổi mật khẩu',
                onTap: () => open('/change_password'),
              ),
            ]),
            gap,
            MeowActionGroup([
              MeowAction(
                icon: Icons.logout_rounded,
                title: 'Đăng xuất',
                danger: true,
                onTap: _confirmLogout,
              ),
            ]),
          ],
        ),
      ),
    );
  }
}

class _ProfileHeroCard extends StatelessWidget {
  final String? avtUrl;
  final String displayName;
  final String roleText;
  final bool isAdmin;
  final VoidCallback onEditAvatar;

  const _ProfileHeroCard({
    required this.avtUrl,
    required this.displayName,
    required this.roleText,
    required this.isAdmin,
    required this.onEditAvatar,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      decoration: BoxDecoration(
        gradient: AppColors.brandGradient,
        borderRadius: BorderRadius.circular(24),
        boxShadow: AppColors.cardShadow,
      ),
      clipBehavior: Clip.antiAlias,
      child: Stack(
        alignment: Alignment.center,
        children: [
          Positioned(
            right: -36,
            top: -36,
            child: Container(
              width: 128,
              height: 128,
              decoration: BoxDecoration(
                color: Colors.white.withValues(alpha: 0.12),
                shape: BoxShape.circle,
              ),
            ),
          ),
          Positioned(
            left: -28,
            bottom: -28,
            child: Container(
              width: 112,
              height: 112,
              decoration: BoxDecoration(
                color: Colors.white.withValues(alpha: 0.10),
                shape: BoxShape.circle,
              ),
            ),
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(20, 22, 20, 22),
            child: Column(
              children: [
                GestureDetector(
                  onTap: onEditAvatar,
                  child: Stack(
                    children: [
                      Container(
                        width: 96,
                        height: 96,
                        padding: const EdgeInsets.all(3),
                        decoration: const BoxDecoration(
                          color: Colors.white,
                          shape: BoxShape.circle,
                        ),
                        child: ClipOval(
                          child: (avtUrl != null && avtUrl!.isNotEmpty)
                              ? CachedNetworkImage(
                                  imageUrl: avtUrl!,
                                  fit: BoxFit.cover,
                                  placeholder: (_, _) => Container(
                                    color: AppColors.soft,
                                    alignment: Alignment.center,
                                    child: const CircularProgressIndicator(
                                      strokeWidth: 2,
                                      color: AppColors.brand,
                                    ),
                                  ),
                                  errorWidget: (_, _, _) => Image.asset(
                                    'assets/images/user_df.jpg',
                                    fit: BoxFit.cover,
                                  ),
                                )
                              : Image.asset(
                                  'assets/images/user_df.jpg',
                                  fit: BoxFit.cover,
                                ),
                        ),
                      ),
                      Positioned(
                        right: 0,
                        bottom: 0,
                        child: Container(
                          width: 28,
                          height: 28,
                          decoration: BoxDecoration(
                            color: AppColors.brand,
                            shape: BoxShape.circle,
                            border: Border.all(color: Colors.white, width: 2),
                          ),
                          child: const Icon(
                            Icons.camera_alt_rounded,
                            size: 13,
                            color: Colors.white,
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 12),
                Text(
                  displayName,
                  textAlign: TextAlign.center,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    fontSize: 20,
                    fontWeight: FontWeight.w800,
                    color: Colors.white,
                    letterSpacing: -0.4,
                  ),
                ),
                const SizedBox(height: 3),
                const Text(
                  'Meow Coffee',
                  style: TextStyle(
                    fontSize: 13,
                    fontWeight: FontWeight.w600,
                    color: Color(0xFFFFF3E3),
                  ),
                ),
                const SizedBox(height: 12),
                Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 14,
                    vertical: 5,
                  ),
                  decoration: BoxDecoration(
                    color: AppColors.bg,
                    borderRadius: BorderRadius.circular(999),
                    border: Border.all(
                      color: isAdmin
                          ? const Color(0xFFFECDD3)
                          : const Color(0xFFA7F3D0),
                    ),
                  ),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Container(
                        width: 6,
                        height: 6,
                        decoration: BoxDecoration(
                          color: isAdmin ? AppColors.danger : AppColors.success,
                          shape: BoxShape.circle,
                        ),
                      ),
                      const SizedBox(width: 6),
                      Text(
                        roleText,
                        style: TextStyle(
                          fontSize: 12,
                          fontWeight: FontWeight.w700,
                          color: isAdmin ? AppColors.danger : AppColors.success,
                        ),
                      ),
                    ],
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
