// Test Firestore Rules (bước 13). Chạy: xem README trong thư mục này.
import { assertFails, assertSucceeds } from '@firebase/rules-unit-testing';
import {
  arrayUnion,
  deleteDoc,
  deleteField,
  collection,
  doc,
  getDoc,
  getDocs,
  orderBy,
  query,
  serverTimestamp,
  setDoc,
  Timestamp,
  updateDoc,
  writeBatch,
  where,
} from 'firebase/firestore';
import { afterAll, beforeAll, beforeEach, describe, expect, test } from 'vitest';
import {
  as,
  codOrder,
  createEnv,
  deliveringOrder,
  onlineOrder,
  seed,
  seedUsers,
  users,
} from './helpers.js';

let env;

beforeAll(async () => {
  env = await createEnv();
});

afterAll(async () => {
  await env?.cleanup();
});

beforeEach(async () => {
  await env.clearFirestore();
  await seedUsers(env);
});

const by = (uid, role = users[uid].role) => ({ id: uid, name: users[uid].name, role });
const history = (status, uid) => arrayUnion({ status, at: Timestamp.now(), by: by(uid) });

describe('users', () => {
  test('khách tự đăng ký đúng hồ sơ khách', async () => {
    await assertSucceeds(
      setDoc(doc(as(env, 'newbie'), 'users/newbie'), {
        role: 'customer',
        name: 'Mới',
        email: 'newbie@test.dev',
        is_active: true,
        phone_verified: false,
        email_verified: false,
      }),
    );
  });

  test('không tự đăng ký làm nhân viên / tự xác minh', async () => {
    const base = {
      name: 'Mới',
      email: 'newbie@test.dev',
      is_active: true,
      phone_verified: false,
      email_verified: false,
    };
    const db = as(env, 'newbie');
    await assertFails(setDoc(doc(db, 'users/newbie'), { ...base, role: 'staff' }));
    await assertFails(setDoc(doc(db, 'users/newbie'), { ...base, role: 'customer', email_verified: true }));
  });

  test('tự sửa tên được, không tự đổi vai trò / mở khóa', async () => {
    const db = as(env, 'customer');
    await assertSucceeds(updateDoc(doc(db, 'users/customer'), { name: 'Tên mới' }));
    await assertFails(updateDoc(doc(db, 'users/customer'), { role: 'admin' }));
    await assertFails(updateDoc(doc(as(env, 'locked'), 'users/locked'), { is_active: true }));
  });

  test('bật email_verified chỉ khi token đã xác minh', async () => {
    await assertFails(updateDoc(doc(as(env, 'customer'), 'users/customer'), { email_verified: true }));
    await assertSucceeds(
      updateDoc(doc(as(env, 'customer', { email_verified: true }), 'users/customer'), {
        email_verified: true,
      }),
    );
  });

  test('chỉ đọc hồ sơ của mình (admin đọc hết); tài khoản khóa vẫn đọc được của mình', async () => {
    await assertFails(getDoc(doc(as(env, 'customer'), 'users/customer2')));
    await assertSucceeds(getDoc(doc(as(env, 'admin'), 'users/customer2')));
    await assertSucceeds(getDoc(doc(as(env, 'locked'), 'users/locked')));
  });
});

