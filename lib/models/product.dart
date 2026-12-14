import 'package:cloud_firestore/cloud_firestore.dart';

import '../utils/formatters.dart';

/// Món phục vụ nóng, lạnh hay cả hai (`products/{id}.temperature`).
/// Thiếu trường = admin chưa đặt (không suy đoán).
enum ProductTemperature {
  hot('hot', 'Nóng'),
  cold('cold', 'Lạnh'),
  both('both', 'Nóng & lạnh');

  final String value;
  final String label;
  const ProductTemperature(this.value, this.label);

  /// Khách chọn một trong hai khi đặt món phục vụ cả nóng và lạnh.
  static const choices = [hot, cold];

  static ProductTemperature? fromValue(Object? raw) {
    for (final t in values) {
      if (t.value == raw) return t;
    }
    return null;
  }

  /// Đọc lựa chọn của một dòng giỏ / đơn; đơn cũ không có trường này → null.
  static ProductTemperature? choiceFromValue(Object? raw) {
    final t = fromValue(raw);
    return choices.contains(t) ? t : null;
  }

  /// Ghi chú món gửi lên Worker: "[Nóng] ít đá". Worker chỉ chép lại ghi chú vào đơn nên
  /// lựa chọn nóng/lạnh của đơn online đi kèm ở đây; [splitNote] tách ra khi đọc đơn.
  static String joinNote(ProductTemperature? choice, String note) =>
      [if (choice != null) '[${choice.label}]', note.trim()].join(' ').trim();

  static (ProductTemperature?, String) splitNote(String note) {
    for (final t in choices) {
      final mark = '[${t.label}]';
      if (note.startsWith(mark)) return (t, note.substring(mark.length).trim());
    }
    return (null, note);
  }
}

/// Vị của món (`products/{id}.tastes`, chọn được nhiều).
/// Danh sách rỗng = admin chưa chọn (không suy đoán).
enum ProductTaste {
  sour('sour', 'Chua'),
  sweet('sweet', 'Ngọt'),
  lessSweet('less_sweet', 'Ít ngọt'),
  bitter('bitter', 'Đắng'),
  creamy('creamy', 'Béo'),
  light('light', 'Thanh');

  final String value;
  final String label;
  const ProductTaste(this.value, this.label);

  /// Bỏ giá trị lạ và trùng, xếp theo thứ tự khai báo.
  /// Dữ liệu có cả "Ngọt" và "Ít ngọt" thì bỏ cả hai vì không biết cái nào đúng.
  static List<ProductTaste> fromValues(Object? raw) {
    if (raw is! List) return const [];
    final found = values.where((t) => raw.contains(t.value)).toSet();
    if (found.containsAll([sweet, lessSweet])) {
      found.removeAll([sweet, lessSweet]);
    }
    return List.unmodifiable(found);
  }

  /// Bật/tắt một vị; "Ngọt" và "Ít ngọt" loại trừ nhau.
  static List<ProductTaste> toggle(
    List<ProductTaste> current,
    ProductTaste taste,
  ) {
    final next = current.toSet();
    if (!next.remove(taste)) {
      next.add(taste);
      if (taste == sweet) next.remove(lessSweet);
      if (taste == lessSweet) next.remove(sweet);
    }
    return values.where(next.contains).toList();
  }
}

/// Sản phẩm trong `products/{id}`.
/// Giá theo size: `price: {S, M, L}`; món không chia size: `price: {default}`.
/// `ingredients`: thành phần do admin nhập (rỗng = chưa nhập).
class Product {
  static const defaultSize = 'default';
  static const sizeOrder = ['S', 'M', 'L'];

  /// Giới hạn khi admin nhập thành phần.
  static const maxIngredients = 15;
  static const maxIngredientLength = 40;

  final String id;
  final String name;
  final String category;
  final String description;
  final String imageUrl;
  final Map<String, int> prices;
  final bool isAvailable;
  final List<String> ingredients;
  final ProductTemperature? temperature;
  final List<ProductTaste> tastes;
  final DateTime? createdAt;

  const Product({
    this.id = '',
    this.name = '',
    this.category = '',
    this.description = '',
    this.imageUrl = '',
    this.prices = const {},
    this.isAvailable = true,
    this.ingredients = const [],
    this.temperature,
    this.tastes = const [],
    this.createdAt,
  });

  /// Món có chia size (S/M/L) hay không.
  bool get hasSizes =>
      prices.isNotEmpty && !prices.containsKey(defaultSize);

  /// Các size món có, theo thứ tự S → M → L (size lạ xếp cuối).
  List<String> get sizes {
    if (!hasSizes) return const [defaultSize];
    final known = sizeOrder.where(prices.containsKey).toList();
    final others = prices.keys.where((k) => !sizeOrder.contains(k)).toList()
      ..sort();
    return [...known, ...others];
  }

  int priceOf(String size) => prices[size] ?? 0;

  int get minPrice =>
      prices.isEmpty ? 0 : prices.values.reduce((a, b) => a < b ? a : b);

