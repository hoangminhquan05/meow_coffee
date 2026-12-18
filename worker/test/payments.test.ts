import { describe, expect, it } from 'vitest';
import { isPaymentExpired } from '../src/payments/expire';
import { canAttach } from '../src/payments/resolve';
import { decodeFields, type Firestore, type FsWrite } from '../src/firebase/firestore';
import {
  checkSepayAuth,
  decideInStore,
  decideMatch,
  extractInStoreRef,
  extractOrderCode,
  handleSepayWebhook,
  safeEqual,
} from '../src/payments/sepay';

describe('SePay auth', () => {
  it('accepts "Apikey <key>" only with the right key', () => {
    expect(checkSepayAuth('Apikey abc123', 'abc123')).toBe(true);
    expect(checkSepayAuth('apikey  abc123 ', 'abc123')).toBe(true);
    expect(checkSepayAuth('Bearer abc123', 'abc123')).toBe(false);
    expect(checkSepayAuth('Apikey wrong', 'abc123')).toBe(false);
    expect(checkSepayAuth(null, 'abc123')).toBe(false);
    expect(checkSepayAuth('Apikey abc123', undefined)).toBe(false); // chưa cấu hình khóa → chặn
    expect(safeEqual('a', 'ab')).toBe(false);
  });
});

describe('extractOrderCode', () => {
  it('finds ON code inside bank transfer text', () => {
    expect(extractOrderCode('ON231126005')).toBe('ON-231126-005');
    expect(extractOrderCode('MBVCB.123.NGUYEN VAN A chuyen tien ON231126005 FT24')).toBe('ON-231126-005');
    expect(extractOrderCode('on 231126 005')).toBe('ON-231126-005');
    expect(extractOrderCode('ON-231126-005')).toBe('ON-231126-005');
    expect(extractOrderCode(null, 'abc', 'ON2311260051')).toBeNull(); // dư số → không nhận
    expect(extractOrderCode('chuyen tien an trua')).toBeNull();
  });
});

describe('decideMatch', () => {
  const order = {
    channel: 'online',
    payment_method: 'vietqr',
    status: 'awaiting_payment',
    payment_status: 'unpaid',
    total: 85000,
  };
  it('matches exact amount on awaiting order', () => {
    expect(decideMatch(order, 85000)).toEqual({ ok: true });
  });
  it('flags every mismatch for admin review', () => {
    expect(decideMatch(null, 85000)).toEqual({ ok: false, reason: 'order_not_found' });
    expect(decideMatch(order, 80000)).toEqual({ ok: false, reason: 'amount_mismatch' });
    expect(decideMatch({ ...order, status: 'cancelled' }, 85000)).toEqual({ ok: false, reason: 'not_awaiting' });
    expect(decideMatch({ ...order, payment_method: 'cash' }, 85000)).toEqual({ ok: false, reason: 'not_vietqr' });
  });
});

describe('isPaymentExpired', () => {
  const now = new Date('2026-11-24T03:00:00Z');
  const base = { status: 'awaiting_payment', payment_status: 'unpaid' };
  it('expires only unpaid awaiting orders past the deadline', () => {
    expect(isPaymentExpired({ ...base, payment: { expires_at: new Date('2026-11-24T02:59:00Z') } }, now)).toBe(true);
    expect(isPaymentExpired({ ...base, payment: { expires_at: new Date('2026-11-24T03:01:00Z') } }, now)).toBe(false);
    expect(isPaymentExpired({ ...base, status: 'pending', payment: { expires_at: new Date(0) } }, now)).toBe(false);
    expect(isPaymentExpired({ ...base, payment: {} }, now)).toBe(false);
  });
});

describe('canAttach', () => {
  const order = { channel: 'online', payment_method: 'vietqr', status: 'awaiting_payment', payment_status: 'unpaid' };
  it('allows awaiting or expired-cancelled VietQR orders', () => {
    expect(canAttach(order)).toBeNull();
    expect(canAttach({ ...order, status: 'cancelled', cancel_reason: 'Quá hạn thanh toán' })).toBeNull();
  });
  it('rejects others', () => {
    expect(canAttach({ ...order, status: 'cancelled', cancel_reason: 'Đổi ý' })).not.toBeNull();
    expect(canAttach({ ...order, payment_status: 'paid' })).not.toBeNull();
    expect(canAttach({ ...order, payment_method: 'cash' })).not.toBeNull();
    expect(canAttach(null)).not.toBeNull();
  });
});