describe('products / settings / counters', () => {
  beforeEach(async () => {
    await seed(env, {
      'products/p1': { name: 'Bạc xỉu', price: { M: 30000 }, is_available: true, category: 'Cà phê' },
      'settings/shop': { name: 'Meow', online_paused: false },
      'settings/shop_live': { shippers_on_shift: 1 },
      'counters/orders_20261128': { seq: 3 },
    });
  });

  test('chưa đăng nhập / bị khóa không đọc được thực đơn', async () => {
    await assertFails(getDoc(doc(as(env, null), 'products/p1')));
    await assertFails(getDoc(doc(as(env, 'locked'), 'products/p1')));
    await assertSucceeds(getDoc(doc(as(env, 'customer'), 'products/p1')));
  });

  test('NV chỉ bật/tắt hết hàng; admin sửa giá', async () => {
    await assertSucceeds(updateDoc(doc(as(env, 'staff'), 'products/p1'), { is_available: false }));
    await assertFails(updateDoc(doc(as(env, 'staff'), 'products/p1'), { price: { M: 1000 } }));
    await assertFails(updateDoc(doc(as(env, 'customer'), 'products/p1'), { is_available: false }));
    await assertSucceeds(updateDoc(doc(as(env, 'admin'), 'products/p1'), { price: { M: 32000 } }));
  });

  test('NV chỉ tạm ngưng nhận đơn online, ghi đúng người', async () => {
    const db = as(env, 'staff');
    await assertSucceeds(
      updateDoc(doc(db, 'settings/shop'), {
        online_paused: true,
        updated_at: serverTimestamp(),
        updated_by: { id: 'staff', name: 'Nhân viên' },
      }),
    );
    await assertFails(
      updateDoc(doc(db, 'settings/shop'), {
        online_paused: false,
        updated_at: serverTimestamp(),
        updated_by: { id: 'admin', name: 'Admin' },
      }),
    );
    await assertFails(updateDoc(doc(db, 'settings/shop'), { name: 'Quán khác' }));
    await assertFails(updateDoc(doc(as(env, 'admin'), 'settings/shop_live'), { shippers_on_shift: 9 }));
  });

  test('bộ đếm mã đơn tại quầy chỉ tăng đúng 1', async () => {
    const db = as(env, 'staff');
    await assertSucceeds(updateDoc(doc(db, 'counters/orders_20261128'), { seq: 4 }));
    await assertFails(updateDoc(doc(db, 'counters/orders_20261128'), { seq: 10 }));
    await assertSucceeds(setDoc(doc(db, 'counters/orders_20261129'), { seq: 1 }));
    await assertFails(setDoc(doc(db, 'counters/orders_20261130'), { seq: 5 }));
    await assertFails(setDoc(doc(db, 'counters/online_20261130'), { seq: 1 }));
  });
});

describe('orders – tại quầy', () => {
  const inStore = (overrides = {}) => ({
    channel: 'in_store',
    status: 'completed',
    payment_status: 'paid',
    seller: { id: 'staff', name: 'Nhân viên' },
    fulfillment: 'takeaway',
    table_number: null,
    subtotal: 60000,
    discount: 5000,
    total: 55000,
    created_at: serverTimestamp(),
    ...overrides,
  });

  test('NV tạo đơn đã thu tiền, tổng tiền khớp', async () => {
    await assertSucceeds(setDoc(doc(as(env, 'staff'), 'orders/s1'), inStore()));
    await assertSucceeds(
      setDoc(doc(as(env, 'staff'), 'orders/s2'), inStore({ fulfillment: 'dine_in', table_number: 5 })),
    );
  });

  test('từ chối đơn sai tiền / thiếu bàn / ghi tên NV khác / khách tạo', async () => {
    const db = as(env, 'staff');
    await assertFails(setDoc(doc(db, 'orders/s1'), inStore({ total: 1000 })));
    await assertFails(setDoc(doc(db, 'orders/s2'), inStore({ fulfillment: 'dine_in' })));
    await assertFails(setDoc(doc(db, 'orders/s3'), inStore({ seller: { id: 'staff2', name: 'NV2' } })));
    await assertFails(
      setDoc(doc(as(env, 'customer'), 'orders/s4'), inStore({ seller: { id: 'customer', name: 'A' } })),
    );
  });

  test('NV tạo đơn tại bàn và đánh bàn Bận trong cùng một lần ghi; chỉ đổi được trạng thái bàn', async () => {
    await seed(env, {
      'tables/t5': { table_number: 5, seats: 4, status: 'available' },
      'counters/orders_20261217': { seq: 2 },
    });
    const db = as(env, 'staff');
    // OrderService tìm id bàn theo số bàn trước khi chạy transaction.
    await assertSucceeds(getDocs(query(collection(db, 'tables'), where('table_number', '==', 5))));
    const batch = writeBatch(db);
    batch.set(doc(db, 'counters/orders_20261217'), { seq: 3 });
    batch.update(doc(db, 'tables/t5'), { status: 'occupied', updated_at: serverTimestamp() });
    batch.set(doc(db, 'orders/s5'), inStore({ fulfillment: 'dine_in', table_number: 5 }));
    await assertSucceeds(batch.commit());
    await assertFails(updateDoc(doc(db, 'tables/t5'), { table_number: 6 }));
    await assertFails(updateDoc(doc(as(env, 'customer'), 'tables/t5'), { status: 'available' }));
  });
});

