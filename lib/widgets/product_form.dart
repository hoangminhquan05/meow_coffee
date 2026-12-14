import 'package:cached_network_image/cached_network_image.dart';
import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';

import '../theme/app_theme.dart';
import 'meow_ui.dart';
import 'picked_image.dart';
import 'price_inputs.dart';
import 'product_attributes_inputs.dart';

/// Thân trang thêm và sửa món: ảnh, thông tin, giá, thành phần và vị.
class ProductForm extends StatelessWidget {
  final TextEditingController name;
  final TextEditingController category;
  final TextEditingController description;
  final PriceFormController price;
  final ProductAttributesController attributes;
  final XFile? pickedImage;
  final String currentImageUrl;
  final bool busy;
  final VoidCallback onPickImage;

  const ProductForm({
    super.key,
    required this.name,
    required this.category,
    required this.description,
    required this.price,
    required this.attributes,
    required this.pickedImage,
    this.currentImageUrl = '',
    required this.busy,
    required this.onPickImage,
  });

  static const _gap = SizedBox(height: 12);

  @override
  Widget build(BuildContext context) => SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            MeowSection(
              title: 'Ảnh sản phẩm',
              children: [
                // Khung vuông, rộng bằng ô nhập (khung ngang sẽ cắt mất ảnh).
                Material(
                  color: AppColors.soft,
                  borderRadius: BorderRadius.circular(12),
                  clipBehavior: Clip.antiAlias,
                  child: InkWell(
                    onTap: busy ? null : onPickImage,
                    child: AspectRatio(aspectRatio: 1, child: _image()),
                  ),
                ),
              ],
            ),
            _gap,
            MeowSection(
              title: 'Thông tin món',
              children: [
                MeowFormField(
                  label: 'Tên sản phẩm *',
                  controller: name,
                  hintText: 'Nhập tên sản phẩm',
                ),
                const SizedBox(height: 16),
                MeowFormField(
                  label: 'Danh mục *',
                  controller: category,
                  hintText: 'Cà phê, Trà, Bánh...',
                ),
                const SizedBox(height: 16),
                MeowFormField(
                  label: 'Mô tả sản phẩm *',
                  controller: description,
                  hintText: 'Nhập mô tả sản phẩm',
                  maxLines: 3,
                ),
              ],
            ),
            _gap,
            MeowSection(
              title: 'Giá bán',
              children: [PriceInputs(controller: price)],
            ),
            _gap,
            MeowSection(
              title: 'Thành phần và vị',
              subtitle: 'Không hiện ở trang món của khách; trợ lý ảo dùng để gợi ý món',
              children: [
                ProductAttributesInputs(controller: attributes, enabled: !busy),
              ],
            ),
          ],
        ),
      );

  Widget _image() {
    if (busy) {
      return const Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          CircularProgressIndicator(color: AppColors.brand),
          SizedBox(height: 10),
          Text(
            'Đang tải lên...',
            style: TextStyle(fontSize: 14, color: AppColors.brand),
          ),
        ],
      );
    }
    final picked = pickedImage;
    if (picked == null && currentImageUrl.isEmpty) {
      return const Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Icon(
            Icons.add_photo_alternate_outlined,
            size: 36,
            color: AppColors.brand,
          ),
          SizedBox(height: 10),
          Text(
            'Chọn ảnh sản phẩm',
            style: TextStyle(
              fontSize: 15,
              fontWeight: FontWeight.w600,
              color: AppColors.brand,
            ),
          ),
          SizedBox(height: 4),
          Text(
            'Nhấn để chọn ảnh từ thư viện',
            style: TextStyle(fontSize: 12, color: AppColors.muted),
          ),
        ],
      );
    }
    return Stack(
      fit: StackFit.expand,
      children: [
        if (picked != null)
          PickedImage(
            file: picked,
            width: double.infinity,
            height: double.infinity,
            fit: BoxFit.cover,
          )
        else
          CachedNetworkImage(imageUrl: currentImageUrl, fit: BoxFit.cover),
        Positioned(
          right: 12,
          bottom: 12,
          child: Container(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
            decoration: BoxDecoration(
              color: Colors.black.withValues(alpha: 0.6),
              borderRadius: BorderRadius.circular(999),
            ),
            child: const Text(
              'Đổi ảnh',
              style: TextStyle(
                fontSize: 12,
                fontWeight: FontWeight.w600,
                color: Colors.white,
              ),
            ),
          ),
        ),
      ],
    );
  }
}
