// Dữ liệu mẫu + tiện ích cho test Firestore Rules (chạy trên emulator).
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { initializeTestEnvironment } from '@firebase/rules-unit-testing';
import { doc, setDoc, Timestamp } from 'firebase/firestore';

const rulesPath = fileURLToPath(new URL('../firestore.rules', import.meta.url));

export async function createEnv() {
  return initializeTestEnvironment({
    projectId: 'demo-meowcoffee',
    firestore: {
      rules: readFileSync(rulesPath, 'utf8'),
      host: '127.0.0.1',
      port: 8080,
    },
  });
}

export const users = {
  admin: { role: 'admin', name: 'Admin' },
  staff: { role: 'staff', name: 'Nhân viên' },
  staff2: { role: 'staff', name: 'Nhân viên 2' },
  customer: { role: 'customer', name: 'Khách A' },
  customer2: { role: 'customer', name: 'Khách B' },
  shipper: { role: 'shipper', name: 'Shipper A' },
  shipper2: { role: 'shipper', name: 'Shipper B' },
  locked: { role: 'staff', name: 'Bị khóa', is_active: false },
};

/** Ghi dữ liệu bỏ qua Rules (như Worker / Console). */
export async function seed(env, docs) {
  await env.withSecurityRulesDisabled(async (ctx) => {
    const db = ctx.firestore();
    for (const [path, data] of Object.entries(docs)) {
      await setDoc(doc(db, path), data);
    }
  });
}

export async function seedUsers(env) {
  const docs = {};
  for (const [uid, u] of Object.entries(users)) {
    docs[`users/${uid}`] = {
      email: `${uid}@test.dev`,
      phone_verified: false,
      email_verified: false,
      is_active: true,
      ...u,
    };
  }
  await seed(env, docs);
}

/** Firestore của người dùng `uid` (null = chưa đăng nhập). */
export function as(env, uid, claims = {}) {
  return uid
    ? env.authenticatedContext(uid, { email: `${uid}@test.dev`, ...claims }).firestore()
    : env.unauthenticatedContext().firestore();
}

const now = () => Timestamp.now();

/** Đơn online mẫu (do Worker tạo). */
export function onlineOrder(overrides = {}) {
  return {
    channel: 'online',
    fulfillment: 'delivery',
    order_code: 'ON-281126-001',
    status: 'pending',
    payment_method: 'cash',
    payment_status: 'unpaid',
    customer: { id: 'customer', name: 'Khách A', phone: '0900000000' },
    items: [
      { product_id: 'p1', name: 'Bạc xỉu', size: 'M', quantity: 1, unit_price: 30000, line_total: 30000 },
      { product_id: 'p2', name: 'Trà đào', size: 'L', quantity: 1, unit_price: 40000, line_total: 40000 },
    ],
    subtotal: 70000,
    discount: 0,
    total: 85000,
    delivery: { fee: 15000, shipper: null, location: { lat: 16.06, lng: 108.22 } },
    status_history: [{ status: 'pending', at: now(), by: { id: 'customer', name: 'Khách A', role: 'customer' } }],
    created_at: now(),
    ...overrides,
  };
}

/** Đơn đang giao bởi `shipperId`, đã thu COD hay chưa. */
export function deliveringOrder(shipperId = 'shipper', overrides = {}) {
  return onlineOrder({
    status: 'delivering',
    delivery: {
      fee: 15000,
      location: { lat: 16.06, lng: 108.22 },
      shipper: { id: shipperId, name: 'Shipper', phone: '0911111111' },
    },
    ...overrides,
  });
}

export function codOrder(shipperId = 'shipper', amount = 85000, overrides = {}) {
  return deliveringOrder(shipperId, {
    status: 'completed',
    payment_status: 'paid',
    cod: { amount, collected: true, collected_at: now(), settled: false, settlement_id: null },
    ...overrides,
  });
}
