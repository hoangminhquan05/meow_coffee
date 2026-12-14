import 'package:firebase_auth/firebase_auth.dart';
import 'package:flutter/material.dart';

import '../../utils/autofill.dart';
import '../../widgets/meow_ui.dart';

class ResetPasswordScreen extends StatefulWidget {
  final String phone;

  const ResetPasswordScreen({
    super.key,
    required this.phone,
  });

  @override
  State<ResetPasswordScreen> createState() => _ResetPasswordScreenState();
}

class _ResetPasswordScreenState extends State<ResetPasswordScreen> {
  final _newPasswordController = TextEditingController();
  final _confirmPasswordController = TextEditingController();
  bool _isLoading = false;

  @override
  void dispose() {
    _newPasswordController.dispose();
    _confirmPasswordController.dispose();
    super.dispose();
  }

  bool _isStrongPassword(String password) {
    final hasDigit = RegExp(r'\d').hasMatch(password);
    final hasSpecial = RegExp(r'[^a-zA-Z0-9]').hasMatch(password);
    return password.length >= 8 && hasDigit && hasSpecial;
  }

  Future<void> _updatePassword() async {
    final newPassword = _newPasswordController.text;
    final confirmPassword = _confirmPasswordController.text;

    if (newPassword.isEmpty || confirmPassword.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Vui lòng nhập đầy đủ thông tin')),
      );
      return;
    }
    if (newPassword != confirmPassword) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Mật khẩu không khớp')),
      );
      return;
    }
    if (!_isStrongPassword(newPassword)) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text(
            'Mật khẩu phải có ít nhất 8 ký tự, bao gồm số và ký tự đặc biệt',
          ),
        ),
      );
      return;
    }

    setState(() => _isLoading = true);
    try {
      await FirebaseAuth.instance.currentUser?.updatePassword(newPassword);
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Đổi mật khẩu thành công!')),
      );
      endAutofillSession(); // gỡ form ẩn chứa mật khẩu (web)
      Navigator.pushNamedAndRemoveUntil(context, '/login', (route) => false);
    } on FirebaseAuthException catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('Đổi mật khẩu thất bại: ${e.message ?? e.code}'),
        ),
      );
    } finally {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: const MeowHeader(title: 'Đặt lại mật khẩu'),
      body: SafeArea(
        top: false,
        child: MeowFormPage(
          children: [
            const MeowEditorialHero(
              title: 'Tạo mật khẩu mới',
              subtitle:
                  'Đặt mật khẩu mới để tiếp tục sử dụng tài khoản Meow Coffee.',
            ),
            const SizedBox(height: 20),
            MeowPasswordField(
              label: 'Mật khẩu mới',
              controller: _newPasswordController,
            ),
            const SizedBox(height: 18),
            MeowPasswordField(
              label: 'Nhập lại mật khẩu mới',
              controller: _confirmPasswordController,
            ),
            const SizedBox(height: 22),
            MeowPrimaryButton(
              label: 'Đặt lại mật khẩu',
              isLoading: _isLoading,
              onPressed: _updatePassword,
            ),
            const SizedBox(height: 14),
            MeowSecondaryButton(
              label: 'Quay lại đăng nhập',
              onPressed: () => Navigator.pushNamedAndRemoveUntil(
                context,
                '/login',
                (route) => false,
              ),
            ),
          ],
        ),
      ),
    );
  }
}