describe('orders – online', () => {
  beforeEach(async () => {
    await seed(env, {
      'orders/o1': onlineOrder(),
      'orders/paid': onlineOrder({ payment_method: 'vietqr', payment_status: 'paid' }),
      'orders/d1': deliveringOrder('shipper'),
    });
  });

  test('client không tạo được đơn online', async () => {
    await assertFails(setDoc(doc(as(env, 'customer'), 'orders/x'), onlineOrder()));
  });

  test('ai đọc được đơn online', async () => {
    await assertSucceeds(getDoc(doc(as(env, 'customer'), 'orders/o1')));
    await assertFails(getDoc(doc(as(env, 'customer2'), 'orders/o1')));
    await assertSucceeds(getDoc(doc(as(env, 'staff'), 'orders/o1')));
    await assertFails(getDoc(doc(as(env, 'shipper'), 'orders/o1')));
    await assertSucceeds(getDoc(doc(as(env, 'shipper'), 'orders/d1')));
    await assertFails(getDoc(doc(as(env, 'shipper2'), 'orders/d1')));
  });

  test('NV xác nhận đơn kèm đúng 1 dòng lịch sử', async () => {
    await assertSucceeds(
      updateDoc(doc(as(env, 'staff'), 'orders/o1'), {
        status: 'confirmed',
        status_history: history('confirmed', 'staff'),
        handler: by('staff'),
        updated_at: serverTimestamp(),
      }),
    );
  });

  test('không nhảy cóc trạng thái, không bỏ lịch sử, shipper không sửa', async () => {
    await assertFails(
      updateDoc(doc(as(env, 'staff'), 'orders/o1'), {
        status: 'ready',
        status_history: history('ready', 'staff'),
        updated_at: serverTimestamp(),
      }),
    );
    await assertFails(
      updateDoc(doc(as(env, 'staff'), 'orders/o1'), { status: 'confirmed', updated_at: serverTimestamp() }),
    );
    await assertFails(
      updateDoc(doc(as(env, 'shipper'), 'orders/d1'), {
        status: 'completed',
        status_history: history('completed', 'shipper'),
      }),
    );
  });

  test('hủy đơn đã trả trước phải ghi cần hoàn tiền', async () => {
    const cancel = {
      status: 'cancelled',
      status_history: history('cancelled', 'staff'),
      payment_status: 'refunded',
      cancelled_at: serverTimestamp(),
      cancelled_by: by('staff'),
      cancel_reason: 'Hết món',
      updated_at: serverTimestamp(),
    };
    await assertFails(updateDoc(doc(as(env, 'staff'), 'orders/paid'), cancel));
    await assertSucceeds(
      updateDoc(doc(as(env, 'staff'), 'orders/paid'), {
        ...cancel,
        refund: { required: true, done: false, amount: 85000 },
      }),
    );
  });
});

