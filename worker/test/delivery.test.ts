import { describe, expect, it } from 'vitest';
import type { FirebaseUserClaims } from '../src/firebase/idToken';
import { decodeFields, decodeValue, type Firestore, type FsWrite } from '../src/firebase/firestore';
import { OrderRuleError } from '../src/orders/rules';
import { handleShipperOrder, parseShipperRequest } from '../src/shipper/delivery';

const now = new Date('2026-11-28T05:00:00Z');
const minutesAgo = (m: number) => new Date(now.getTime() - m * 60_000);
const shipper = { uid: 'shipper', emailVerified: true } as FirebaseUserClaims;

/** Firestore giả: đọc từ `docs`, gom các lệnh ghi của transaction để kiểm tra. */
function fakeDb(docs: Record<string, Record<string, unknown>>) {
  const writes: FsWrite[] = [];
  const read = (path: string) =>
    docs[path]
      ? { id: path.split('/').pop()!, name: `db/${path}`, data: docs[path], updateTime: 'v1' }
      : null;
  const db = {
    docName: (path: string) => `db/${path}`,
    getMany: async (paths: string[]) => paths.map(read),
    get: async (path: string) => read(path),
    runOptimistic: async <T>(fn: (s: string) => Promise<{ writes: FsWrite[]; result: T }>) => {
      const r = await fn('session');
      writes.push(...r.writes);
      return r.result;
    },
  } as unknown as Firestore;
  const writeTo = (path: string) => writes.find((w) => w.update.name === `db/${path}`);
  return { db, writes, writeTo };
}

function setup(order: Record<string, unknown>, status: Record<string, unknown> = {}) {
  return fakeDb({
    'users/shipper': { role: 'shipper', is_active: true, name: 'Shipper A' },
    'settings/shop': { delivery_failure: { wait_minutes: 10, min_call_attempts: 2 } },
    'orders/o1': {
      channel: 'online',
      status: 'delivering',
      payment_method: 'cash',
      payment_status: 'unpaid',
      total: 85000,
      delivery: { shipper: { id: 'shipper', name: 'Shipper A' }, arrived_at: minutesAgo(1) },
      ...order,
    },
    'shipper_status/shipper': {
      on_shift: true,
      cod_holding: 20000,
      active_order_ids: ['o1'],
      stats_day: '20261128',
      delivered_today: 1,
      ...status,
    },
  });
}

const transform = (w: FsWrite | undefined, field: string) =>
  w?.updateTransforms?.find((t) => t.fieldPath === field);

async function expectRuleError(p: Promise<unknown>, code: string) {
  await expect(p).rejects.toBeInstanceOf(OrderRuleError);
  await expect(p).rejects.toMatchObject({ code });
}

describe('parseShipperRequest', () => {
  it('accepts known actions, failed needs a reason', () => {
    expect(parseShipperRequest({ action: 'picked_up' })).toEqual({ action: 'picked_up' });
    expect(parseShipperRequest({ action: 'delivered', collected: 'yes' })).toEqual({
      action: 'delivered',
      collected: false,
    });
    expect(parseShipperRequest({ action: 'failed', reason: '  Sai địa chỉ ' })).toEqual({
      action: 'failed',
      reason: 'Sai địa chỉ',
    });
    expect(() => parseShipperRequest({ action: 'failed', reason: ' ' })).toThrow(OrderRuleError);
    expect(() => parseShipperRequest({ action: 'teleport' })).toThrow(OrderRuleError);
  });
});

