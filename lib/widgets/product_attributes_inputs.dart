import 'package:flutter/material.dart';

import '../models/product.dart';
import '../theme/app_theme.dart';
import 'meow_ui.dart';

/// Trạng thái ô nhập thành phần + nóng/lạnh + vị cho màn thêm/sửa sản phẩm.
/// Không bắt buộc: để trống nghĩa là "chưa nhập", chatbot sẽ không đoán.
class ProductAttributesController {
  final input = TextEditingController();
  List<String> ingredients = [];
  ProductTemperature? temperature;
  List<ProductTaste> tastes = [];

  void load(Product product) {
    ingredients = [...product.ingredients];
    temperature = product.temperature;
    tastes = [...product.tastes];
    input.clear();
  }

  /// Thêm các mục đang gõ trong ô (cho phép nhiều mục cách nhau bởi dấu phẩy).
  /// Trả về thông báo lỗi, hoặc null nếu hợp lệ (kể cả khi ô trống).
  String? addFromInput() {
    final parts = Product.cleanIngredients(input.text.split(','));
    if (parts.isEmpty) {
      input.clear();
      return null;
    }
    for (final p in parts) {
      if (p.length > Product.maxIngredientLength) {
        return 'Mỗi thành phần tối đa ${Product.maxIngredientLength} ký tự';
      }
    }
    final merged = Product.cleanIngredients([...ingredients, ...parts]);
    if (merged.length > Product.maxIngredients) {
      return 'Tối đa ${Product.maxIngredients} thành phần';
    }
    ingredients = merged;
    input.clear();
    return null;
  }

  void remove(String item) {
    ingredients = [...ingredients]..remove(item);
  }

  void dispose() => input.dispose();
}

class ProductAttributesInputs extends StatefulWidget {
  final ProductAttributesController controller;
  final bool enabled;

  const ProductAttributesInputs({
    super.key,
    required this.controller,
    this.enabled = true,
  });

  @override
  State<ProductAttributesInputs> createState() =>
      _ProductAttributesInputsState();
}

class _ProductAttributesInputsState extends State<ProductAttributesInputs> {
  String? _error;

  void _add() {
    final error = widget.controller.addFromInput();
    setState(() => _error = error);
  }

  static const _labelStyle = TextStyle(
    fontSize: 11,
    fontWeight: FontWeight.w600,
    color: AppColors.muted,
    letterSpacing: 0.5,
  );

  @override
  Widget build(BuildContext context) {
    final c = widget.controller;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        MeowFormField(
          label: 'THÀNH PHẦN (${c.ingredients.length}/${Product.maxIngredients})',
          controller: c.input,
          hintText: 'VD: trà đen, đào, sả — Enter để thêm',
          textInputAction: TextInputAction.done,
          onSubmitted: widget.enabled ? (_) => _add() : null,
          readOnly: !widget.enabled,
          suffixIcon: IconButton(
            tooltip: 'Thêm thành phần',
            icon: const Icon(Icons.add_circle_outline, color: AppColors.brand),
            onPressed: widget.enabled ? _add : null,
          ),
        ),
        const SizedBox(height: 6),
        if (_error != null)
          Text(
            _error!,
            style: const TextStyle(fontSize: 11.5, color: AppColors.danger),
          )
        else if (c.ingredients.isEmpty)
          const Text(
            'Chưa nhập thành phần. Có thể để trống nếu chưa rõ.',
            style: TextStyle(fontSize: 11.5, color: AppColors.muted),
          ),
        if (c.ingredients.isNotEmpty) ...[
          const SizedBox(height: 4),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              for (final item in c.ingredients)
                InputChip(
                  label: Text(item),
                  labelStyle: const TextStyle(
                    fontSize: 13,
                    color: AppColors.ink,
                    fontWeight: FontWeight.w500,
                  ),
                  backgroundColor: AppColors.soft,
                  side: const BorderSide(color: AppColors.softBorder),
                  deleteIcon: const Icon(Icons.close, size: 16),
                  deleteIconColor: AppColors.muted,
                  deleteButtonTooltipMessage: 'Xóa',
                  onDeleted: widget.enabled
                      ? () => setState(() {
                            c.remove(item);
                            _error = null;
                          })
                      : null,
                ),
            ],
          ),
        ],
        const SizedBox(height: 16),
        const Text('NÓNG / LẠNH', style: _labelStyle),
        const SizedBox(height: 8),
        Wrap(
          spacing: 8,
          runSpacing: 8,
          children: [
            _tempChip(null, 'Chưa đặt'),
            for (final t in ProductTemperature.values) _tempChip(t, t.label),
          ],
        ),
        const SizedBox(height: 16),
        const Text('VỊ (CHỌN MỘT HOẶC NHIỀU)', style: _labelStyle),
        const SizedBox(height: 8),
        Wrap(
          spacing: 8,
          runSpacing: 8,
          children: [
            for (final t in ProductTaste.values) _tasteChip(t),
          ],
        ),
        if (c.tastes.isEmpty) ...[
          const SizedBox(height: 6),
          const Text(
            'Chưa chọn vị. Có thể để trống nếu chưa rõ.',
            style: TextStyle(fontSize: 11.5, color: AppColors.muted),
          ),
        ],
      ],
    );
  }

  Widget _tempChip(ProductTemperature? value, String label) {
    final c = widget.controller;
    final selected = c.temperature == value;
    return ChoiceChip(
      label: Text(label),
      selected: selected,
      showCheckmark: false,
      labelStyle: TextStyle(
        fontSize: 13,
        fontWeight: FontWeight.w600,
        color: selected ? Colors.white : AppColors.ink,
      ),
      selectedColor: AppColors.brand,
      backgroundColor: AppColors.surface,
      side: BorderSide(color: selected ? AppColors.brand : AppColors.border),
      onSelected: widget.enabled
          ? (_) => setState(() => c.temperature = value)
          : null,
    );
  }

  Widget _tasteChip(ProductTaste taste) {
    final c = widget.controller;
    final selected = c.tastes.contains(taste);
    return FilterChip(
      label: Text(taste.label),
      selected: selected,
      checkmarkColor: Colors.white,
      labelStyle: TextStyle(
        fontSize: 13,
        fontWeight: FontWeight.w600,
        color: selected ? Colors.white : AppColors.ink,
      ),
      selectedColor: AppColors.brand,
      backgroundColor: AppColors.surface,
      side: BorderSide(color: selected ? AppColors.brand : AppColors.border),
      onSelected: widget.enabled
          ? (_) => setState(
                () => c.tastes = ProductTaste.toggle(c.tastes, taste),
              )
          : null,
    );
  }
}