describe('orders – H17b handler', () => {
  beforeEach(async () => {
    await seed(env, {
      'orders/pending': onlineOrder(),
      'orders/confirmed': onlineOrder({ status: 'confirmed', handler: by('staff') }),
      'orders/legacy': onlineOrder({ status: 'confirmed' }),
    });
  });

  const confirm = (uid, handler = by(uid)) => ({
    status: 'confirmed',
    status_history: history('confirmed', uid),
    handler,
    updated_at: serverTimestamp(),
  });
  const prepare = (uid = 'staff') => ({
    status: 'preparing',
    status_history: history('preparing', uid),
    updated_at: serverTimestamp(),
  });

  test.each(['staff', 'admin'])('active %s confirms with their immutable identity', async (uid) => {
    await assertSucceeds(updateDoc(doc(as(env, uid), 'orders/pending'), confirm(uid)));
    const snap = await getDoc(doc(as(env, 'admin'), 'orders/pending'));
    expect(snap.data().handler).toEqual(by(uid));
  });

  test('strict cutoff rejects old client confirmation without handler', async () => {
    const payload = confirm('staff');
    delete payload.handler;
    await assertFails(updateDoc(doc(as(env, 'staff'), 'orders/pending'), payload));
  });

  test.each([
    ['another uid', { ...by('staff'), id: 'staff2' }],
    ['numeric uid', { ...by('staff'), id: 42 }],
    ['false role', { ...by('staff'), role: 'admin' }],
    ['numeric role', { ...by('staff'), role: 42 }],
    ['false name', { ...by('staff'), name: 'Someone else' }],
    ['empty name', { ...by('staff'), name: '' }],
    ['numeric name', { ...by('staff'), name: 42 }],
    ['oversized name', { ...by('staff'), name: 'a'.repeat(201) }],
    ['extra key', { ...by('staff'), privilege: 'admin' }],
    ['missing key', { id: 'staff', role: 'staff' }],
    ['null', null],
    ['string', 'staff'],
    ['list', ['staff']],
  ])('rejects handler %s', async (_, handler) => {
    await assertFails(updateDoc(doc(as(env, 'staff'), 'orders/pending'), confirm('staff', handler)));
  });

  test.each(['customer', 'shipper', 'locked'])('%s cannot confirm or assign handler', async (uid) => {
    await assertFails(updateDoc(doc(as(env, uid), 'orders/pending'), confirm(uid)));
  });

  test('confirmation history and handler must name the same actor', async () => {
    await assertFails(updateDoc(doc(as(env, 'staff'), 'orders/pending'), {
      ...confirm('staff'),
      status_history: arrayUnion({ status: 'confirmed', at: Timestamp.now(), by: { ...by('staff'), name: 'Spoofed' } }),
    }));
  });

  test('cannot overwrite a handler already recorded on pending order', async () => {
    await seed(env, { 'orders/already': onlineOrder({ handler: by('staff2') }) });
    await assertFails(updateDoc(doc(as(env, 'staff'), 'orders/already'), confirm('staff')));
  });

  test('legacy confirmed order without handler advances without adding it', async () => {
    await assertSucceeds(updateDoc(doc(as(env, 'staff'), 'orders/legacy'), prepare()));
    const snap = await getDoc(doc(as(env, 'admin'), 'orders/legacy'));
    expect(snap.data().handler).toBeUndefined();
  });

  test.each([
    ['change', by('staff2')], ['delete', deleteField()], ['null', null],
  ])('cannot %s handler during preparing', async (_, handler) => {
    await assertFails(updateDoc(doc(as(env, 'staff'), 'orders/confirmed'), { ...prepare(), handler }));
  });

  test('another seller may prepare but cannot change attribution or append handler to legacy', async () => {
    await assertSucceeds(updateDoc(doc(as(env, 'staff2'), 'orders/confirmed'), prepare('staff2')));
    await assertFails(updateDoc(doc(as(env, 'staff'), 'orders/legacy'), { ...prepare(), handler: by('staff') }));
  });

  test('cancel and remove-item updates preserve handler', async () => {
    const cancel = {
      status: 'cancelled', status_history: history('cancelled', 'staff'),
      cancelled_at: serverTimestamp(), cancelled_by: by('staff'), cancel_reason: 'Hết món',
      updated_at: serverTimestamp(),
    };
    await assertFails(updateDoc(doc(as(env, 'staff'), 'orders/confirmed'), { ...cancel, handler: by('staff2') }));
    const change = {
      items: onlineOrder().items.slice(0, 1), subtotal: 30000, total: 45000,
      item_changes: arrayUnion({ at: Timestamp.now(), by: by('staff'), reason: 'Hết món' }),
      updated_at: serverTimestamp(),
    };
    await assertFails(updateDoc(doc(as(env, 'staff'), 'orders/confirmed'), { ...change, handler: deleteField() }));
    await assertSucceeds(updateDoc(doc(as(env, 'staff'), 'orders/confirmed'), change));
    await assertSucceeds(updateDoc(doc(as(env, 'staff'), 'orders/confirmed'), cancel));
  });

  test('channel + handler + date query works for staff and admin; existing own in-store query remains valid', async () => {
    const from = Timestamp.fromMillis(0), to = Timestamp.fromMillis(Date.now() + 86400000);
    for (const uid of ['staff', 'admin']) {
      const db = as(env, uid);
      const result = await assertSucceeds(getDocs(query(collection(db, 'orders'),
        where('channel', '==', 'online'), where('handler.id', '==', 'staff'),
        where('created_at', '>=', from), where('created_at', '<', to), orderBy('created_at', 'desc'))));
      expect(result.docs.map((d) => d.id)).toEqual(['confirmed']);
    }
    const db = as(env, 'staff');
    await assertSucceeds(getDocs(query(collection(db, 'orders'), where('seller.id', '==', 'staff'),
      where('created_at', '>=', from), where('created_at', '<', to), orderBy('created_at', 'desc'))));
    await assertFails(getDocs(query(collection(db, 'orders'), where('handler.id', '==', 'staff'),
      where('created_at', '>=', from), where('created_at', '<', to), orderBy('created_at', 'desc'))));
    for (const uid of ['customer', 'shipper', 'locked', null]) {
      await assertFails(getDocs(query(collection(as(env, uid), 'orders'), where('channel', '==', 'online'),
        where('handler.id', '==', 'staff'), where('created_at', '>=', from),
        where('created_at', '<', to), orderBy('created_at', 'desc'))));
    }
  });
});

