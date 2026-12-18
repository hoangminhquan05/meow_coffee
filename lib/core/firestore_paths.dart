/// Tên collection Firestore (project meowcoffee-cb07b).
/// Dùng hằng số này thay vì chuỗi cứng trong màn hình.
class FsCollections {
  FsCollections._();

  static const users = 'users';
  static const products = 'products';
  static const banners = 'banners';
  static const tables = 'tables';
  static const orders = 'orders';
  static const counters = 'counters';
  static const inStorePayments = 'in_store_payments'; // phiếu chờ QR tại quầy (L5)
  static const settings = 'settings';
  static const carts = 'carts';
  static const shipperStatus = 'shipper_status';
  static const failedDeliveries = 'failed_deliveries'; // shipper_status/{uid}/failed_deliveries
  static const shipperShifts = 'shipper_shifts';
  static const dispatchOffers = 'dispatch_offers';
  static const paymentTransactions = 'payment_transactions';
  static const addresses = 'addresses'; // users/{uid}/addresses

  // Bước 12
  static const orderTracking = 'order_tracking';
  static const codSettlements = 'cod_settlements';

  // Chat (bước 10)
  static const shopChats = 'shop_chats';
  static const orderChats = 'order_chats';
  static const messages = 'messages';
  static const shopMessageAuthors = 'shop_message_authors';
}