describe('handleShipperOrder – delivered', () => {
  it('requires "Đã đến nơi" first', async () => {
    const { db } = setup({ delivery: { shipper: { id: 'shipper', name: 'Shipper A' } } });
    await expectRuleError(
      handleShipperOrder(db, shipper, 'o1', { action: 'delivered', collected: true }, now),
      'not_arrived',
    );
  });

  it('COD: requires confirming the cash was collected', async () => {
    const { db } = setup({});
    await expectRuleError(
      handleShipperOrder(db, shipper, 'o1', { action: 'delivered' }, now),
      'collect_required',
    );
  });

  it('COD: marks paid, records cod for reconciliation and adds to cod_holding', async () => {
    const { db, writeTo } = setup({});
    const res = await handleShipperOrder(db, shipper, 'o1', { action: 'delivered', collected: true }, now);
    expect(res).toMatchObject({ status: 'completed', collected: 85000 });

    const order = decodeFields(writeTo('orders/o1')!.update.fields);
    expect(order.status).toBe('completed');
    expect(order.payment_status).toBe('paid');
    // Màn Đối soát COD (bước 12) tìm đơn theo cod.settled == false.
    expect(order.cod).toMatchObject({ amount: 85000, collected: true, settled: false, settlement_id: null });
    expect((order.delivery as Record<string, unknown>).done_day).toBe('20261128');

    const status = writeTo('shipper_status/shipper');
    const inc = transform(status, 'cod_holding');
    expect(inc && 'increment' in inc ? decodeValue(inc.increment) : null).toBe(85000);
    expect(transform(status, 'active_order_ids')).toBeDefined();
    expect(transform(status, 'delivered_today')).toBeDefined();
  });

  it('prepaid VietQR without extra fees: nothing to collect', async () => {
    const { db, writeTo } = setup({ payment_method: 'vietqr', payment_status: 'paid' });
    await handleShipperOrder(db, shipper, 'o1', { action: 'delivered' }, now);
    expect(decodeFields(writeTo('orders/o1')!.update.fields).cod).toBeUndefined();
    expect(transform(writeTo('shipper_status/shipper'), 'cod_holding')).toBeUndefined();
  });

  it('prepaid VietQR with a redelivery fee: collects only the fee', async () => {
    const { db, writeTo } = setup({
      payment_method: 'vietqr',
      payment_status: 'paid',
      extra_fees: [{ reason: 'redelivery', amount: 15000 }],
    });
    await handleShipperOrder(db, shipper, 'o1', { action: 'delivered', collected: true }, now);
    expect(decodeFields(writeTo('orders/o1')!.update.fields).cod).toMatchObject({ amount: 15000 });
  });

  it('new day resets the daily counters instead of incrementing', async () => {
    const { db, writeTo } = setup({}, { stats_day: '20261127', delivered_today: 9 });
    await handleShipperOrder(db, shipper, 'o1', { action: 'delivered', collected: true }, now);
    const status = writeTo('shipper_status/shipper')!;
    expect(decodeFields(status.update.fields)).toMatchObject({
      stats_day: '20261128',
      delivered_today: 1,
      failed_today: 0,
    });
    expect(transform(status, 'delivered_today')).toBeUndefined();
  });
});

