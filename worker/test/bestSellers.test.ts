import { describe, expect, it } from 'vitest';
import { Firestore } from '../src/firebase/firestore';
import { isBestSellerTime, rankBestSellers, refreshBestSellers } from '../src/orders/bestSellers';

const item = (product_id: string, quantity: unknown, more = {}) => ({
  product_id, name: product_id, unit_price: 20000, quantity, ...more,
});
const order = (items: unknown, status = 'completed') => ({ status, items });

describe('rankBestSellers', () => {
  it('adds quantities over completed orders, most sold first', () => {
    expect(
      rankBestSellers([order([item('a', 1), item('b', 2)]), order([item('a', 3)]), order([item('c', 9)], 'cancelled')]),
    ).toEqual(['a', 'b']);
  });

  it('ignores the same broken lines as the statistics screen', () => {
    const bad = [item('x', 0), item('x', 1.5), item('x', '3'), item(' ', 5), item('x', 5, { name: '' }),
      item('x', 5, { unit_price: -1 }), null];
    expect(rankBestSellers([order(bad), order('oops'), order(undefined), order([item('a', 1)])])).toEqual(['a']);
  });

  it('keeps a stable order for ties and respects the limit', () => {
    expect(rankBestSellers([order([item('b', 2), item('a', 2), item('c', 5)])], 2)).toEqual(['c', 'a']);
  });
});

describe('refreshBestSellers', () => {
  it('only rewrites its own fields of settings/shop_live and never stores quantities', async () => {
    const db = new Firestore('demo', undefined);
    const seen: { since?: Date; writes?: unknown } = {};
    db.findSince = async (_c, _f, since) => {
      seen.since = since;
      return [{ name: 'n', id: 'o1', data: order([item('a', 7)]) }];
    };
    db.commit = async (writes) => void (seen.writes = writes);
    expect(await refreshBestSellers(db, new Date('2026-12-31T00:00:00Z'))).toBe(1);
    expect(seen.since).toEqual(new Date('2026-12-01T00:00:00Z'));
    expect(seen.writes).toEqual([
      {
        update: {
          name: db.docName('settings/shop_live'),
          fields: { best_sellers: { arrayValue: { values: [{ stringValue: 'a' }] } } },
        },
        updateMask: { fieldPaths: ['best_sellers'] },
        updateTransforms: [{ fieldPath: 'best_sellers_at', setToServerValue: 'REQUEST_TIME' }],
      },
    ]);
  });

  it('runs once an hour', () => {
    expect(isBestSellerTime(new Date('2026-12-13T08:00:30Z'))).toBe(true);
    expect(isBestSellerTime(new Date('2026-12-13T08:01:00Z'))).toBe(false);
  });
});
