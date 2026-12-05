import '../core/enums.dart';

bool validMoney(dynamic value) =>
    value is num && value.isFinite && value >= 0 && value == value.round();

bool validOrderItem(dynamic item) =>
    item is Map &&
    item['product_id'] is String &&
    (item['product_id'] as String).trim().isNotEmpty &&
    item['name'] is String &&
    (item['name'] as String).trim().isNotEmpty &&
    validMoney(item['unit_price']) &&
    validMoney(item['quantity']) &&
    (item['quantity'] as num) > 0;

/// Validate the original document before parsing defaults for existing screens.
Set<String> validateOrder(Map<String, dynamic> m) {
  final errors = <String>{};
  void check(String field, bool valid) {
    if (!valid) errors.add(field);
  }

  check('status', OrderStatus.values.any((e) => e.value == m['status']));
  check('channel', OrderChannel.values.any((e) => e.value == m['channel']));
  check(
    'payment_method',
    PaymentMethod.values.any((e) => e.value == m['payment_method']),
  );
  check(
    'payment_status',
    PaymentStatus.values.any((e) => e.value == m['payment_status']),
  );
  check(
    'fulfillment',
    Fulfillment.values.any((e) => e.value == m['fulfillment']),
  );
  check('total', validMoney(m['total']));
  final online = m['channel'] == 'online';
  final delivery = m['delivery'];
  final extra = m['extra_fees'];
  final extrasValid =
      extra == null ||
      extra is List && extra.every((e) => e is Map && validMoney(e['amount']));
  final extraAmount = extrasValid && extra is List
      ? extra.fold<num>(0, (s, e) => s + (e as Map)['amount'])
      : 0;
  final feeValid = !online || delivery is Map && validMoney(delivery['fee']);
  final fee = online && feeValid ? (delivery as Map)['fee'] as num : 0;
  check(
    'components',
    validMoney(m['subtotal']) &&
        validMoney(m['discount']) &&
        !errors.contains('total') &&
        feeValid &&
        extrasValid &&
        (m['discount'] as num) <= (m['subtotal'] as num) &&
        (m['subtotal'] as num) - (m['discount'] as num) + fee + extraAmount ==
            m['total'],
  );
  final cod = m['cod'];
  final needsCod =
      online &&
      m['status'] == 'completed' &&
      (m['payment_method'] == 'cash' &&
              validMoney(m['total']) &&
              (m['total'] as num) > 0 ||
          extraAmount > 0);
  if (online && !extrasValid) errors.add('cod');
  final expectedCod = m['payment_method'] == 'cash' ? m['total'] : extraAmount;
  check(
    'cod',
    cod == null
        ? !needsCod
        : cod is Map &&
              validMoney(cod['amount']) &&
              validMoney(m['total']) &&
              (cod['amount'] as num) <= (m['total'] as num) &&
              cod['collected'] == true &&
              cod['settled'] is bool &&
              (!needsCod || cod['amount'] == expectedCod),
  );
  final refund = m['refund'];
  check(
    'refund',
    refund == null ||
        refund is Map &&
            validMoney(refund['amount']) &&
            refund['required'] is bool &&
            refund['done'] is bool,
  );
  final handler = m['handler'];
  check(
    'handler',
    handler == null ||
        handler is Map &&
            handler['id'] is String &&
            (handler['id'] as String).trim().isNotEmpty &&
            const ['staff', 'admin'].contains(handler['role']),
  );
  final history = m['status_history'];
  check(
    'status_history',
    history == null ||
        history is List &&
            history.every(
              (e) =>
                  e is Map &&
                  OrderStatus.values.any((s) => s.value == e['status']),
            ),
  );
  final items = m['items'];
  check('items', items is List && items.every(validOrderItem));
  return errors;
}