describe('handleShipperOrder – guards', () => {
  it('rejects someone else’s order and the wrong status', async () => {
    const other = setup({ delivery: { shipper: { id: 'shipper2' } } });
    await expectRuleError(
      handleShipperOrder(other.db, shipper, 'o1', { action: 'arrived' }, now),
      'not_your_order',
    );
    const ready = setup({ status: 'ready' });
    await expectRuleError(
      handleShipperOrder(ready.db, shipper, 'o1', { action: 'delivered', collected: true }, now),
      'wrong_status',
    );
  });

  it('only active shipper accounts', async () => {
    const { db } = fakeDb({ 'users/shipper': { role: 'customer', is_active: true } });
    await expectRuleError(handleShipperOrder(db, shipper, 'o1', { action: 'arrived' }, now), 'not_shipper');
  });

  it('failed needs arrival + wait + calls, then records the attempt', async () => {
    const early = setup({ delivery: { shipper: { id: 'shipper' }, arrived_at: minutesAgo(3) } });
    await expectRuleError(
      handleShipperOrder(early.db, shipper, 'o1', { action: 'failed', reason: 'Khách không có nhà' }, now),
      'too_early',
    );

    const ok = setup({
      order_code: 'ON-051226-001',
      delivery: {
        shipper: { id: 'shipper' },
        address_text: '12 Lê Lợi',
        arrived_at: minutesAgo(12),
        call_attempts: [minutesAgo(11), minutesAgo(5)],
      },
    });
    const res = await handleShipperOrder(ok.db, shipper, 'o1', { action: 'failed', reason: 'Khách không có nhà' }, now);
    expect(res.status).toBe('delivery_failed');
    expect(ok.writes).toHaveLength(3);
    const failedTransform = transform(ok.writeTo('orders/o1'), 'failed_attempts');
    expect(failedTransform).toBeDefined();
    expect(transform(ok.writeTo('shipper_status/shipper'), 'cod_holding')).toBeUndefined();
    expect(transform(ok.writeTo('shipper_status/shipper'), 'failed_today')).toBeDefined();

    // Sổ failed_deliveries được tạo đồng bộ với exists: false và dữ liệu khớp failed_attempts.
    const ledger = ok.writeTo('shipper_status/shipper/failed_deliveries/o1_0');
    expect(ledger).toBeDefined();
    expect(ledger?.currentDocument).toEqual({ exists: false });
    const ledgerData = decodeFields(ledger!.update.fields);
    expect(ledgerData).toEqual({
      order_id: 'o1',
      attempt: 0,
      order_code: 'ON-051226-001',
      address: '12 Lê Lợi',
      reason: 'Khách không có nhà',
      call_attempts: 2,
      total: 85000,
      payment_method: 'cash',
      at: now,
    });
    const appended =
      failedTransform && 'appendMissingElements' in failedTransform
        ? (decodeValue(failedTransform.appendMissingElements.values[0]) as Record<string, unknown>)
        : null;
    expect(appended).toEqual({
      at: now,
      by: { id: 'shipper', name: 'Shipper A' },
      reason: 'Khách không có nhà',
      call_attempts: 2,
    });
    expect(early.writes).toHaveLength(0);
  });

  it('failed uses next attempt index when order already has prior failed attempts', async () => {
    const ok = setup({
      order_code: 'ON-051226-001',
      failed_attempts: [
        { at: minutesAgo(60), by: { id: 'other_shipper', name: 'Shipper B' }, reason: 'Sai địa chỉ', call_attempts: 2 },
        { at: minutesAgo(30), by: { id: 'shipper', name: 'Shipper A' }, reason: 'Không liên lạc được', call_attempts: 2 },
      ],
      delivery: {
        shipper: { id: 'shipper' },
        address_text: '12 Lê Lợi',
        arrived_at: minutesAgo(12),
        call_attempts: [minutesAgo(11), minutesAgo(5)],
      },
    });
    await handleShipperOrder(ok.db, shipper, 'o1', { action: 'failed', reason: 'Khách từ chối nhận hàng' }, now);
    expect(ok.writeTo('shipper_status/shipper/failed_deliveries/o1_0')).toBeUndefined();
    expect(ok.writeTo('shipper_status/shipper/failed_deliveries/o1_1')).toBeUndefined();
    const ledger = ok.writeTo('shipper_status/shipper/failed_deliveries/o1_2');
    expect(ledger?.currentDocument).toEqual({ exists: false });
    expect(decodeFields(ledger!.update.fields)).toMatchObject({
      order_id: 'o1',
      attempt: 2,
      reason: 'Khách từ chối nhận hàng',
      at: now,
    });
  });

  it('repeated failed call after status already delivery_failed is rejected with no writes', async () => {
    const alreadyFailed = setup({
      status: 'delivery_failed',
      delivery: {
        shipper: { id: 'shipper' },
        arrived_at: minutesAgo(12),
        call_attempts: [minutesAgo(11), minutesAgo(5)],
      },
    });
    await expectRuleError(
      handleShipperOrder(alreadyFailed.db, shipper, 'o1', { action: 'failed', reason: 'Khách không có nhà' }, now),
      'wrong_status',
    );
    expect(alreadyFailed.writes).toHaveLength(0);
  });

  it('aborted transaction commit does not persist ledger separately', async () => {
    const base = setup({
      delivery: {
        shipper: { id: 'shipper' },
        arrived_at: minutesAgo(12),
        call_attempts: [minutesAgo(11), minutesAgo(5)],
      },
    });
    const persisted: FsWrite[] = [];
    const failingDb = {
      ...base.db,
      runOptimistic: async <T>(fn: (s: string) => Promise<{ writes: FsWrite[]; result: T }>) => {
        await fn('session');
        throw new Error('simulated commit conflict');
      },
    } as unknown as Firestore;

    await expect(
      handleShipperOrder(failingDb, shipper, 'o1', { action: 'failed', reason: 'Khách không có nhà' }, now),
    ).rejects.toThrow('simulated commit conflict');
    expect(persisted).toHaveLength(0);
  });
});
