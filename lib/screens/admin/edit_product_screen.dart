import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';

import '../../config/env_config.dart';
import '../../core/firestore_paths.dart';
import '../../models/product.dart';
import '../../services/cloudinary_service.dart';
import '../../theme/app_theme.dart';
import '../../widgets/meow_ui.dart';
import '../../widgets/price_inputs.dart';
import '../../widgets/product_attributes_inputs.dart';
import '../../widgets/product_form.dart';

class EditProductScreen extends StatefulWidget {
  final String? productId;

  const EditProductScreen({super.key, required this.productId});

  @override
  State<EditProductScreen> createState() => _EditProductScreenState();
}

class _EditProductScreenState extends State<EditProductScreen> {
  final _nameController = TextEditingController();
  final _price = PriceFormController();
  final _categoryController = TextEditingController();
  final _descriptionController = TextEditingController();
  final _attrs = ProductAttributesController();
  final _picker = ImagePicker();

  String _currentImageUrl = '';
  XFile? _pickedImage;
  bool _isLoading = true;
  bool _isUploading = false;

  @override
  void initState() {
    super.initState();
    _loadProduct();
  }

  @override
  void dispose() {
    _nameController.dispose();
    _price.dispose();
    _categoryController.dispose();
    _descriptionController.dispose();
    _attrs.dispose();
    super.dispose();
  }

  Future<void> _loadProduct() async {
    final id = widget.productId;
    if (id == null || id.isEmpty) {
      setState(() => _isLoading = false);
      return;
    }

    try {
      final doc = await FirebaseFirestore.instance
          .collection(FsCollections.products)
          .doc(id)
          .get();
      if (!mounted) return;
      if (doc.exists) {
        final product = Product.fromDoc(doc);
        _nameController.text = product.name;
        _price.load(product.prices);
        _categoryController.text = product.category;
        _descriptionController.text = product.description;
        _currentImageUrl = product.imageUrl;
        _attrs.load(product);
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text('Lỗi khi tải sản phẩm: $e')));
      }
    } finally {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  Future<void> _pickImage() async {
    if (_isUploading) return;
    final file = await _picker.pickImage(source: ImageSource.gallery);
    if (file != null && mounted) {
      setState(() => _pickedImage = file);
    }
  }

  Future<void> _updateProduct() async {
    final id = widget.productId;
    final name = _nameController.text.trim();
    final prices = _price.build();
    final category = _categoryController.text.trim();
    final description = _descriptionController.text.trim();

    if (id == null ||
        id.isEmpty ||
        name.isEmpty ||
        prices == null ||
        category.isEmpty ||
        description.isEmpty ||
        (_pickedImage == null && _currentImageUrl.isEmpty)) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Vui lòng điền đầy đủ thông tin bắt buộc (*)'),
        ),
      );
      return;
    }

    final attrError = _attrs.addFromInput();
    if (attrError != null) {
      setState(() {});
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text(attrError)));
      return;
    }

    setState(() => _isUploading = true);
    try {
      var imageUrl = _currentImageUrl;
      if (_pickedImage != null) {
        imageUrl = await CloudinaryService.instance.uploadImage(
          _pickedImage!,
          folder: EnvConfig.cloudinaryFolderProducts,
        );
      }

      // Không đụng tới is_available; đơn cũ giữ nguyên bản chụp (Q5).
      await FirebaseFirestore.instance
          .collection(FsCollections.products)
          .doc(id)
          .update({
            'name': name,
            'price': prices,
            'description': description,
            'category': category,
            'image_url': imageUrl,
            ...Product.attributesMap(
              _attrs.ingredients,
              _attrs.temperature,
              _attrs.tastes,
            ),
          });

      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Cập nhật sản phẩm thành công!')),
      );
      Navigator.pop(context);
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text('Lỗi cập nhật sản phẩm: $e')));
    } finally {
      if (mounted) setState(() => _isUploading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: const MeowHeader(title: 'Sửa sản phẩm'),
      body: _isLoading
          ? const Center(
              child: CircularProgressIndicator(color: AppColors.brand),
            )
          : ProductForm(
              name: _nameController,
              category: _categoryController,
              description: _descriptionController,
              price: _price,
              attributes: _attrs,
              pickedImage: _pickedImage,
              currentImageUrl: _currentImageUrl,
              busy: _isUploading,
              onPickImage: _pickImage,
            ),
      bottomNavigationBar: _isLoading
          ? null
          : MeowBottomBar(
              child: Row(
                children: [
                  Expanded(
                    child: MeowSecondaryButton(
                      label: 'Hủy',
                      onPressed: () => Navigator.pop(context),
                    ),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    flex: 2,
                    child: MeowPrimaryButton(
                      label: 'Lưu thay đổi',
                      isLoading: _isUploading,
                      onPressed: _updateProduct,
                    ),
                  ),
                ],
              ),
            ),
    );
  }
}