describe('shipper_status', () => {
  beforeEach(async () => {
    await seed(env, {
      'shipper_status/shipper': { on_shift: true, cod_holding: 85000, active_order_ids: [] },
      'shipper_status/shipper2': { on_shift: false, cod_holding: 0 },
    });
  });

  test('shipper trong ca chỉ gửi vị trí, giờ server', async () => {
    const db = as(env, 'shipper');
    await assertSucceeds(
      updateDoc(doc(db, 'shipper_status/shipper'), {
        location: { lat: 16.06, lng: 108.22 },
        location_updated_at: serverTimestamp(),
      }),
    );
    await assertFails(updateDoc(doc(db, 'shipper_status/shipper'), { cod_holding: 0 }));
    await assertFails(
      updateDoc(doc(as(env, 'shipper2'), 'shipper_status/shipper2'), {
        location: { lat: 16.06, lng: 108.22 },
        location_updated_at: serverTimestamp(),
      }),
    );
  });

  test('admin chỉ được giảm tiền COD đang giữ, không âm', async () => {
    const db = as(env, 'admin');
    await assertSucceeds(updateDoc(doc(db, 'shipper_status/shipper'), { cod_holding: 0 }));
    await assertFails(updateDoc(doc(db, 'shipper_status/shipper'), { cod_holding: 100000 }));
    await assertFails(updateDoc(doc(db, 'shipper_status/shipper'), { cod_holding: -1 }));
    await assertFails(updateDoc(doc(db, 'shipper_status/shipper'), { on_shift: false }));
    await assertFails(updateDoc(doc(as(env, 'staff'), 'shipper_status/shipper'), { cod_holding: 0 }));
  });
});

describe('sổ giao thất bại của shipper (Lịch sử)', () => {
  const failedAt = Timestamp.fromMillis(Date.UTC(2026, 10, 30, 9, 15));
  const path = (uid, id = 'o1_0') => `shipper_status/${uid}/failed_deliveries/${id}`;
  const entry = (overrides = {}) => ({
    order_id: 'o1',
    attempt: 0,
    order_code: 'ON-281126-001',
    address: '12 Lê Lợi',
    reason: 'Khách không có nhà',
    call_attempts: 2,
    total: 85000,
    payment_method: 'cash',
    at: failedAt,
    ...overrides,
  });

  beforeEach(async () => {
    await seed(env, {
      'orders/o1': deliveringOrder('shipper', {
        status: 'delivery_failed',
        delivery: {
          fee: 15000,
          address_text: '12 Lê Lợi',
          shipper: { id: 'shipper', name: 'Shipper A', phone: '0911111111' },
        },
        failed_attempts: [
          { at: failedAt, by: { id: 'shipper', name: 'Shipper A' }, reason: 'Khách không có nhà', call_attempts: 2 },
        ],
      }),
    });
  });

  test('shipper chép đúng lần thất bại của mình vào sổ', async () => {
    await assertSucceeds(setDoc(doc(as(env, 'shipper'), path('shipper')), entry()));
  });

  test('không ghi bịa: sai lý do / giờ / mã / tiền, thừa trường, sai id', async () => {
    const db = as(env, 'shipper');
    await assertFails(setDoc(doc(db, path('shipper')), entry({ reason: 'Sai địa chỉ' })));
    await assertFails(setDoc(doc(db, path('shipper')), entry({ at: Timestamp.now() })));
    await assertFails(setDoc(doc(db, path('shipper')), entry({ order_code: 'X' })));
    await assertFails(setDoc(doc(db, path('shipper')), entry({ total: 1 })));
    await assertFails(setDoc(doc(db, path('shipper')), entry({ note: 'thêm' })));
    await assertFails(setDoc(doc(db, path('shipper', 'o1_1')), entry()));
    await assertFails(setDoc(doc(db, path('shipper', 'o1_1')), entry({ attempt: 1 })));
  });

  test('chỉ chép lần thất bại do chính mình báo, vào sổ của mình', async () => {
    await assertFails(setDoc(doc(as(env, 'shipper2'), path('shipper2')), entry()));
    await assertFails(setDoc(doc(as(env, 'shipper2'), path('shipper')), entry()));
    await assertFails(setDoc(doc(as(env, 'staff'), path('staff')), entry()));
  });

  test('không sửa/xóa; shipper khác và nhân viên không đọc được', async () => {
    await seed(env, { [path('shipper')]: entry() });
    const db = as(env, 'shipper');
    await assertSucceeds(getDoc(doc(db, path('shipper'))));
    await assertFails(updateDoc(doc(db, path('shipper')), { reason: 'Khác' }));
    await assertFails(deleteDoc(doc(db, path('shipper'))));
    await assertFails(getDoc(doc(as(env, 'shipper2'), path('shipper'))));
    await assertFails(getDoc(doc(as(env, 'staff'), path('shipper'))));
    await assertSucceeds(getDoc(doc(as(env, 'admin'), path('shipper'))));
  });
});

