import 'package:cached_network_image/cached_network_image.dart';
import 'package:flutter/material.dart';

import '../services/assistant_service.dart';
import '../theme/app_theme.dart';
import '../utils/formatters.dart';
import 'menu_overlay.dart';

/// Khối gợi ý món trong bong bóng trợ lý: 2 tab "Dành cho bạn" | "Bán chạy", mỗi tab ≤ 5 thẻ món,
/// cuối khối là nút "Xem menu" mở bảng menu phủ lên khung chat.
///
/// Mở sẵn tab [RecommendTabs.defaultTab]; tab rỗng thì ẩn (còn 1 tab → không có nút chuyển).
/// Tab đang chọn chỉ là trạng thái giao diện của tin nhắn này, không gửi lên server.
class RecommendCards extends StatefulWidget {
  final RecommendTabs tabs;

  /// Hiện chú thích [RecommendTabs.note] dưới tab "Dành cho bạn" (nếu có).
  final bool showNote;

  /// Bấm thẻ món; mặc định mở trang chi tiết món.
  final void Function(RecommendItem item)? onOpen;

  /// Bấm "Xem menu"; mặc định mở [showMenuOverlay].
  final VoidCallback? onMenu;

  const RecommendCards(
      {super.key, required this.tabs, this.showNote = false, this.onOpen, this.onMenu});

  @override
  State<RecommendCards> createState() => _RecommendCardsState();
}

class _RecommendCardsState extends State<RecommendCards> {
  late RecommendTab _tab = _initial();

  RecommendTab _initial() {
    final t = widget.tabs;
    if (t.personal.isEmpty) return RecommendTab.popular;
    if (t.popular.isEmpty) return RecommendTab.personal;
    return t.defaultTab;
  }

  @override
  Widget build(BuildContext context) {
    final t = widget.tabs;
    final note = widget.showNote && _tab == RecommendTab.personal ? t.note : null;
    final both = t.personal.isNotEmpty && t.popular.isNotEmpty;
    final items = _tab == RecommendTab.personal ? t.personal : t.popular;
    return Container(
      key: const Key('recommend-cards'),
      padding: const EdgeInsets.all(8),
      decoration: BoxDecoration(
        color: AppColors.surface,
        border: Border.all(color: AppColors.border),
        borderRadius: BorderRadius.circular(16),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        mainAxisSize: MainAxisSize.min,
        children: [
          if (both)
            Padding(
              padding: const EdgeInsets.only(bottom: 6),
              child: Row(
                children: [
                  _TabChip(
                    key: const Key('tab-personal'),
                    label: 'Dành cho bạn',
                    selected: _tab == RecommendTab.personal,
                    onTap: () => setState(() => _tab = RecommendTab.personal),
                  ),
                  const SizedBox(width: 6),
                  _TabChip(
                    key: const Key('tab-popular'),
                    label: 'Bán chạy',
                    selected: _tab == RecommendTab.popular,
                    onTap: () => setState(() => _tab = RecommendTab.popular),
                  ),
                ],
              ),
            )
          else
            Padding(
              padding: const EdgeInsets.fromLTRB(4, 2, 4, 6),
              child: Text(
                _tab == RecommendTab.personal ? 'Dành cho bạn' : 'Bán chạy',
                style: const TextStyle(fontWeight: FontWeight.w700, color: AppColors.brand),
              ),
            ),
          for (final item in items)
            _ItemCard(item: item, onTap: () => _open(context, item)),
          if (note != null)
            Padding(
              padding: const EdgeInsets.fromLTRB(4, 4, 4, 2),
              child: Text(note,
                  style: const TextStyle(color: AppColors.muted, fontSize: 11.5,
                      fontStyle: FontStyle.italic)),
            ),
          Padding(
            padding: const EdgeInsets.fromLTRB(4, 6, 4, 2),
            child: OutlinedButton.icon(
              key: const Key('recommend-menu'),
              onPressed: widget.onMenu ?? () => showMenuOverlay(context),
              icon: const Icon(Icons.menu_book_outlined, size: 17),
              label: const Text('Xem menu'),
              style: OutlinedButton.styleFrom(
                foregroundColor: AppColors.brand,
                side: const BorderSide(color: AppColors.softBorder),
                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
              ),
            ),
          ),
        ],
      ),
    );
  }

