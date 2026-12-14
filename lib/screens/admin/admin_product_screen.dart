import 'package:cached_network_image/cached_network_image.dart';
import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:flutter/material.dart';

import '../../core/firestore_paths.dart';
import '../../models/product.dart';
import '../../services/product_service.dart';
import '../../theme/app_theme.dart';
import '../../utils/formatters.dart';
import '../../widgets/meow_ui.dart';

class AdminProductScreen extends StatefulWidget {
  const AdminProductScreen({super.key});

  @override
  State<AdminProductScreen> createState() => _AdminProductScreenState();
}

class _AdminProductScreenState extends State<AdminProductScreen> {
  final _searchController = TextEditingController();
  List<Product> _products = [];
  String _searchQuery = '';
  bool _isLoading = true;

  @override
  void initState() {
    super.initState();
    _loadProducts();
  }

  @override
  void dispose() {
    _searchController.dispose();
    super.dispose();
  }

  Future<void> _loadProducts() async {
    setState(() => _isLoading = true);
    try {
      final snapshot = await FirebaseFirestore.instance
          .collection(FsCollections.products)
          .get();
      if (!mounted) return;
      setState(() {
        _products = snapshot.docs.map(Product.fromDoc).toList()
          ..sort((a, b) => a.name.compareTo(b.name));
        _isLoading = false;
      });
    } catch (e) {
      debugPrint('AdminProductScreen._loadProducts error: $e');
      if (mounted) setState(() => _isLoading = false);
    }
  }

  List<Product> get _filteredProducts {
    if (_searchQuery.isEmpty) return _products;
    final query = normalizeVietnamese(_searchQuery);
    return _products
        .where((p) => normalizeVietnamese(p.name).contains(query))
        .toList();
  }

  Future<void> _deleteProduct(Product product) async {
    try {
      await FirebaseFirestore.instance
          .collection(FsCollections.products)
          .doc(product.id)
          .delete();
      if (!mounted) return;
      setState(() {
        _products.removeWhere((p) => p.id == product.id);
      });
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Đã xóa "${product.name}"')),
      );
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Lỗi khi xóa sản phẩm: $e')),
      );
    }
  }

  Future<void> _toggleAvailable(Product product, bool value) async {
    try {
      await ProductService.setAvailable(product.id, value);
      if (!mounted) return;
      setState(() {
        final i = _products.indexWhere((p) => p.id == product.id);
        if (i >= 0) _products[i] = product.copyWith(isAvailable: value);
      });
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Lỗi cập nhật trạng thái: $e')),
      );
    }
  }

  Future<void> _editProduct(Product product) async {
    await Navigator.pushNamed(
      context,
      '/edit_product',
      arguments: product.id,
    );
    _loadProducts();
  }

  Future<void> _confirmDeleteProduct(Product product) async {
    final confirmed = await showMeowConfirmDialog(
      context,
      title: 'Xóa sản phẩm',
      message:
          'Xóa “${product.name}” khỏi thực đơn? Thao tác này không thể hoàn tác.',
      confirmLabel: 'Xóa sản phẩm',
      cancelLabel: 'Hủy',
      isDanger: true,
    );
    if (confirmed) {
      await _deleteProduct(product);
    }
  }

  Future<void> _showProductOptions(Product product) async {
    final action = await showDialog<String>(
      context: context,
      builder: (dialogContext) => Dialog(
        backgroundColor: AppColors.surface,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(24)),
        insetPadding: const EdgeInsets.symmetric(horizontal: 24),
        child: Padding(
          padding: const EdgeInsets.all(22),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Text(
                'Tùy chọn sản phẩm',
                style: TextStyle(
                  fontSize: 16,
                  fontWeight: FontWeight.w700,
                  color: AppColors.ink,
                ),
              ),
              const SizedBox(height: 6),
              Text(
                product.name,
                textAlign: TextAlign.center,
                style: const TextStyle(fontSize: 14, color: AppColors.muted),
              ),
              const SizedBox(height: 20),
              MeowPrimaryButton(
                label: 'Chỉnh sửa sản phẩm',
                icon: Icons.edit_outlined,
                height: 48,
                onPressed: () => Navigator.pop(dialogContext, 'edit'),
              ),
              const SizedBox(height: 10),
              MeowSecondaryButton(
                label: 'Xóa sản phẩm',
                icon: Icons.delete_outline_rounded,
                textColor: AppColors.danger,
                backgroundColor: AppColors.dangerSoft,
                borderColor: const Color(0xFFFECDD3),
                onPressed: () => Navigator.pop(dialogContext, 'delete'),
              ),
              const SizedBox(height: 10),
              MeowSecondaryButton(
                label: 'Hủy',
                onPressed: () => Navigator.pop(dialogContext, 'cancel'),
              ),
            ],
          ),
        ),
      ),
    );

    if (!mounted) return;
    if (action == 'edit') {
      await _editProduct(product);
    } else if (action == 'delete') {
      await _confirmDeleteProduct(product);
    }
  }

  @override
  Widget build(BuildContext context) {
    final filtered = _filteredProducts;

    return Scaffold(
      appBar: MeowHeader(
        title: 'Quản lý sản phẩm',
      ),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 8, 16, 12),
            child: MeowSearchField(
              controller: _searchController,
              hintText: _isLoading
                  ? 'Tìm món theo tên'
                  : 'Tìm trong ${_products.length} món',
              onChanged: (value) => setState(() => _searchQuery = value),
            ),
          ),
          Expanded(
            child: _isLoading
                ? const Center(
                    child: CircularProgressIndicator(color: AppColors.brand),
                  )
                : filtered.isEmpty
                    ? MeowEmptyState(
                        icon: Icons.local_cafe_outlined,
                        title: _searchQuery.isNotEmpty
                            ? 'Không tìm thấy món nào'
                            : 'Chưa có món nào',
                        message: _searchQuery.isNotEmpty
                            ? 'Thử tìm bằng tên khác'
                            : 'Bấm "Thêm sản phẩm mới" để tạo món đầu tiên',
                      )
                    : RefreshIndicator(
                        color: AppColors.brand,
                        onRefresh: _loadProducts,
                        child: ListView.separated(
                          padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
                          itemCount: filtered.length,
                          separatorBuilder: (_, _) =>
                              const SizedBox(height: 12),
                          itemBuilder: (context, index) {
                            final product = filtered[index];
                            return _ProductTile(
                              product: product,
                              onTap: () => _showProductOptions(product),
                              onToggle: (v) => _toggleAvailable(product, v),
                              onEdit: () => _editProduct(product),
                              onDelete: () => _confirmDeleteProduct(product),
                            );
                          },
                        ),
                      ),
          ),
          MeowBottomBar(
            child: MeowPrimaryButton(
              label: 'Thêm sản phẩm mới',
              icon: Icons.add_rounded,
              onPressed: () async {
                await Navigator.pushNamed(context, '/add_product');
                _loadProducts();
              },
            ),
          ),
        ],
      ),
    );
  }
}

