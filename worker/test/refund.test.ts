import { describe, expect, it } from 'vitest';
import { refundAfterReadyCancel } from '../src/dispatch/staff';

describe('ready cancellation value-based refund', () => {
  it('does not refund uncollected redelivery fees, including multiple retries', () => {
    expect(refundAfterReadyCancel({ total: 100000, extra_fees: [{ amount: 15000 }] })).toBe(85000);
    expect(refundAfterReadyCancel({ total: 115000, extra_fees: [{ amount: 15000 }, { amount: 15000 }] })).toBe(85000);
  });
  it('keeps pending removed-item refunds and excludes already refunded items', () => {
    const order = { total: 80000, extra_fees: [{ amount: 15000 }] };
    expect(refundAfterReadyCancel({ ...order, refund: { required: true, amount: 20000, done: false } })).toBe(85000);
    expect(refundAfterReadyCancel({ ...order, refund: { required: true, amount: 20000, done: true } })).toBe(65000);
  });
  it('uses order value for admin-attached over/underpayments, as explicitly selected', () => {
    for (const paid of [80000, 90000]) {
      expect(refundAfterReadyCancel({ total: 100000, extra_fees: [{ amount: 15000 }], payment: { paid_amount: paid } })).toBe(85000);
    }
  });
  it('rejects corrupted money instead of clamping or making a negative refund', () => {
    for (const order of [
      { total: 10, extra_fees: [{ amount: 11 }] },
      { total: '85000' }, { total: NaN }, { total: 85000, extra_fees: 'bad' },
      { total: 85000, refund: { required: true, done: false, amount: -1 } },
    ]) {
      expect(() => refundAfterReadyCancel(order)).toThrow();
    }
  });
});