describe('đối soát COD (bước 12)', () => {
  beforeEach(async () => {
    await seed(env, {
      'orders/c1': codOrder('shipper', 50000),
      'orders/c2': codOrder('shipper', 35000),
      'orders/c3': codOrder('shipper2', 20000),
      'orders/done': codOrder('shipper', 10000, {
        cod: { amount: 10000, collected: true, settled: true, settlement_id: 'old' },
      }),
      'shipper_status/shipper': { on_shift: true, cod_holding: 85000 },
    });
  });

  const settlement = (orderIds, amount, shipper = 'shipper', settledBy = 'admin') => ({
    shipper: { id: shipper, name: 'Shipper' },
    amount,
    order_ids: orderIds,
    settled_by: { id: settledBy, name: 'Admin' },
    created_at: serverTimestamp(),
  });
  const markSettled = (id) => ({ 'cod.settled': true, 'cod.settlement_id': id });

  test('admin chốt: phiếu + đánh dấu đơn + trừ tiền đang giữ trong 1 lần', async () => {
    const db = as(env, 'admin');
    const b = writeBatch(db);
    b.set(doc(db, 'cod_settlements/s1'), settlement(['c1', 'c2'], 85000));
    b.update(doc(db, 'orders/c1'), markSettled('s1'));
    b.update(doc(db, 'orders/c2'), markSettled('s1'));
    b.update(doc(db, 'shipper_status/shipper'), { cod_holding: 0 });
    await assertSucceeds(b.commit());
    await assertSucceeds(getDoc(doc(db, 'cod_settlements/s1')));
  });

  test('không đánh dấu đơn khi thiếu phiếu / phiếu không chứa đơn / sai shipper', async () => {
    const db = as(env, 'admin');
    await assertFails(updateDoc(doc(db, 'orders/c1'), markSettled('nope')));

    const notListed = writeBatch(db);
    notListed.set(doc(db, 'cod_settlements/s2'), settlement(['c1'], 50000));
    notListed.update(doc(db, 'orders/c2'), markSettled('s2'));
    await assertFails(notListed.commit());

    const wrongShipper = writeBatch(db);
    wrongShipper.set(doc(db, 'cod_settlements/s3'), settlement(['c3'], 20000, 'shipper'));
    wrongShipper.update(doc(db, 'orders/c3'), markSettled('s3'));
    await assertFails(wrongShipper.commit());
  });

  test('không chốt lại đơn đã nộp', async () => {
    const db = as(env, 'admin');
    const b = writeBatch(db);
    b.set(doc(db, 'cod_settlements/s4'), settlement(['done'], 10000));
    b.update(doc(db, 'orders/done'), markSettled('s4'));
    await assertFails(b.commit());
  });

  test('chỉ admin tạo / đọc phiếu, không sửa được phiếu', async () => {
    const staff = as(env, 'staff');
    await assertFails(setDoc(doc(staff, 'cod_settlements/x'), settlement(['c1'], 50000, 'shipper', 'staff')));
    await assertFails(
      setDoc(doc(as(env, 'admin'), 'cod_settlements/y'), settlement(['c1'], 50000, 'shipper', 'staff')),
    );
    await seed(env, { 'cod_settlements/z': { amount: 1, shipper: { id: 'shipper' } } });
    await assertFails(getDoc(doc(staff, 'cod_settlements/z')));
    await assertFails(getDoc(doc(as(env, 'shipper'), 'cod_settlements/z')));
    await assertFails(updateDoc(doc(as(env, 'admin'), 'cod_settlements/z'), { amount: 2 }));
  });
});

describe('order_tracking – bản đồ shipper (bước 12)', () => {
  beforeEach(async () => {
    await seed(env, {
      'orders/t1': deliveringOrder('shipper'),
      'orders/t2': deliveringOrder('shipper', { status: 'ready' }),
      'orders/t3': deliveringOrder('shipper2'),
    });
  });

  const point = (shipperId = 'shipper') => ({
    shipper_id: shipperId,
    location: { lat: 16.061, lng: 108.221 },
    at: serverTimestamp(),
  });

  test('shipper đang giao đơn ghi vị trí cho đơn đó', async () => {
    await assertSucceeds(setDoc(doc(as(env, 'shipper'), 'order_tracking/t1'), point()));
  });

  test('không ghi cho đơn chưa lấy hàng / của shipper khác / giả danh / thừa field', async () => {
    const db = as(env, 'shipper');
    await assertFails(setDoc(doc(db, 'order_tracking/t2'), point()));
    await assertFails(setDoc(doc(db, 'order_tracking/t3'), point()));
    await assertFails(setDoc(doc(db, 'order_tracking/t1'), point('shipper2')));
    await assertFails(setDoc(doc(db, 'order_tracking/t1'), { ...point(), note: 'x' }));
    await assertFails(setDoc(doc(as(env, 'customer'), 'order_tracking/t1'), point('customer')));
  });

  test('khách của đơn và NV đọc được, khách khác thì không', async () => {
    await seed(env, { 'order_tracking/t1': { shipper_id: 'shipper', location: { lat: 1, lng: 2 } } });
    await assertSucceeds(getDoc(doc(as(env, 'customer'), 'order_tracking/t1')));
    await assertSucceeds(getDoc(doc(as(env, 'staff'), 'order_tracking/t1')));
    await assertFails(getDoc(doc(as(env, 'customer2'), 'order_tracking/t1')));
    await assertFails(getDoc(doc(as(env, 'shipper2'), 'order_tracking/t1')));
  });
});