  int get maxPrice =>
      prices.isEmpty ? 0 : prices.values.reduce((a, b) => a > b ? a : b);

  /// "25.000đ" hoặc "25.000đ – 35.000đ".
  String get priceLabel => minPrice == maxPrice
      ? formatMoney(minPrice)
      : '${formatMoney(minPrice)} – ${formatMoney(maxPrice)}';

  /// Giá gọn cho thẻ nhỏ: "25.000đ" hoặc "Từ 25.000đ".
  String get fromPriceLabel => minPrice == maxPrice
      ? formatMoney(minPrice)
      : 'Từ ${formatMoney(minPrice)}';

  /// Món có cả nóng và lạnh → phải chọn một khi đặt.
  bool get needsTemperatureChoice => temperature == ProductTemperature.both;

  /// false khi món chỉ phục vụ kiểu còn lại.
  bool serves(ProductTemperature? choice) =>
      choice == null ||
      temperature == null ||
      temperature == ProductTemperature.both ||
      temperature == choice;

  /// Tên món kèm lựa chọn: "Cà Phê Sữa (M, Nóng)", "Trà Gừng (Nóng)" hoặc "Bánh Flan".
  static String itemLabel(
    String name,
    String size, [
    ProductTemperature? temperature,
  ]) {
    final choices = [if (size != defaultSize) size, ?temperature?.label];
    return choices.isEmpty ? name : '$name (${choices.join(', ')})';
  }

  static String sizeLabel(String size) =>
      size == defaultSize ? '' : 'Size $size';

  static Map<String, int> _parsePrices(dynamic raw) {
    if (raw is Map) {
      final result = <String, int>{};
      raw.forEach((k, v) {
        if (v is num) result[k.toString()] = v.round();
      });
      return result;
    }
    if (raw is num) return {defaultSize: raw.round()};
    return const {};
  }

  /// Chuẩn hóa danh sách thành phần: gộp khoảng trắng, bỏ mục rỗng,
  /// bỏ trùng (không phân biệt hoa thường), giữ thứ tự nhập.
  static List<String> cleanIngredients(Iterable<Object?> raw) {
    final seen = <String>{};
    final result = <String>[];
    for (final item in raw) {
      if (item is! String) continue;
      final text = item.trim().replaceAll(RegExp(r'\s+'), ' ');
      if (text.isEmpty) continue;
      if (seen.add(text.toLowerCase())) result.add(text);
    }
    return result;
  }

  factory Product.fromMap(Map<String, dynamic> map, {required String id}) {
    final created = map['created_at'];
    final rawIngredients = map['ingredients'];
    return Product(
      id: id,
      name: map['name'] as String? ?? '',
      category: map['category'] as String? ?? '',
      description: map['description'] as String? ?? '',
      imageUrl: map['image_url'] as String? ?? '',
      prices: _parsePrices(map['price']),
      isAvailable: map['is_available'] as bool? ?? true,
      ingredients: rawIngredients is List
          ? List.unmodifiable(cleanIngredients(rawIngredients))
          : const [],
      temperature: ProductTemperature.fromValue(map['temperature']),
      tastes: ProductTaste.fromValues(map['tastes']),
      createdAt: created is Timestamp ? created.toDate() : null,
    );
  }

  factory Product.fromDoc(DocumentSnapshot<Map<String, dynamic>> doc) =>
      Product.fromMap(doc.data() ?? const {}, id: doc.id);

  /// Dữ liệu ghi Firestore (không gồm `id`, `created_at`).
  Map<String, dynamic> toMap() => {
        'name': name,
        'category': category,
        'description': description,
        'image_url': imageUrl,
        'price': prices,
        'is_available': isAvailable,
        ...attributesMap(ingredients, temperature, tastes),
      };

  /// Phần thành phần + nóng/lạnh + vị để ghi Firestore (dùng chung cho thêm/sửa).
  static Map<String, dynamic> attributesMap(
    List<String> ingredients,
    ProductTemperature? temperature,
    List<ProductTaste> tastes,
  ) =>
      {
        'ingredients': cleanIngredients(ingredients),
        'temperature': temperature?.value,
        'tastes': [for (final t in tastes) t.value],
      };

  Product copyWith({
    String? id,
    String? name,
    String? category,
    String? description,
    String? imageUrl,
    Map<String, int>? prices,
    bool? isAvailable,
    List<String>? ingredients,
    ProductTemperature? temperature,
    bool clearTemperature = false,
    List<ProductTaste>? tastes,
  }) {
    return Product(
      id: id ?? this.id,
      name: name ?? this.name,
      category: category ?? this.category,
      description: description ?? this.description,
      imageUrl: imageUrl ?? this.imageUrl,
      prices: prices ?? this.prices,
      isAvailable: isAvailable ?? this.isAvailable,
      ingredients: ingredients ?? this.ingredients,
      temperature:
          clearTemperature ? null : (temperature ?? this.temperature),
      tastes: tastes ?? this.tastes,
      createdAt: createdAt,
    );
  }
}
