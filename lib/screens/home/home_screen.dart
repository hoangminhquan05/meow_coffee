import 'dart:async';

import 'package:cached_network_image/cached_network_image.dart';
import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/tab_route.dart';
import '../../config/env_config.dart';
import '../../core/firestore_paths.dart';
import '../../models/banner_model.dart';
import '../../models/product.dart';
import '../../providers/session_provider.dart';
import '../../providers/shop_settings_provider.dart';
import '../../services/product_service.dart';
import '../../theme/app_theme.dart';
import '../../widgets/add_to_cart_sheet.dart';
import '../../widgets/banner_fallback.dart';
import '../../widgets/bottom_nav_bar.dart';
import '../../widgets/chat_buttons.dart';
import '../../widgets/meow_glyphs.dart';
import '../../widgets/meow_ui.dart';

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key});

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  // Realtime: món bị đánh dấu hết hàng ở máy khác hiện ngay (L10).
  late final Stream<List<Product>> _productsStream = ProductService.watchAll();

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      // Khách dùng thanh điều hướng của CustomerShell.
      bottomNavigationBar:
          context.select<SessionProvider, bool>((s) => s.isCustomer)
          ? null
          : const BottomNavBar(currentIndex: 0),
      body: SellerChatBubble(
        child: Column(
          children: [
            const _HomeTopBar(),
            Expanded(
              child: SingleChildScrollView(
                padding: const EdgeInsets.only(bottom: 24),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const _BannerSection(),
                    const SizedBox(height: 12),
                    StreamBuilder<List<Product>>(
                      stream: _productsStream,
                      builder: (context, snapshot) {
                        if (snapshot.hasError) {
                          return Padding(
                            padding: const EdgeInsets.all(20),
                            child: Text(
                              'Lỗi tải sản phẩm: ${snapshot.error}',
                              style: const TextStyle(color: AppColors.danger),
                            ),
                          );
                        }
                        if (!snapshot.hasData) {
                          return const Padding(
                            padding: EdgeInsets.all(32),
                            child: Center(
                              child: CircularProgressIndicator(
                                color: AppColors.brand,
                              ),
                            ),
                          );
                        }
                        final products = snapshot.data!;
                        if (products.isEmpty) {
                          return const Padding(
                            padding: EdgeInsets.all(20),
                            child: Text(
                              'Hiện chưa có sản phẩm nào',
                              style: TextStyle(
                                fontSize: 14,
                                color: AppColors.muted,
                              ),
                            ),
                          );
                        }
                        // Mỗi danh mục một hàng, theo dữ liệu thực tế.
                        final categories = <String>[];
                        for (final p in products) {
                          final c = p.category.isEmpty ? 'Khác' : p.category;
                          if (!categories.contains(c)) categories.add(c);
                        }
                        return Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            BestSellerSection(products: products),
                            // Xen kẽ: mục không khung, mục có khung trắng.
                            for (final (i, c) in categories.indexed)
                              _CategorySection(
                                title: c,
                                framed: i.isOdd,
                                products: products
                                    .where(
                                      (p) =>
                                          (p.category.isEmpty
                                              ? 'Khác'
                                              : p.category) ==
                                          c,
                                    )
                                    .toList(),
                              ),
                          ],
                        );
                      },
                    ),
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// "Chào bạn, Lan".
String homeGreeting(String? name) {
  final who = name?.trim() ?? '';
  return who.isEmpty ? 'Chào bạn' : 'Chào bạn, $who';
}

class _HomeTopBar extends StatelessWidget {
  const _HomeTopBar();

  @override
  Widget build(BuildContext context) {
    final name = context.select<SessionProvider, String?>((s) => s.user?.name);
    return MeowTabBand(
      color: Colors.transparent,
      padding: const EdgeInsets.fromLTRB(16, 10, 16, 12),
      child: Row(
        children: [
          const MeowLogo(),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                // Máy hẹp: thu nhỏ tên quán thay vì tràn dòng.
                const FittedBox(
                  fit: BoxFit.scaleDown,
                  child: Text(
                    'Meow Coffee',
                    style: TextStyle(
                      fontSize: 18,
                      height: 1.3,
                      fontWeight: FontWeight.w800,
                      color: AppColors.ink,
                      letterSpacing: -0.3,
                    ),
                  ),
                ),
                Text(
                  homeGreeting(name),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    fontSize: 13,
                    fontWeight: FontWeight.w600,
                    color: AppColors.ink,
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(width: 8),
          const AssistantButton(),
        ],
      ),
    );
  }
}

/// Nút "Trợ lý AI" góc phải Trang chủ → màn hỏi trợ lý. Chỉ khách thấy (trợ lý trả lời câu hỏi mua hàng,
/// câu khó chuyển cho nhân viên), và chỉ khi đã cấu hình ASSISTANT_API.
class AssistantButton extends StatelessWidget {
  const AssistantButton({super.key});

  @override
  Widget build(BuildContext context) {
    final isCustomer = context.select<SessionProvider, bool>(
      (s) => s.isCustomer,
    );
    if (!isCustomer || !EnvConfig.chatbotDemo) return const SizedBox.shrink();
    return Material(
      color: AppColors.surface,
      shape: const StadiumBorder(side: BorderSide(color: AppColors.softBorder)),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: () => Navigator.pushNamed(context, '/assistant'),
        child: const Padding(
          padding: EdgeInsets.symmetric(horizontal: 14, vertical: 10),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(Icons.smart_toy_outlined, size: 18, color: AppColors.action),
              SizedBox(width: 6),
              Text(
                'Trợ lý AI',
                style: TextStyle(
                  fontSize: 13,
                  fontWeight: FontWeight.w700,
                  color: AppColors.ink,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _BannerSection extends StatefulWidget {
  const _BannerSection();

  @override
  State<_BannerSection> createState() => _BannerSectionState();
}

/// Banner Trang chủ: đọc realtime `banners` (đang hiện, có ảnh, theo display_order).
/// Đang tải → khung xám loading; không có banner hoặc lỗi → BannerFallback (tên quán, không khuyến mãi).
class _BannerSectionState extends State<_BannerSection> {
  static const _height = 184.0;

  final PageController _pageController = PageController();
  StreamSubscription<QuerySnapshot<Map<String, dynamic>>>? _sub;
  List<BannerModel> _banners = [];
  bool _isLoading = true;
  Timer? _autoScrollTimer;
  int _currentPage = 0;

  @override
  void initState() {
    super.initState();
    _sub = FirebaseFirestore.instance
        .collection(FsCollections.banners)
        .snapshots()
        .listen(
          _onSnapshot,
          onError: (Object e) {
            debugPrint('_BannerSection banners stream error: $e');
            if (!mounted) return;
            setState(() {
              _banners = [];
              _isLoading = false;
            });
            _restartAutoScroll();
          },
        );
  }

  void _onSnapshot(QuerySnapshot<Map<String, dynamic>> snapshot) {
    if (!mounted) return;
    final loaded =
        snapshot.docs
            .map((doc) => BannerModel.fromMap(doc.data(), id: doc.id))
            .where((b) => b.isActive && b.bannerUrl.isNotEmpty)
            .toList()
          ..sort((a, b) => a.displayOrder.compareTo(b.displayOrder));
    setState(() {
      _banners = loaded;
      _isLoading = false;
      // Danh sách ngắn lại (admin ẩn banner) → về trang đầu.
      if (_currentPage >= loaded.length) {
        _currentPage = 0;
        if (_pageController.hasClients) _pageController.jumpToPage(0);
      }
    });
    _restartAutoScroll();
  }

  void _restartAutoScroll() {
    _autoScrollTimer?.cancel();
    if (_banners.length <= 1) return;
    _autoScrollTimer = Timer.periodic(const Duration(seconds: 3), (_) {
      if (!mounted || !_pageController.hasClients || _banners.isEmpty) return;
      _currentPage = (_currentPage + 1) % _banners.length;
      _pageController.animateToPage(
        _currentPage,
        duration: const Duration(milliseconds: 400),
        curve: Curves.easeInOut,
      );
    });
  }

  @override
  void dispose() {
    _sub?.cancel();
    _autoScrollTimer?.cancel();
    _pageController.dispose();
    super.dispose();
  }

  Widget _frame({required Widget child, Color? color}) {
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 16),
      child: Container(
        height: _height,
        width: double.infinity,
        decoration: BoxDecoration(
          color: color,
          borderRadius: BorderRadius.circular(16),
          boxShadow: AppColors.cardShadow,
        ),
        clipBehavior: Clip.antiAlias,
        child: child,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    if (_isLoading) {
      return _frame(
        color: AppColors.soft,
        child: const Center(
          child: CircularProgressIndicator(
            color: AppColors.brand,
            strokeWidth: 2,
          ),
        ),
      );
    }

    if (_banners.isEmpty) {
      // Không có banner đang hiện (hoặc lỗi tải): ảnh tĩnh dự phòng.
      return _frame(child: const BannerFallback());
    }

    return Stack(
      children: [
        SizedBox(
          height: _height,
          width: double.infinity,
          child: PageView.builder(
            controller: _pageController,
            itemCount: _banners.length,
            onPageChanged: (index) => setState(() => _currentPage = index),
            itemBuilder: (context, index) {
              final banner = _banners[index];
              return Padding(
                padding: const EdgeInsets.symmetric(horizontal: 16),
                child: Container(
                  decoration: BoxDecoration(
                    borderRadius: BorderRadius.circular(16),
                    boxShadow: AppColors.cardShadow,
                  ),
                  clipBehavior: Clip.antiAlias,
                  child: CachedNetworkImage(
                    imageUrl: banner.bannerUrl,
                    fit: BoxFit.cover,
                    placeholder: (_, _) => Container(
                      color: AppColors.soft,
                      alignment: Alignment.center,
                      child: const CircularProgressIndicator(
                        color: AppColors.brand,
                        strokeWidth: 2,
                      ),
                    ),
                    errorWidget: (_, _, _) => const BannerFallback(),
                  ),
                ),
              );
            },
          ),
        ),
        if (_banners.length > 1)
          Positioned(
            left: 0,
            right: 0,
            bottom: 10,
            child: Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                for (var i = 0; i < _banners.length; i++)
                  Container(
                    width: i == _currentPage ? 18 : 7,
                    height: 7,
                    margin: const EdgeInsets.symmetric(horizontal: 3),
                    decoration: BoxDecoration(
                      color: i == _currentPage
                          ? AppColors.action
                          : AppColors.surface,
                      borderRadius: BorderRadius.circular(999),
                      boxShadow: AppColors.inputShadow,
                    ),
                  ),
              ],
            ),
          ),
      ],
    );
  }
}

/// "Món bán chạy" ở đầu thực đơn Trang chủ: thứ tự do Worker đếm (30 ngày qua;
/// 30 ngày không bán được gì thì từ trước tới nay).
/// Chưa có số liệu hoặc không còn món nào đang bán → ẩn cả mục.
class BestSellerSection extends StatelessWidget {
  static const maxItems = 10;

  final List<Product> products;

  const BestSellerSection({super.key, required this.products});

  /// Món đang bán, theo đúng thứ tự [ids]; bỏ món đã xóa và món hết hàng.
  static List<Product> pick(List<Product> products, List<String> ids) {
    final byId = {for (final p in products) p.id: p};
    return [
      for (final id in ids)
        if (byId[id] case final p? when p.isAvailable) p,
    ].take(maxItems).toList();
  }

  @override
  Widget build(BuildContext context) {
    final ids = context.select<ShopSettingsProvider, List<String>>(
      (s) => s.bestSellerIds,
    );
    return _CategorySection(
      title: 'Món bán chạy',
      products: pick(products, ids),
      ranked: true,
      framed: true,
    );
  }
}

class _CategorySection extends StatelessWidget {
  final String title;
  final List<Product> products;

  /// Hiện nhãn "Top 1", "Top 2"… trên ảnh và bỏ nút "Xem tất cả".
  final bool ranked;

  /// Nằm trên mảng trắng (chỉ bo góc trên); false = nằm thẳng trên nền kem.
  final bool framed;

  const _CategorySection({
    required this.title,
    required this.products,
    required this.framed,
    this.ranked = false,
  });

  @override
  Widget build(BuildContext context) {
    if (products.isEmpty) return const SizedBox.shrink();

    return Container(
      padding: const EdgeInsets.fromLTRB(0, 16, 0, 20),
      decoration: framed
          ? const BoxDecoration(
              color: AppColors.surface,
              borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
            )
          : null,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16),
            child: Row(
              children: [
                Flexible(
                  // Tên chiếm hết phần còn lại để "Xem tất cả" sát lề phải.
                  fit: ranked ? FlexFit.loose : FlexFit.tight,
                  child: Text(
                    title,
                    style: const TextStyle(
                      fontSize: 18,
                      fontWeight: FontWeight.w700,
                      color: AppColors.ink,
                      letterSpacing: -0.3,
                    ),
                  ),
                ),
                if (ranked) ...[
                  const SizedBox(width: 5),
                  const MeowGlyphIcon(MeowGlyph.fire, size: 21),
                ],
                // Khách chuyển tab Thực đơn bằng thanh dưới của CustomerShell.
                if (!ranked &&
                    !context.select<SessionProvider, bool>(
                      (s) => s.isCustomer,
                    ))
                  GestureDetector(
                    onTap: () =>
                        Navigator.pushReplacementNamed(
                        context, '/product',
                        arguments: const TabSwitch()),
                    child: const Text(
                      'Xem tất cả',
                      style: TextStyle(
                        fontSize: 13,
                        fontWeight: FontWeight.w600,
                        color: AppColors.brand,
                      ),
                    ),
                  ),
              ],
            ),
          ),
          const SizedBox(height: 12),
          SizedBox(
            height: _ProductItemCard.heightOf(context),
            child: ListView.separated(
              scrollDirection: Axis.horizontal,
              padding: const EdgeInsets.symmetric(horizontal: 16),
              itemCount: products.length,
              separatorBuilder: (_, _) => const SizedBox(width: 10),
              itemBuilder: (context, index) {
                final product = products[index];
                return _ProductItemCard(
                  product: product,
                  rank: ranked ? index + 1 : null,
                  // Thẻ kem trên mảng trắng, thẻ trắng trên nền kem.
                  color: framed ? AppColors.cream : AppColors.surface,
                );
              },
            ),
          ),
        ],
      ),
    );
  }
}

class _ProductItemCard extends StatelessWidget {
  /// Tỉ lệ như Trang chủ app Phê La: 2 thẻ rộng, thẻ thứ ba ló mép để khách biết còn vuốt được.
  static double widthOf(BuildContext context) =>
      (MediaQuery.sizeOf(context).width * 0.425).clamp(136, 176);

  /// Ảnh vuông, hai dòng tên cao theo cỡ chữ của máy, hàng giá cao bằng vùng chạm nút +.
  static double heightOf(BuildContext context) =>
      widthOf(context) + 50 + MediaQuery.textScalerOf(context).scale(38);

  final Product product;

  /// Thứ hạng bán chạy; null = thẻ thường.
  final int? rank;

  final Color color;

  const _ProductItemCard({
    required this.product,
    required this.color,
    this.rank,
  });

  @override
  Widget build(BuildContext context) {
    final soldOut = !product.isAvailable;
    // Chỉ NV/admin đánh dấu hết hàng; khách và NV/admin đều thêm vào giỏ
    // (giỏ online / giỏ tại quầy); shipper chỉ xem.
    final canSell = context.select<SessionProvider, bool>(
      (s) => !s.isCustomer && !s.isShipper,
    );
    final canAdd = context.select<SessionProvider, bool>((s) => !s.isShipper);
    final width = widthOf(context);
    return Opacity(
      opacity: soldOut ? 0.6 : 1,
      child: Container(
        width: width,
        decoration: BoxDecoration(
          color: color,
          borderRadius: BorderRadius.circular(14),
          border: Border.all(color: AppColors.borderSubtle),
        ),
        clipBehavior: Clip.antiAlias,
        child: Material(
          color: Colors.transparent,
          child: InkWell(
            onTap: () => Navigator.pushNamed(
              context,
              '/product_detail',
              arguments: product.id,
            ),
            // Nhấn giữ → đánh dấu hết hàng / bán lại (L10).
            onLongPress: canSell
                ? () => showAvailabilitySheet(context, product)
                : null,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                SizedBox(
                  width: double.infinity,
                  height: width,
                  child: Stack(
                    fit: StackFit.expand,
                    children: [
                      ProductImage(url: product.imageUrl),
                      if (rank != null)
                        Positioned(
                          top: 0,
                          left: 0,
                          child: Container(
                            padding: const EdgeInsets.symmetric(
                              horizontal: 9,
                              vertical: 3,
                            ),
                            decoration: const BoxDecoration(
                              color: AppColors.tag,
                              borderRadius: BorderRadius.only(
                                bottomRight: Radius.circular(10),
                              ),
                            ),
                            child: Text(
                              'Top $rank',
                              style: const TextStyle(
                                fontSize: 12,
                                fontWeight: FontWeight.w700,
                                color: Colors.white,
                              ),
                            ),
                          ),
                        ),
                      if (soldOut)
                        const Positioned(
                          left: 0,
                          right: 0,
                          bottom: 0,
                          child: SoldOutStrip(),
                        ),
                    ],
                  ),
                ),
                Expanded(
                  child: Padding(
                    padding: const EdgeInsets.fromLTRB(10, 8, 10, 0),
                    // Dòng đầu của mọi thẻ thẳng hàng nhau.
                    child: Text(
                      product.name,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                        fontSize: 14,
                        fontWeight: FontWeight.w600,
                        color: AppColors.ink,
                        height: 1.3,
                      ),
                    ),
                  ),
                ),
                SizedBox(
                  height: 40,
                  child: Row(
                    children: [
                      const SizedBox(width: 10),
                      Expanded(
                        child: FittedBox(
                          fit: BoxFit.scaleDown,
                          alignment: Alignment.centerLeft,
                          child: Text(
                            product.fromPriceLabel,
                            style: const TextStyle(
                              fontSize: 14,
                              fontWeight: FontWeight.w700,
                              color: AppColors.brand,
                            ),
                          ),
                        ),
                      ),
                      if (canAdd && !soldOut)
                        AddToCartButton(product: product)
                      else
                        const SizedBox(width: 10),
                    ],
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