describe('chat', () => {
  const textMsg = (role, sender) => ({
    sender_role: role,
    sender_id: sender,
    type: 'text',
    text: 'Xin chào',
    created_at: serverTimestamp(),
  });

  test('khách mở chat Meow Shop: đầu cuộc chat + tin nhắn trong 1 batch', async () => {
    const db = as(env, 'customer');
    const b = writeBatch(db);
    b.set(doc(db, 'shop_chats/customer'), {
      customer: { id: 'customer', name: 'Khách A', phone: '' },
      last_message: { text: 'Xin chào', sender_role: 'customer' },
      last_message_at: serverTimestamp(),
      unread_shop: 1,
      unread_customer: 0,
    });
    b.set(doc(db, 'shop_chats/customer/messages/m1'), textMsg('customer', 'customer'));
    await assertSucceeds(b.commit());
    await assertFails(getDoc(doc(as(env, 'customer2'), 'shop_chats/customer')));
  });

  test('NV trả lời dưới tên Meow Shop phải ghi tên NV thật', async () => {
    await seed(env, {
      'shop_chats/customer': {
        customer: { id: 'customer', name: 'Khách A', phone: '' },
        last_message: { text: 'Xin chào', sender_role: 'customer' },
        last_message_at: Timestamp.now(),
        unread_shop: 1,
        unread_customer: 0,
      },
    });
    const db = as(env, 'staff');
    const ok = writeBatch(db);
    ok.set(doc(db, 'shop_chats/customer/messages/r1'), textMsg('shop', 'meowshop'));
    ok.set(doc(db, 'shop_message_authors/r1'), {
      chat_id: 'customer',
      staff: { id: 'staff', name: 'Nhân viên' },
      created_at: serverTimestamp(),
    });
    ok.update(doc(db, 'shop_chats/customer'), {
      last_message: { text: 'Xin chào', sender_role: 'shop' },
      last_message_at: serverTimestamp(),
      unread_shop: 0,
      unread_customer: 1,
    });
    await assertSucceeds(ok.commit());

    await assertFails(setDoc(doc(db, 'shop_chats/customer/messages/r2'), textMsg('shop', 'meowshop')));
    await assertFails(getDoc(doc(as(env, 'customer'), 'shop_message_authors/r1')));
  });

  test('khách ghi ảnh đại diện vào cuộc chat của mình, không ghi được của người khác', async () => {
    const thread = (id) => ({
      customer: { id, name: 'Khách', phone: '' },
      last_message: { text: 'Xin chào', sender_role: 'customer' },
      last_message_at: Timestamp.now(),
      unread_shop: 1,
      unread_customer: 0,
    });
    await seed(env, {
      'shop_chats/customer': thread('customer'),
      'shop_chats/customer2': thread('customer2'),
    });
    const db = as(env, 'customer');
    const avatar = { 'customer.avt_url': 'https://res.cloudinary.com/x/image/upload/a.jpg' };
    await assertSucceeds(updateDoc(doc(db, 'shop_chats/customer'), avatar));
    await assertFails(updateDoc(doc(db, 'shop_chats/customer2'), avatar));
  });

  test('chat shipper–khách chỉ mở khi đơn đang giao, NV không xem', async () => {
    await seed(env, {
      'orders/d1': deliveringOrder('shipper'),
      'orders/d2': deliveringOrder('shipper', { status: 'completed' }),
    });
    await assertSucceeds(
      setDoc(doc(as(env, 'shipper'), 'order_chats/d1/messages/m1'), textMsg('shipper', 'shipper')),
    );
    await assertSucceeds(
      setDoc(doc(as(env, 'customer'), 'order_chats/d1/messages/m2'), textMsg('customer', 'customer')),
    );
    await assertFails(
      setDoc(doc(as(env, 'shipper'), 'order_chats/d2/messages/m3'), textMsg('shipper', 'shipper')),
    );
    await assertFails(
      setDoc(doc(as(env, 'shipper2'), 'order_chats/d1/messages/m4'), textMsg('shipper', 'shipper2')),
    );
    await assertFails(getDoc(doc(as(env, 'staff'), 'order_chats/d1/messages/m1')));
  });
});

