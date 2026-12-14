import 'package:cached_network_image/cached_network_image.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../models/product.dart';
import '../../providers/session_provider.dart';
import '../../services/product_service.dart';
import '../../theme/app_theme.dart';
import '../../utils/formatters.dart';
import '../../widgets/add_to_cart_sheet.dart';
import '../../widgets/meow_ui.dart';

/// Chi tiết món (L1): chọn size và nóng/lạnh (bắt buộc, không chọn sẵn), số lượng, ghi chú.
class ProductDetailScreen extends StatefulWidget {
  final String productId;

  const ProductDetailScreen({super.key, required this.productId});

  @override
  State<ProductDetailScreen> createState() => _ProductDetailScreenState();
}

class _ProductDetailScreenState extends State<ProductDetailScreen> {
  late final Stream<Product?> _productStream = ProductService.watchOne(
    widget.productId,
  );
  final _noteController = TextEditingController();
  String? _size;
  ProductTemperature? _temperature;
  int _quantity = 1;

  @override
  void dispose() {
    _noteController.dispose();
    super.dispose();
  }

  void _addToCart(Product product, String size) {
    // Quán đổi món sang chỉ nóng / chỉ lạnh khi đang xem → bỏ lựa chọn cũ.
    final temperature = product.needsTemperatureChoice ? _temperature : null;
    try {
      addToRightCart(
        context,
        product,
        size: size,
        quantity: _quantity,
        note: _noteController.text,
        temperature: temperature,
      );
    } on StateError catch (e) {
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text(e.message)));
      return;
    }
    final label =
        '$_quantity × ${Product.itemLabel(product.name, size, temperature)}';
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text('Đã thêm $label vào giỏ hàng'),
        duration: const Duration(seconds: 2),
      ),
    );
    Navigator.pop(context);
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: const MeowHeader(title: 'Chi tiết sản phẩm'),
      body: StreamBuilder<Product?>(
        stream: _productStream,
        builder: (context, snapshot) {
          if (snapshot.hasError) {
            return _ErrorView(
              message: 'Không thể tải sản phẩm: ${snapshot.error}',
            );
          }
          if (snapshot.connectionState == ConnectionState.waiting &&
              !snapshot.hasData) {
            return const Center(
              child: CircularProgressIndicator(color: AppColors.brand),
            );
          }
          final product = snapshot.data;
          if (product == null) {
            return const _ErrorView(message: 'Không tìm thấy sản phẩm');
          }
          return _buildDetailContent(product);
        },
      ),
    );
  }

  Widget _buildDetailContent(Product product) {
    // Món không chia size → size cố định 'default'.
    final size = product.hasSizes
        ? (product.sizes.contains(_size) ? _size : null)
        : Product.defaultSize;
    final soldOut = !product.isAvailable;
    final unit = size == null ? 0 : product.priceOf(size);
    final missing = missingChoiceLabel(product, size, _temperature);
    // Khách → giỏ online, NV/admin → giỏ tại quầy; shipper chỉ xem món.
    final session = context.watch<SessionProvider>();
    final canSell = !session.isShipper;
    // Thành phần và vị chỉ cho NV/admin xem; khách hỏi trợ lý AI để được gợi ý.
    final showRecipe = session.isSeller;

    return Column(
      children: [
        Expanded(
          child: SingleChildScrollView(
            padding: const EdgeInsets.fromLTRB(16, 8, 16, 20),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                // Ảnh vuông, rộng bằng các thẻ bên dưới.
                ClipRRect(
                  borderRadius: BorderRadius.circular(20),
                  child: AspectRatio(
                    aspectRatio: 1,
                    child: CachedNetworkImage(
                      imageUrl: product.imageUrl,
                      fit: BoxFit.cover,
                      // Đang tải → vòng quay; món chưa có ảnh / lỗi → ô ly
                      // cà phê, giống thẻ món ở danh sách (B3).
                      placeholder: (_, _) => Container(
                        color: AppColors.soft,
                        alignment: Alignment.center,
                        child: const SizedBox(
                          width: 28,
                          height: 28,
                          child: CircularProgressIndicator(
                            strokeWidth: 2.5,
                            color: AppColors.brand,
                          ),
                        ),
                      ),
                      errorWidget: (_, _, _) => Container(
                        color: AppColors.soft,
                        alignment: Alignment.center,
                        child: const Icon(
                          Icons.coffee,
                          size: 72,
                          color: AppColors.brand,
                        ),
                      ),
                    ),
                  ),
                ),
                const SizedBox(height: 16),
                MeowCard(
                  padding: const EdgeInsets.all(20),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const SizedBox(width: double.infinity), // mô tả ngắn vẫn rộng hết khung
                      Text(
                        product.name,
                        style: const TextStyle(
                          fontSize: 22,
                          fontWeight: FontWeight.w800,
                          color: AppColors.inkSlate,
                          letterSpacing: -0.5,
                          height: 1.25,
                        ),
                      ),
                      const SizedBox(height: 4),
                      Text(
                        product.priceLabel,
                        style: const TextStyle(
                          fontSize: 18,
                          fontWeight: FontWeight.w700,
                          color: AppColors.brand,
                        ),
                      ),
                      const SizedBox(height: 10),
                      Container(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 8,
                          vertical: 3,
                        ),
                        decoration: BoxDecoration(
                          color: soldOut ? AppColors.dangerSoft : AppColors.bg,
                          borderRadius: BorderRadius.circular(6),
                        ),
                        child: Text(
                          soldOut ? '● Hết hàng' : '● Đang phục vụ',
                          style: TextStyle(
                            fontSize: 12,
                            fontWeight: FontWeight.w600,
                            color: soldOut
                                ? AppColors.danger
                                : AppColors.success,
                          ),
                        ),
                      ),
                      const SizedBox(height: 12),
                      Text(
                        product.description.isNotEmpty ? product.description : 'Đồ uống pha chế từ nguyên liệu tươi ngon chọn lọc tại Meow Coffee.',
                        style: const TextStyle(
                          fontSize: 14,
                          color: AppColors.muted,
                          height: 1.55,
                        ),
                      ),
                      if (product.temperature != null ||
                          (showRecipe &&
                              (product.ingredients.isNotEmpty ||
                                  product.tastes.isNotEmpty))) ...[
                        const SizedBox(height: 12),
                        _ProductAttributes(
                          product: product,
                          showRecipe: showRecipe,
                        ),
                      ],
                    ],
                  ),
                ),
                if (!soldOut && canSell) ...[
                  const SizedBox(height: 16),
                  MeowCard(
                    padding: const EdgeInsets.fromLTRB(20, 4, 20, 20),
                    child: SizeQuantityNoteForm(
                      product: product,
                      size: size,
                      temperature: _temperature,
                      quantity: _quantity,
                      noteController: _noteController,
                      onSizeChanged: (s) => setState(() => _size = s),
                      onTemperatureChanged: (t) =>
                          setState(() => _temperature = t),
                      onQuantityChanged: (q) => setState(() => _quantity = q),
                    ),
                  ),
                ],
              ],
            ),
          ),
        ),
        Container(
          decoration: const BoxDecoration(
            color: AppColors.surface,
            border: Border(top: BorderSide(color: AppColors.borderSubtle)),
          ),
          child: SafeArea(
            top: false,
            child: Padding(
              padding: const EdgeInsets.fromLTRB(16, 12, 16, 16),
              child: MeowPrimaryButton(
                label: !canSell
                    ? 'Chỉ xem món'
                    : soldOut
                    ? 'Món đang hết hàng'
                    : missing ??
                          'Thêm vào giỏ • ${formatMoney(unit * _quantity)}',
                icon: Icons.shopping_bag_outlined,
                onPressed: (!canSell || soldOut || missing != null)
                    ? null
                    : () => _addToCart(product, size!),
              ),
            ),
          ),
        ),
      ],
    );
  }
}