class _ProductTile extends StatelessWidget {
  final Product product;
  final VoidCallback onTap;
  final ValueChanged<bool> onToggle;
  final VoidCallback onEdit;
  final VoidCallback onDelete;

  const _ProductTile({
    required this.product,
    required this.onTap,
    required this.onToggle,
    required this.onEdit,
    required this.onDelete,
  });

  @override
  Widget build(BuildContext context) {
    final available = product.isAvailable;
    return MeowCard(
      padding: const EdgeInsets.all(10),
      onTap: onTap,
      child: Row(
        children: [
          ClipRRect(
            borderRadius: BorderRadius.circular(12),
            child: SizedBox.square(
              dimension: 104,
              child: CachedNetworkImage(
                imageUrl: product.imageUrl,
                fit: BoxFit.cover,
                placeholder: (_, _) => Container(color: AppColors.soft),
                errorWidget: (_, _, _) => Container(
                  color: AppColors.soft,
                  child: const Icon(Icons.coffee, color: AppColors.brand),
                ),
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
                  style: const TextStyle(
                    fontSize: 14,
                    fontWeight: FontWeight.w700,
                    color: AppColors.ink,
                    height: 1.3,
                  ),
                ),
                const SizedBox(height: 2),
                Text(
                  product.category.isNotEmpty
                      ? product.category
                      : 'Chưa phân loại',
                  style: const TextStyle(fontSize: 12, color: AppColors.muted),
                ),
                const SizedBox(height: 2),
                Text(
                  product.priceLabel,
                  style: const TextStyle(
                    fontSize: 14,
                    fontWeight: FontWeight.w700,
                    color: AppColors.brand,
                  ),
                ),
                Row(
                  children: [
                    MeowSwitch(value: available, onChanged: onToggle),
                    const SizedBox(width: 6),
                    Expanded(
                      child: Text(
                        available ? 'Đang bán' : 'Hết hàng',
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(
                          fontSize: 12,
                          fontWeight: FontWeight.w600,
                          color: available
                              ? AppColors.success
                              : AppColors.danger,
                        ),
                      ),
                    ),
                    _IconAction(
                      tooltip: 'Sửa ${product.name}',
                      icon: Icons.edit_outlined,
                      color: AppColors.brand,
                      onTap: onEdit,
                    ),
                    _IconAction(
                      tooltip: 'Xóa ${product.name}',
                      icon: Icons.delete_outline_rounded,
                      color: AppColors.danger,
                      onTap: onDelete,
                    ),
                  ],
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _IconAction extends StatelessWidget {
  final String tooltip;
  final IconData icon;
  final Color color;
  final VoidCallback onTap;

  const _IconAction({
    required this.tooltip,
    required this.icon,
    required this.color,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) => IconButton(
        tooltip: tooltip,
        padding: EdgeInsets.zero,
        style: IconButton.styleFrom(
          fixedSize: const Size.square(40),
          minimumSize: const Size.square(40),
          tapTargetSize: MaterialTapTargetSize.shrinkWrap,
        ),
        icon: Icon(icon, size: 21, color: color),
        onPressed: onTap,
      );
}