describe('giỏ hàng / sổ địa chỉ / giao dịch', () => {
  const address = (overrides = {}) => ({
    label: 'home',
    receiver_name: 'Khách A',
    receiver_phone: '0900000000',
    province: { code: 48, name: 'Đà Nẵng' },
    ward: { code: 20285, name: 'Ngũ Hành Sơn' },
    street: '12 Bình Kỳ',
    location: { lat: 15.97, lng: 108.25 },
    is_default: true,
    ...overrides,
  });

  test('giỏ hàng chỉ của chủ tài khoản, tối đa 30 dòng', async () => {
    const line = { product_id: 'p1', size: 'M', quantity: 1, note: '' };
    const db = as(env, 'customer');
    await assertSucceeds(setDoc(doc(db, 'carts/customer'), { items: [line], updated_at: serverTimestamp() }));
    await assertFails(setDoc(doc(db, 'carts/customer2'), { items: [line] }));
    await assertFails(setDoc(doc(db, 'carts/customer'), { items: Array(31).fill(line) }));
    await assertFails(setDoc(doc(db, 'carts/customer'), { items: [line], total: 1 }));
  });

  test('sổ địa chỉ: chỉ chủ, dữ liệu phải hợp lệ', async () => {
    const db = as(env, 'customer');
    await assertSucceeds(setDoc(doc(db, 'users/customer/addresses/a1'), address()));
    await assertFails(setDoc(doc(db, 'users/customer/addresses/a2'), address({ label: 'school' })));
    await assertFails(setDoc(doc(db, 'users/customer/addresses/a3'), address({ location: { lat: 200, lng: 1 } })));
    await assertFails(setDoc(doc(db, 'users/customer2/addresses/a1'), address()));
  });

  test('giao dịch ngân hàng: chỉ admin đọc, không ai ghi', async () => {
    await seed(env, { 'payment_transactions/1': { amount: 85000, status: 'needs_review' } });
    await assertSucceeds(getDoc(doc(as(env, 'admin'), 'payment_transactions/1')));
    await assertFails(getDoc(doc(as(env, 'staff'), 'payment_transactions/1')));
    await assertFails(updateDoc(doc(as(env, 'admin'), 'payment_transactions/1'), { status: 'resolved' }));
  });

  test('phiếu QR tại quầy: NV mở phiếu chờ, chỉ hủy được khi còn chờ; tiền về do Worker ghi', async () => {
    const path = 'in_store_payments/MEOW181226143005';
    const open = (uid, overrides = {}) => ({
      amount: 59000,
      status: 'waiting',
      seller: { id: uid, name: users[uid].name },
      created_at: serverTimestamp(),
      ...overrides,
    });
    const staff = as(env, 'staff');
    await assertFails(setDoc(doc(as(env, 'customer'), path), open('customer')));
    await assertFails(setDoc(doc(staff, 'in_store_payments/ON181226001'), open('staff')));
    await assertFails(setDoc(doc(staff, path), open('staff', { status: 'paid' })));
    await assertFails(setDoc(doc(staff, path), open('staff', { amount: 0 })));
    await assertFails(setDoc(doc(staff, path), open('staff2')));
    await assertSucceeds(setDoc(doc(staff, path), open('staff')));
    // Không mở đè phiếu cũ (2 máy trùng giây).
    await assertFails(setDoc(doc(as(env, 'staff2'), path), open('staff2')));
    await assertSucceeds(getDoc(doc(as(env, 'staff2'), path)));
    await assertFails(getDoc(doc(as(env, 'customer'), path)));
    await assertFails(updateDoc(doc(staff, path), { status: 'paid' }));
    await assertFails(updateDoc(doc(staff, path), { status: 'cancelled', cancelled_at: serverTimestamp(), amount: 1 }));
    await assertSucceeds(updateDoc(doc(staff, path), { status: 'cancelled', cancelled_at: serverTimestamp() }));
    await assertFails(deleteDoc(doc(staff, path)));

    await seed(env, { 'in_store_payments/MEOW181226143006': { amount: 59000, status: 'paid' } });
    await assertFails(
      updateDoc(doc(staff, 'in_store_payments/MEOW181226143006'), {
        status: 'cancelled',
        cancelled_at: serverTimestamp(),
      }),
    );
  });
});
