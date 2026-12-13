// Món bán chạy cho Trang chủ: cron mỗi giờ đếm số ly 30 ngày qua, ghi thứ tự món vào
// settings/shop_live (khách vốn đọc được doc này, chỉ Worker ghi) → không cần đổi Rules.
// Chỉ ghi mã món theo thứ tự, KHÔNG ghi số ly: khách không cần biết doanh số của quán.
// Cách đếm giống "Top món" ở Thống kê (lib/services/revenue_stats.dart) và chatbot (chatbot_backend/app/purchases.py).
import { Firestore, patchWrite, serverTime } from '../firebase/firestore';

export const BEST_SELLER_DAYS = 30;
/** Ghi dư để app còn món mà hiện khi vài món hết hàng hoặc đã xóa. */
export const BEST_SELLER_LIMIT = 10;

const validMoney = (v: unknown): v is number => typeof v === 'number' && Number.isInteger(v) && v >= 0;
const filled = (v: unknown): v is string => typeof v === 'string' && v.trim() !== '';

/** Mã món, bán nhiều nhất trước; bằng nhau thì theo mã để thứ tự không nhảy qua lại (thuần, để test). */
export function rankBestSellers(orders: Record<string, unknown>[], limit = BEST_SELLER_LIMIT): string[] {
  const sold = new Map<string, number>();
  for (const order of orders) {
    if (order.status !== 'completed' || !Array.isArray(order.items)) continue;
    for (const item of order.items as (Record<string, unknown> | null)[]) {
      if (!item || !filled(item.product_id) || !filled(item.name) || !validMoney(item.unit_price)) continue;
      if (!validMoney(item.quantity) || item.quantity === 0) continue;
      const id = item.product_id.trim();
      sold.set(id, (sold.get(id) ?? 0) + item.quantity);
    }
  }
  return [...sold]
    .sort(([a, n], [b, m]) => m - n || (a < b ? -1 : 1))
    .slice(0, limit)
    .map(([id]) => id);
}

/** Cron chạy mỗi phút; chỉ đếm lại vào phút 0 mỗi giờ vì phải đọc mọi đơn 30 ngày. */
export const isBestSellerTime = (at: Date): boolean => at.getUTCMinutes() === 0;

export async function refreshBestSellers(db: Firestore, now = new Date()): Promise<number> {
  const since = new Date(now.getTime() - BEST_SELLER_DAYS * 24 * 60 * 60_000);
  const orders = await db.findSince('orders', 'created_at', since, ['status', 'items']);
  const ids = rankBestSellers(orders.map((o) => o.data));
  await db.commit([
    patchWrite(db.docName('settings/shop_live'), { best_sellers: ids }, { transforms: [serverTime('best_sellers_at')] }),
  ]);
  return ids.length;
}