describe('QR bán tại quầy (MEOW…)', () => {
  it('finds the in-store payment_ref inside bank transfer text', () => {
    expect(extractInStoreRef('MEOW181226143005')).toBe('MEOW181226143005');
    expect(extractInStoreRef(null, 'MBVCB.1.NGUYEN VAN A chuyen tien meow 181226143005 FT24')).toBe('MEOW181226143005');
    expect(extractInStoreRef('MEOW1812261430051')).toBeNull(); // dư số → không nhận
    expect(extractInStoreRef('ON231126005')).toBeNull();
  });

  it('matches only a waiting payment with the exact amount', () => {
    const waiting = { amount: 59000, status: 'waiting' };
    expect(decideInStore(waiting, 59000)).toEqual({ ok: true });
    expect(decideInStore(waiting, 50000)).toEqual({ ok: false, reason: 'amount_mismatch' });
    expect(decideInStore(null, 59000)).toEqual({ ok: false, reason: 'in_store_not_found' });
    expect(decideInStore({ ...waiting, status: 'cancelled' }, 59000)).toEqual({ ok: false, reason: 'in_store_cancelled' });
    expect(decideInStore({ ...waiting, status: 'paid' }, 59000)).toEqual({ ok: false, reason: 'in_store_paid' });
  });

  /** Firestore giả: đọc từ `docs`, gom các lệnh ghi của transaction. */
  function fakeDb(docs: Record<string, Record<string, unknown>>) {
    const writes: FsWrite[] = [];
    const read = (path: string) =>
      docs[path] ? { id: path.split('/').pop()!, name: `db/${path}`, data: docs[path], updateTime: 'v1' } : null;
    const db = {
      docName: (path: string) => `db/${path}`,
      get: async (path: string) => read(path),
      findWhere: async () => [],
      runTransaction: async <T>(fn: (tx: string) => Promise<{ writes: FsWrite[]; result: T }>) => {
        const r = await fn('tx');
        writes.push(...r.writes);
        return r.result;
      },
    } as unknown as Firestore;
    const fieldsOf = (path: string) => {
      const w = writes.find((x) => x.update.name === `db/${path}`);
      return w ? decodeFields(w.update.fields) : null;
    };
    return { db, writes, fieldsOf };
  }

  const payload = { id: 77, transferType: 'in', transferAmount: 59000, content: 'NGUYEN VAN A MEOW181226143005' };

  it('marks the waiting payment paid and keeps the transaction out of review', async () => {
    const { db, writes, fieldsOf } = fakeDb({
      'in_store_payments/MEOW181226143005': { amount: 59000, status: 'waiting' },
    });
    const r = await handleSepayWebhook(db, payload);
    expect(r).toEqual({ result: 'matched', order_code: undefined, payment_ref: 'MEOW181226143005' });
    expect(fieldsOf('payment_transactions/sepay_77')).toMatchObject({ status: 'matched', payment_ref: 'MEOW181226143005' });
    expect(fieldsOf('in_store_payments/MEOW181226143005')).toEqual({
      status: 'paid',
      paid_amount: 59000,
      tx_id: 'sepay_77',
    });
    expect(writes[1].currentDocument).toEqual({ updateTime: 'v1' });
  });

  it('sends a wrong amount or a cancelled QR to review without touching the payment', async () => {
    for (const [stored, reason] of [
      [{ amount: 60000, status: 'waiting' }, 'amount_mismatch'],
      [{ amount: 59000, status: 'cancelled' }, 'in_store_cancelled'],
    ] as const) {
      const { db, writes, fieldsOf } = fakeDb({ 'in_store_payments/MEOW181226143005': stored });
      expect((await handleSepayWebhook(db, payload)).result).toBe('needs_review');
      expect(fieldsOf('payment_transactions/sepay_77')).toMatchObject({ status: 'needs_review', reason });
      expect(writes).toHaveLength(1);
    }
  });
});
