import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../models/product.dart';
import '../../providers/session_provider.dart';
import '../../services/product_service.dart';
import '../../theme/app_theme.dart';
import '../../utils/formatters.dart';
import '../../widgets/add_to_cart_sheet.dart';
import '../../widgets/bottom_nav_bar.dart';
import '../../widgets/chat_buttons.dart';
import '../../widgets/meow_ui.dart';

class ProductScreen extends StatefulWidget {
  const ProductScreen({super.key});

  @override
  State<ProductScreen> createState() => _ProductScreenState();
}

class _ProductScreenState extends State<ProductScreen> {
  static const _allCategories = 'Tất cả';

  final TextEditingController _searchController = TextEditingController();
  // Realtime: thấy ngay món bị đánh dấu hết hàng (L10).
  late final Stream<List<Product>> _productsStream = ProductService.watchAll();
  String _query = '';
  bool _searching = false;
  String _category = _allCategories;

  @override
  void dispose() {
    _searchController.dispose();
    super.dispose();
  }

  List<Product> _filter(List<Product> products) {
    final normalizedQuery = normalizeVietnamese(_query);
    return products.where((p) {
      if (_category != _allCategories && p.category != _category) return false;
      if (_query.isEmpty) return true;
      return normalizeVietnamese(p.name).contains(normalizedQuery);
    }).toList();
  }

  void _closeSearch() {
    _searchController.clear();
    setState(() {
      _query = '';
      _searching = false;
    });
  }

