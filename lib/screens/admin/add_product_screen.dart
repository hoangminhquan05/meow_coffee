import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';

import '../../config/env_config.dart';
import '../../core/firestore_paths.dart';
import '../../models/product.dart';
import '../../services/cloudinary_service.dart';
import '../../widgets/meow_ui.dart';
import '../../widgets/price_inputs.dart';
import '../../widgets/product_attributes_inputs.dart';
import '../../widgets/product_form.dart';

class AddProductScreen extends StatefulWidget {
  const AddProductScreen({super.key});

  @override
  State<AddProductScreen> createState() => _AddProductScreenState();
}

class _AddProductScreenState extends State<AddProductScreen> {
  final _nameController = TextEditingController();
  final _price = PriceFormController();
  final _categoryController = TextEditingController();
  final _descriptionController = TextEditingController();
  final _attrs = ProductAttributesController();
  final _picker = ImagePicker();

  XFile? _pickedImage;
  bool _isUploading = false;

  @override
  void dispose() {
    _nameController.dispose();
    _price.dispose();
    _categoryController.dispose();
    _descriptionController.dispose();
    _attrs.dispose();
    super.dispose();
  }

  Future<void> _pickImage() async {
    if (_isUploading) return;
    final file = await _picker.pickImage(source: ImageSource.gallery);
    if (file != null && mounted) {
      setState(() => _pickedImage = file);
    }
  }

  Future<void> _submitProduct() async {
    final name = _nameController.text.trim();
    final category = _categoryController.text.trim();
    final description = _descriptionController.text.trim();
    final prices = _price.build();

    if (name.isEmpty ||
        prices == null ||
        category.isEmpty ||
        description.isEmpty ||
        _pickedImage == null) {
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
      final imageUrl = await CloudinaryService.instance.uploadImage(
        _pickedImage!,
        folder: EnvConfig.cloudinaryFolderProducts,
      );

      await FirebaseFirestore.instance.collection(FsCollections.products).add({
        ...Product(
          name: name,
          category: category,
          description: description,
          imageUrl: imageUrl,
          prices: prices,
          ingredients: _attrs.ingredients,
          temperature: _attrs.temperature,
          tastes: _attrs.tastes,
        ).toMap(),
        'created_at': FieldValue.serverTimestamp(),
      });

      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Thêm sản phẩm thành công!')),
      );
      Navigator.pop(context);
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text('Lỗi thêm sản phẩm: $e')));
    } finally {
      if (mounted) setState(() => _isUploading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: const MeowHeader(title: 'Thêm sản phẩm'),
      body: ProductForm(
        name: _nameController,
        category: _categoryController,
        description: _descriptionController,
        price: _price,
        attributes: _attrs,
        pickedImage: _pickedImage,
        busy: _isUploading,
        onPickImage: _pickImage,
      ),
      bottomNavigationBar: MeowBottomBar(
        child: MeowPrimaryButton(
          label: 'Thêm sản phẩm',
          isLoading: _isUploading,
          onPressed: _submitProduct,
        ),
      ),
    );
  }
}
