import 'package:cached_network_image/cached_network_image.dart';
import 'package:flutter/material.dart';

import '../models/product.dart';
import '../services/product_service.dart';
import '../theme/app_theme.dart';

/// Bảng menu phủ lên màn đang mở (khung chat trợ lý): xem lướt mọi món theo nhóm.
/// Bấm món → trang chi tiết; quay lại thì bảng menu và khung chat vẫn còn nguyên.
/// [products]: chỉ để test; mặc định đọc realtime từ Firestore.
Future<void> showMenuOverlay(BuildContext context, {Stream<List<Product>>? products}) {
  final stream = products ?? ProductService.watchAll(); // ngoài builder: xoay máy không tải lại
  return showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    useSafeArea: true,
    backgroundColor: AppColors.surface,
    shape: const RoundedRectangleBorder(
      borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
    ),
    clipBehavior: Clip.antiAlias,
    builder: (_) => FractionallySizedBox(heightFactor: 0.88, child: _MenuOverlay(products: stream)),
  );
}

class _MenuOverlay extends StatefulWidget {
  final Stream<List<Product>> products;

  const _MenuOverlay({required this.products});

  @override
  State<_MenuOverlay> createState() => _MenuOverlayState();
}

class _MenuOverlayState extends State<_MenuOverlay> {
  static const _all = 'Tất cả';
  String _category = _all;

  static String _categoryOf(Product p) => p.category.isEmpty ? 'Khác' : p.category;

  @override
  Widget build(BuildContext context) => StreamBuilder<List<Product>>(
    stream: widget.products,
    builder: (context, snapshot) {
      final products = snapshot.data ?? const <Product>[];
      final categories = {for (final p in products) _categoryOf(p)}.toList();
      // Nhóm đang chọn vừa bị xóa hết món → về "Tất cả".
      final selected = categories.contains(_category) ? _category : _all;
      return Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(20, 12, 8, 4),
            child: Row(
              children: [
                Expanded(
                  child: Text(
                    products.isEmpty ? 'Menu' : 'Menu · ${products.length} món',
                    style: const TextStyle(
                      fontSize: 18,
                      fontWeight: FontWeight.w800,
                      color: AppColors.ink,
                    ),
                  ),
                ),
                IconButton(
                  key: const Key('menu-close'),
                  tooltip: 'Đóng',
                  onPressed: () => Navigator.pop(context),
                  icon: const Icon(Icons.close_rounded, color: AppColors.muted),
                ),
              ],
            ),
          ),
          if (categories.length > 1)
            SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              padding: const EdgeInsets.fromLTRB(20, 2, 20, 10),
              child: Row(
                children: [
                  for (final c in [_all, ...categories])
                    Padding(
                      padding: const EdgeInsets.only(right: 8),
                      child: _CategoryChip(
                        label: c,
                        selected: c == selected,
                        onTap: () => setState(() => _category = c),
                      ),
                    ),
                ],
              ),
            ),
          const Divider(height: 1, color: AppColors.border),
          Expanded(child: _body(snapshot, products, selected, categories)),
        ],
      );
    },
  );

  Widget _body(
    AsyncSnapshot<List<Product>> snapshot,
    List<Product> products,
    String selected,
    List<String> categories,
  ) {
    if (snapshot.hasError) {
      return const _Message('Chưa tải được menu. Bạn đóng bảng này rồi mở lại nhé.');
    }
    if (!snapshot.hasData) {
      return const Center(child: CircularProgressIndicator(color: AppColors.brand));
    }
    if (products.isEmpty) return const _Message('Hiện chưa có món nào.');
    return ListView(
      key: ValueKey(selected), // đổi nhóm → cuộn lại từ đầu
      padding: const EdgeInsets.fromLTRB(12, 4, 12, 20),
      children: [
        for (final c in selected == _all ? categories : [selected]) ...[
          if (selected == _all)
            Padding(
              padding: const EdgeInsets.fromLTRB(8, 14, 8, 4),
              child: Text(
                c,
                style: const TextStyle(
                  fontSize: 14,
                  fontWeight: FontWeight.w700,
                  color: AppColors.brand,
                ),
              ),
            ),
          for (final p in products.where((p) => _categoryOf(p) == c)) _MenuRow(product: p),
        ],
      ],
    );
  }
}

class _CategoryChip extends StatelessWidget {
  final String label;
  final bool selected;
  final VoidCallback onTap;

  const _CategoryChip({required this.label, required this.selected, required this.onTap});

  @override
  Widget build(BuildContext context) => Material(
    color: selected ? AppColors.action : AppColors.soft,
    borderRadius: BorderRadius.circular(20),
    child: InkWell(
      key: Key('menu-category-$label'),
      borderRadius: BorderRadius.circular(20),
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
        child: Text(
          label,
          style: TextStyle(
            color: selected ? Colors.white : AppColors.brand,
            fontWeight: FontWeight.w600,
            fontSize: 13,
          ),
        ),
      ),
    ),
  );
}

class _MenuRow extends StatelessWidget {
  final Product product;

  const _MenuRow({required this.product});

  @override
  Widget build(BuildContext context) {
    final soldOut = !product.isAvailable;
    return InkWell(
      key: Key('menu-item-${product.id}'),
      borderRadius: BorderRadius.circular(12),
      onTap: () => Navigator.pushNamed(context, '/product_detail', arguments: product.id),
      child: Opacity(
        opacity: soldOut ? 0.55 : 1,
        child: Padding(
          padding: const EdgeInsets.all(8),
          child: Row(
            children: [
              ClipRRect(
                borderRadius: BorderRadius.circular(10),
                child: SizedBox(
                  width: 52,
                  height: 52,
                  child: product.imageUrl.isEmpty
                      ? const _NoImage()
                      : CachedNetworkImage(
                          imageUrl: product.imageUrl,
                          fit: BoxFit.cover,
                          placeholder: (_, _) => const _NoImage(),
                          errorWidget: (_, _, _) => const _NoImage(),
                        ),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      product.name,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(fontWeight: FontWeight.w700, color: AppColors.ink),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      product.priceLabel,
                      style: const TextStyle(color: AppColors.brand, fontSize: 13),
                    ),
                  ],
                ),
              ),
              if (soldOut)
                const Padding(
                  padding: EdgeInsets.only(left: 8),
                  child: Text(
                    'Hết hàng',
                    style: TextStyle(
                      color: AppColors.danger,
                      fontSize: 12,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                )
              else
                const Icon(Icons.chevron_right_rounded, color: AppColors.muted),
            ],
          ),
        ),
      ),
    );
  }
}

class _NoImage extends StatelessWidget {
  const _NoImage();

  @override
  Widget build(BuildContext context) => Container(
    color: AppColors.soft,
    alignment: Alignment.center,
    child: const Icon(Icons.local_cafe_outlined, color: AppColors.brand, size: 22),
  );
}

class _Message extends StatelessWidget {
  final String text;

  const _Message(this.text);

  @override
  Widget build(BuildContext context) => Center(
    child: Padding(
      padding: const EdgeInsets.all(24),
      child: Text(
        text,
        textAlign: TextAlign.center,
        style: const TextStyle(color: AppColors.muted),
      ),
    ),
  );
}