  /// Tên trang và nút kính lúp; bấm kính lúp thì thành ô tìm kiếm.
  Widget _titleRow(String title) {
    if (!_searching) {
      return Row(
        children: [
          Expanded(
            child: Text(
              title,
              style: const TextStyle(
                fontSize: 22,
                height: 1.25,
                fontWeight: FontWeight.w800,
                color: AppColors.ink,
                letterSpacing: -0.5,
              ),
            ),
          ),
          IconButton(
            tooltip: 'Tìm món',
            style: IconButton.styleFrom(
              backgroundColor: AppColors.soft,
              foregroundColor: AppColors.ink,
            ),
            icon: const Icon(Icons.search_rounded, size: 22),
            onPressed: () => setState(() => _searching = true),
          ),
        ],
      );
    }
    return Container(
      height: 42,
      alignment: Alignment.center,
      decoration: BoxDecoration(
        color: AppColors.cream,
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: AppColors.border),
      ),
      child: TextField(
        controller: _searchController,
        autofocus: true,
        textAlignVertical: TextAlignVertical.center,
        textInputAction: TextInputAction.search,
        onChanged: (value) => setState(() => _query = value),
        style: const TextStyle(fontSize: 14, color: AppColors.ink),
        decoration: InputDecoration(
          hintText: 'Tìm cà phê, trà trái cây, topping...',
          hintStyle: const TextStyle(fontSize: 14, color: AppColors.muted),
          prefixIcon: const Icon(
            Icons.search_rounded,
            color: AppColors.muted,
            size: 20,
          ),
          suffixIcon: IconButton(
            tooltip: 'Đóng tìm kiếm',
            padding: EdgeInsets.zero,
            style: IconButton.styleFrom(
              fixedSize: const Size.square(38),
              minimumSize: const Size.square(38),
              tapTargetSize: MaterialTapTargetSize.shrinkWrap,
            ),
            icon: const Icon(
              Icons.close_rounded,
              color: AppColors.muted,
              size: 20,
            ),
            onPressed: _closeSearch,
          ),
          // Nền và viền bo góc là của khung bên ngoài.
          filled: false,
          isDense: true,
          prefixIconConstraints: const BoxConstraints(minWidth: 42),
          suffixIconConstraints: const BoxConstraints(minWidth: 42),
          border: InputBorder.none,
          enabledBorder: InputBorder.none,
          focusedBorder: InputBorder.none,
          contentPadding: EdgeInsets.zero,
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return StreamBuilder<List<Product>>(
      stream: _productsStream,
      builder: (context, snapshot) =>
          _buildScaffold(context, snapshot.data, snapshot.error),
    );
  }

  Widget _buildScaffold(
    BuildContext context,
    List<Product>? products,
    Object? error,
  ) {
    final isLoading = products == null && error == null;
    final all = products ?? const <Product>[];
    final categories = <String>[
      _allCategories,
      ...{
        for (final p in all)
          if (p.category.isNotEmpty) p.category,
      },
    ];
    if (!categories.contains(_category)) _category = _allCategories;
    final filtered = _filter(all);
    // "Tất cả" và không tìm kiếm: chia theo danh mục, mỗi danh mục một tiêu đề (String) rồi tới các món.
    final grouped = _category == _allCategories && _query.isEmpty;
    final groups = <String, List<Product>>{};
    if (grouped) {
      for (final p in filtered) {
        (groups[p.category.isEmpty ? 'Khác' : p.category] ??= []).add(p);
      }
    }
    final rows = <Object>[
      if (grouped)
        for (final g in groups.entries) ...[g.key, ...g.value]
      else
        ...filtered,
    ];
    // Chỉ NV/admin bán tại quầy, đánh dấu hết hàng và dùng thanh dưới cũ.
    final session = context.watch<SessionProvider>();
    final canSell = !session.isCustomer && !session.isShipper;
    final canAdd = !session.isShipper;

    return Scaffold(
      bottomNavigationBar: canSell ? const BottomNavBar(currentIndex: 1) : null,
      body: SellerChatBubble(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            MeowTabBand(
              padding: const EdgeInsets.fromLTRB(16, 8, 0, 14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Padding(
                    padding: const EdgeInsets.only(right: 16),
                    child: ConstrainedBox(
                      constraints: const BoxConstraints(minHeight: 48),
                      child: Center(
                        child: _titleRow(canSell ? 'Sản phẩm' : 'Thực đơn'),
                      ),
                    ),
                  ),
                  const SizedBox(height: 8),
                  SizedBox(
                    height: 34,
                    child: ListView.separated(
                      scrollDirection: Axis.horizontal,
                      padding: const EdgeInsets.only(right: 16),
                      itemCount: categories.length,
                      separatorBuilder: (_, _) => const SizedBox(width: 8),
                      itemBuilder: (context, index) {
                        final cat = categories[index];
                        final selected = cat == _category;
                        return Material(
                          color: selected ? AppColors.action : AppColors.soft,
                          borderRadius: BorderRadius.circular(999),
                          clipBehavior: Clip.antiAlias,
                          child: InkWell(
                            onTap: () => setState(() => _category = cat),
                            child: Container(
                              padding: const EdgeInsets.symmetric(
                                horizontal: 14,
                              ),
                              alignment: Alignment.center,
                              child: Text(
                                cat,
                                style: TextStyle(
                                  fontSize: 13,
                                  fontWeight: FontWeight.w600,
                                  color: selected
                                      ? Colors.white
                                      : AppColors.ink,
                                ),
                              ),
                            ),
                          ),
                        );
                      },
                    ),
                  ),
                  if (canSell) ...[
                    const SizedBox(height: 8),
                    const Text(
                      'Nhấn giữ món để đánh dấu hết hàng / bán lại',
                      style: TextStyle(fontSize: 12, color: AppColors.muted),
                    ),
                  ],
                ],
              ),
            ),
            Expanded(
              child: error != null
                  ? Center(
                      child: Text(
                        'Lỗi tải sản phẩm: $error',
                        style: const TextStyle(color: AppColors.danger),
                      ),
                    )
                  : isLoading
                  ? const Center(
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          CircularProgressIndicator(color: AppColors.brand),
                          SizedBox(height: 14),
                          Text(
                            'Đang tải sản phẩm...',
                            style: TextStyle(color: AppColors.muted),
                          ),
                        ],
                      ),
                    )
                  : filtered.isEmpty
                  ? _EmptyProductState(hasQuery: _query.isNotEmpty)
                  : ListView.separated(
                      padding: const EdgeInsets.fromLTRB(16, 16, 16, 88),
                      itemCount: rows.length,
                      separatorBuilder: (_, _) => const SizedBox(height: 10),
                      itemBuilder: (context, index) {
                        final row = rows[index];
                        if (row is String) {
                          return Padding(
                            padding: EdgeInsets.only(top: index == 0 ? 0 : 12),
                            child: Text(
                              row,
                              style: const TextStyle(
                                fontSize: 17,
                                fontWeight: FontWeight.w700,
                                color: AppColors.ink,
                                letterSpacing: -0.3,
                              ),
                            ),
                          );
                        }
                        final product = row as Product;
                        return _ProductCard(
                          product: product,
                          onTap: () => Navigator.pushNamed(
                            context,
                            '/product_detail',
                            arguments: product.id,
                          ),
                          onLongPress: canSell
                              ? () => showAvailabilitySheet(context, product)
                              : null,
                          canAdd: canAdd,
                        );
                      },
                    ),
            ),
          ],
        ),
      ),
    );
  }
}