  void _open(BuildContext context, RecommendItem item) {
    final onOpen = widget.onOpen;
    if (onOpen != null) return onOpen(item);
    Navigator.pushNamed(context, '/product_detail', arguments: item.productId);
  }
}

class _TabChip extends StatelessWidget {
  final String label;
  final bool selected;
  final VoidCallback onTap;

  const _TabChip({super.key, required this.label, required this.selected, required this.onTap});

  @override
  Widget build(BuildContext context) => Material(
        color: selected ? AppColors.action : AppColors.soft,
        borderRadius: BorderRadius.circular(20),
        child: InkWell(
          borderRadius: BorderRadius.circular(20),
          onTap: onTap,
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
            child: Text(label,
                style: TextStyle(
                  color: selected ? Colors.white : AppColors.brand,
                  fontWeight: FontWeight.w600,
                  fontSize: 13,
                )),
          ),
        ),
      );
}

class _ItemCard extends StatelessWidget {
  final RecommendItem item;
  final VoidCallback onTap;

  const _ItemCard({required this.item, required this.onTap});

  @override
  Widget build(BuildContext context) {
    final size = item.size == 'default' || item.size.isEmpty ? '' : 'Size ${item.size} · ';
    return InkWell(
      key: Key('recommend-item-${item.productId}'),
      borderRadius: BorderRadius.circular(12),
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.all(4),
        child: Row(
          children: [
            ClipRRect(
              borderRadius: BorderRadius.circular(10),
              child: SizedBox(
                width: 52,
                height: 52,
                child: item.imageUrl.isEmpty
                    ? const _NoImage()
                    : CachedNetworkImage(
                        imageUrl: item.imageUrl,
                        fit: BoxFit.cover,
                        placeholder: (_, _) => const _NoImage(),
                        errorWidget: (_, _, _) => const _NoImage(),
                      ),
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(item.name,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(fontWeight: FontWeight.w700, color: AppColors.ink)),
                  Text('$size${formatMoney(item.price)}',
                      style: const TextStyle(color: AppColors.brand, fontSize: 13)),
                  if (item.reason.isNotEmpty)
                    Text(item.reason,
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(color: AppColors.muted, fontSize: 12)),
                ],
              ),
            ),
            const Icon(Icons.chevron_right_rounded, color: AppColors.muted),
          ],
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

/// 3 nút trả lời câu hỏi vị trí của trợ lý.
class AskLocationButtons extends StatelessWidget {
  final bool busy;
  final VoidCallback onCurrent;
  final VoidCallback onMap;
  final VoidCallback onSkip;

  const AskLocationButtons({
    super.key,
    required this.busy,
    required this.onCurrent,
    required this.onMap,
    required this.onSkip,
  });

  @override
  Widget build(BuildContext context) {
    final style = OutlinedButton.styleFrom(
      foregroundColor: AppColors.brand,
      side: const BorderSide(color: AppColors.softBorder),
      visualDensity: VisualDensity.compact,
    );
    return Wrap(
      spacing: 6,
      runSpacing: 6,
      children: [
        OutlinedButton.icon(
          key: const Key('location-current'),
          onPressed: busy ? null : onCurrent,
          icon: const Icon(Icons.my_location_rounded, size: 16),
          label: const Text('Dùng vị trí hiện tại'),
          style: style,
        ),
        OutlinedButton.icon(
          key: const Key('location-map'),
          onPressed: busy ? null : onMap,
          icon: const Icon(Icons.map_outlined, size: 16),
          label: const Text('Chọn trên bản đồ'),
          style: style,
        ),
        TextButton(
          key: const Key('location-skip'),
          onPressed: busy ? null : onSkip,
          child: const Text('Bỏ qua'),
        ),
      ],
    );
  }
}