class _ErrorView extends StatelessWidget {
  final String message;

  const _ErrorView({required this.message});

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(
              message,
              textAlign: TextAlign.center,
              style: const TextStyle(
                color: AppColors.danger,
                fontWeight: FontWeight.w600,
              ),
            ),
            const SizedBox(height: 16),
            SizedBox(
              width: 160,
              child: MeowSecondaryButton(
                label: 'Quay lại',
                onPressed: () => Navigator.pop(context),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// Thành phần + nóng/lạnh + vị do admin nhập (chỉ hiện phần đã có dữ liệu).
/// [showRecipe] = false: chỉ hiện nóng/lạnh.
class _ProductAttributes extends StatelessWidget {
  final Product product;
  final bool showRecipe;

  const _ProductAttributes({required this.product, required this.showRecipe});

  @override
  Widget build(BuildContext context) {
    const labelStyle = TextStyle(
      fontSize: 13,
      fontWeight: FontWeight.w700,
      color: AppColors.ink,
    );
    const valueStyle = TextStyle(
      fontSize: 13,
      color: AppColors.muted,
      height: 1.5,
    );
    final ingredients = showRecipe ? product.ingredients : const <String>[];
    final tastes = showRecipe ? product.tastes : const <ProductTaste>[];
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        if (ingredients.isNotEmpty)
          Text.rich(
            TextSpan(
              children: [
                const TextSpan(text: 'Thành phần: ', style: labelStyle),
                TextSpan(
                  text: ingredients.join(', '),
                  style: valueStyle,
                ),
              ],
            ),
          ),
        if (product.temperature != null) ...[
          if (ingredients.isNotEmpty) const SizedBox(height: 4),
          Text.rich(
            TextSpan(
              children: [
                const TextSpan(text: 'Phục vụ: ', style: labelStyle),
                TextSpan(text: product.temperature!.label, style: valueStyle),
              ],
            ),
          ),
        ],
        if (tastes.isNotEmpty) ...[
          if (ingredients.isNotEmpty || product.temperature != null)
            const SizedBox(height: 4),
          Text.rich(
            TextSpan(
              children: [
                const TextSpan(text: 'Vị: ', style: labelStyle),
                TextSpan(
                  text: tastes
                      .map((t) => t.label.toLowerCase())
                      .join(', '),
                  style: valueStyle,
                ),
              ],
            ),
          ),
        ],
      ],
    );
  }
}