class _ProductCard extends StatelessWidget {
  final Product product;
  final VoidCallback onTap;
  final VoidCallback? onLongPress;
  final bool canAdd;

  const _ProductCard({
    required this.product,
    required this.onTap,
    required this.onLongPress,
    required this.canAdd,
  });

  @override
  Widget build(BuildContext context) {
    final soldOut = !product.isAvailable;
    return Opacity(
      opacity: soldOut ? 0.6 : 1,
      child: Container(
        // Cỡ thẻ theo app Phê La: tên và mô tả mỗi thứ 1 dòng (cao theo cỡ chữ của máy) + hàng giá 40.
        height: 52 + MediaQuery.textScalerOf(context).scale(40),
        decoration: BoxDecoration(
          color: AppColors.surface,
          borderRadius: BorderRadius.circular(14),
          boxShadow: AppColors.cardShadow,
        ),
        clipBehavior: Clip.antiAlias,
        child: Material(
          color: Colors.transparent,
          child: InkWell(
            onTap: onTap,
            onLongPress: onLongPress,
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                SizedBox(
                  width: 92,
                  child: Stack(
                    fit: StackFit.expand,
                    children: [
                      ProductImage(url: product.imageUrl),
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
                    padding: const EdgeInsets.only(left: 12, top: 10),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Expanded(
                          child: Padding(
                            padding: const EdgeInsets.only(right: 12),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  product.name,
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                  style: const TextStyle(
                                    fontWeight: FontWeight.w700,
                                    fontSize: 15,
                                    height: 1.3,
                                    color: AppColors.ink,
                                  ),
                                ),
                                const SizedBox(height: 2),
                                Flexible(
                                  child: Text(
                                    product.description.isNotEmpty
                                        ? product.description
                                        : 'Đồ uống pha chế tươi mới tại Meow Coffee',
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                    style: const TextStyle(
                                      fontSize: 12,
                                      height: 1.35,
                                      color: AppColors.muted,
                                    ),
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ),
                        SizedBox(
                          height: 40,
                          child: Row(
                            children: [
                              Expanded(
                                child: FittedBox(
                                  fit: BoxFit.scaleDown,
                                  alignment: Alignment.centerLeft,
                                  child: Text(
                                    product.priceLabel,
                                    style: const TextStyle(
                                      fontSize: 14,
                                      color: AppColors.brand,
                                      fontWeight: FontWeight.w700,
                                    ),
                                  ),
                                ),
                              ),
                              if (canAdd && !soldOut)
                                AddToCartButton(product: product)
                              else
                                const SizedBox(width: 12),
                            ],
                          ),
                        ),
                      ],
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

class _EmptyProductState extends StatelessWidget {
  final bool hasQuery;

  const _EmptyProductState({required this.hasQuery});

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(32),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Container(
              width: 72,
              height: 72,
              decoration: const BoxDecoration(
                color: AppColors.soft,
                shape: BoxShape.circle,
              ),
              child: const Icon(
                Icons.search_off_rounded,
                size: 36,
                color: AppColors.brand,
              ),
            ),
            const SizedBox(height: 18),
            Text(
              hasQuery
                  ? 'Không tìm thấy sản phẩm phù hợp'
                  : 'Hiện chưa có sản phẩm nào',
              textAlign: TextAlign.center,
              style: const TextStyle(
                fontSize: 16,
                fontWeight: FontWeight.w700,
                color: AppColors.ink,
              ),
            ),
            const SizedBox(height: 6),
            Text(
              hasQuery
                  ? 'Hãy thử từ khóa khác hoặc kiểm tra chính tả'
                  : 'Sản phẩm mới sẽ sớm được cập nhật',
              textAlign: TextAlign.center,
              style: const TextStyle(fontSize: 13, color: AppColors.muted),
            ),
          ],
        ),
      ),
    );
  }
}
