import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';

import {
  AuthError,
  BATCH_GET_CHUNK_SIZE,
  COMMIT_CHUNK_SIZE,
  CheckpointError,
  CliArgError,
  CreateCollisionError,
  FileCheckpointStore,
  MalformedOrderDataError,
  createFirestoreRestAdapter,
  createInitialCheckpoint,
  documentRoot,
  parseCliArgs,
  runMigration,
  validateCheckpoint,
} from './migrate-failed-deliveries.mjs';

const PROJECT = 'meowcoffee-cb07b';
const ROOT = documentRoot(PROJECT, '(default)');

function fsOrder(orderId, { orderCode = `ON-${orderId}`, address = '12 Lê Lợi', total = 85000, paymentMethod = 'cash', attempts = [] } = {}) {
  return {
    name: `${ROOT}/orders/${orderId}`,
    fields: {
      order_code: { stringValue: orderCode },
      delivery: { mapValue: { fields: { address_text: { stringValue: address } } } },
      total: { integerValue: String(total) },
      payment_method: { stringValue: paymentMethod },
      failed_attempts: {
        arrayValue: {
          values: attempts.map((a) => ({
            mapValue: {
              fields: {
                ...(a.at !== undefined ? { at: { timestampValue: a.at } } : {}),
                ...(a.byId !== undefined
                  ? { by: { mapValue: { fields: { id: { stringValue: a.byId } } } } }
                  : {}),
                ...(a.reason !== undefined ? { reason: { stringValue: a.reason } } : {}),
                ...(a.calls !== undefined ? { call_attempts: { integerValue: String(a.calls) } } : {}),
              },
            },
          })),
        },
      },
    },
  };
}

class MemoryCheckpointStore {
  constructor(initial = null) {
    this.saved = initial ? structuredClone(initial) : null;
    this.saveCount = 0;
  }

  async load(expected) {
    if (!this.saved) return createInitialCheckpoint(expected);
    return structuredClone(validateCheckpoint(this.saved, expected));
  }

  async save(state) {
    this.saved = structuredClone(state);
    this.saveCount += 1;
  }
}

function makeFakeFetch({ orders = [], existingDocs = new Set(), onCommit, onQuery, onBatchGet } = {}) {
  const calls = { query: [], batchGet: [], commit: [] };
  const sortedOrders = [...orders].sort((a, b) => a.name.localeCompare(b.name));
  const persisted = new Map();
  for (const name of existingDocs) {
    persisted.set(name, { existing: true });
  }

  const fetchImpl = async (url, init) => {
    const body = JSON.parse(init.body);
    if (url.endsWith(':runQuery')) {
      calls.query.push(body);
      if (onQuery) {
        const override = await onQuery(body, calls.query.length);
        if (override) return override;
      }
      const sq = body.structuredQuery;
      const cursor = sq.startAt?.values?.[0]?.referenceValue ?? null;
      const filtered = cursor ? sortedOrders.filter((o) => o.name > cursor) : sortedOrders;
      const slice = filtered.slice(0, sq.limit);
      const payload = slice.length > 0 ? slice.map((document) => ({ document })) : [{ readTime: '2026-12-05T00:00:00Z' }];
      return new Response(JSON.stringify(payload), { status: 200 });
    }

    if (url.endsWith(':batchGet')) {
      calls.batchGet.push(body.documents);
      if (onBatchGet) {
        const override = await onBatchGet(body.documents, calls.batchGet.length);
        if (override) return override;
      }
      const payload = body.documents.map((name) =>
        persisted.has(name) ? { found: { name, fields: {} } } : { missing: name },
      );
      return new Response(JSON.stringify(payload), { status: 200 });
    }

    if (url.endsWith(':commit')) {
      calls.commit.push(body.writes);
      if (onCommit) {
        const override = await onCommit(body.writes, calls.commit.length, persisted);
        if (override) return override;
      }
      for (const w of body.writes) {
        assert.deepEqual(w.currentDocument, { exists: false });
        if (persisted.has(w.update.name)) {
          return new Response(JSON.stringify({ error: { status: 'ALREADY_EXISTS' } }), { status: 409 });
        }
      }
      for (const w of body.writes) {
        persisted.set(w.update.name, w.update.fields);
      }
      return new Response(JSON.stringify({ writeResults: body.writes.map(() => ({})) }), { status: 200 });
    }

    throw new Error(`Unexpected URL: ${url}`);
  };

  return { fetchImpl, calls, persisted };
}

test('CLI parsing enforces required project, bounds, unknown flags, and separate checkpoints', () => {
  assert.deepEqual(parseCliArgs(['--help']), { help: true });
  assert.throws(() => parseCliArgs([]), CliArgError);
  assert.throws(() => parseCliArgs(['--project', 'BAD_ID']), CliArgError);
  assert.throws(() => parseCliArgs(['--project', PROJECT, '--unknown']), CliArgError);
  assert.throws(() => parseCliArgs(['--project', PROJECT, '--page-size', '0']), CliArgError);
  assert.throws(() => parseCliArgs(['--project', PROJECT, '--page-size', '201']), CliArgError);
  assert.throws(() => parseCliArgs(['--project', PROJECT, '--max-pages', '101']), CliArgError);
  assert.throws(() => parseCliArgs(['--project', PROJECT, '--checkpoint']), CliArgError);

  const dry = parseCliArgs(['--project', PROJECT]);
  const apply = parseCliArgs(['--project', PROJECT, '--apply']);
  assert.equal(dry.mode, 'dry-run');
  assert.equal(apply.mode, 'apply');
  assert.notEqual(dry.checkpointPath, apply.checkpointPath);
});

test('missing FIRESTORE_MIGRATION_ACCESS_TOKEN fails before any network call', () => {
  let called = false;
  assert.throws(
    () =>
      createFirestoreRestAdapter({
        projectId: PROJECT,
        accessToken: '',
        fetchImpl: async () => {
          called = true;
          throw new Error('should not be called');
        },
      }),
    AuthError,
  );
  assert.equal(called, false);
});

test('paginated dry-run and resume use startAfter without re-reading page 1, and completed skips network', async () => {
  const orders = [
    fsOrder('o1', { attempts: [{ at: '2026-12-05T10:00:00Z', byId: 's1', reason: 'Không nghe máy', calls: 2 }] }),
    fsOrder('o2', { attempts: [{ at: '2026-12-05T11:00:00Z', byId: 's1', reason: 'Sai địa chỉ', calls: 2 }] }),
    fsOrder('o3', { attempts: [{ at: '2026-12-05T12:00:00Z', byId: 's2', reason: 'Khách từ chối', calls: 3 }] }),
  ];
  const { fetchImpl, calls, persisted } = makeFakeFetch({ orders });
  const adapter = createFirestoreRestAdapter({ projectId: PROJECT, accessToken: 'tok', fetchImpl });
  const store = new MemoryCheckpointStore();

  const run1 = await runMigration({
    config: parseCliArgs(['--project', PROJECT, '--page-size', '2', '--max-pages', '1']),
    adapter,
    checkpointStore: store,
  });
  assert.equal(run1.pagesThisRun, 1);
  assert.equal(run1.state.completed, false);
  assert.equal(run1.state.cursor, `${ROOT}/orders/o2`);
  assert.equal(run1.state.stats.wouldCreate, 2);
  assert.equal(run1.state.stats.created, 0);
  assert.equal(calls.commit.length, 0);
  assert.equal(persisted.size, 0);

  const run2 = await runMigration({
    config: parseCliArgs(['--project', PROJECT, '--page-size', '2', '--max-pages', '5']),
    adapter,
    checkpointStore: store,
  });
  assert.equal(run2.pagesThisRun, 1);
  assert.equal(run2.state.completed, true);
  assert.equal(run2.state.stats.ordersScanned, 3);
  assert.equal(run2.state.stats.wouldCreate, 3);
  assert.deepEqual(calls.query[1].structuredQuery.startAt, {
    values: [{ referenceValue: `${ROOT}/orders/o2` }],
    before: false,
  });

  // Completed checkpoint makes zero network calls on rerun.
  const queryCountBefore = calls.query.length;
  const run3 = await runMigration({
    config: parseCliArgs(['--project', PROJECT, '--page-size', '2', '--max-pages', '5']),
    adapter,
    checkpointStore: store,
  });
  assert.equal(run3.skippedCompleted, true);
  assert.equal(calls.query.length, queryCountBefore);
});

test('checkpoint mode or project mismatch fails before any network request', async () => {
  const { fetchImpl, calls } = makeFakeFetch({ orders: [] });
  const adapter = createFirestoreRestAdapter({ projectId: PROJECT, accessToken: 'tok', fetchImpl });

  const dryStore = new MemoryCheckpointStore(
    createInitialCheckpoint({ projectId: PROJECT, databaseId: '(default)', mode: 'dry-run' }),
  );
  await assert.rejects(
    runMigration({
      config: parseCliArgs(['--project', PROJECT, '--apply']),
      adapter,
      checkpointStore: dryStore,
    }),
    CheckpointError,
  );
  assert.equal(calls.query.length, 0);

  const otherProjectStore = new MemoryCheckpointStore(
    createInitialCheckpoint({ projectId: 'other-project', databaseId: '(default)', mode: 'apply' }),
  );
  await assert.rejects(
    runMigration({
      config: parseCliArgs(['--project', PROJECT, '--apply']),
      adapter,
      checkpointStore: otherProjectStore,
    }),
    CheckpointError,
  );
  assert.equal(calls.query.length, 0);
});

test('apply creates missing entries for multiple shippers using historical f.by.id and leaves existing untouched', async () => {
  const existingName = `${ROOT}/shipper_status/s1/failed_deliveries/o1_0`;
  const orders = [
    fsOrder('o1', {
      orderCode: 'ON-051226-001',
      address: '99 Trần Phú',
      total: 40000,
      paymentMethod: 'vietqr',
      attempts: [
        { at: '2026-12-05T10:00:00Z', byId: 's1', reason: 'Không nghe máy', calls: 2 },
        { at: '2026-12-05T11:00:00Z', byId: 's2', reason: 'Khách từ chối', calls: 3 },
      ],
    }),
  ];
  const { fetchImpl, calls, persisted } = makeFakeFetch({ orders, existingDocs: new Set([existingName]) });
  const adapter = createFirestoreRestAdapter({ projectId: PROJECT, accessToken: 'tok', fetchImpl });
  const store = new MemoryCheckpointStore();

  const res = await runMigration({
    config: parseCliArgs(['--project', PROJECT, '--apply']),
    adapter,
    checkpointStore: store,
  });

  assert.equal(res.state.completed, true);
  assert.equal(res.state.stats.candidatesFound, 2);
  assert.equal(res.state.stats.existingSkipped, 1);
  assert.equal(res.state.stats.created, 1);
  assert.equal(calls.commit.length, 1);
  assert.equal(calls.commit[0].length, 1);
  assert.deepEqual(persisted.get(existingName), { existing: true });

  const createdName = `${ROOT}/shipper_status/s2/failed_deliveries/o1_1`;
  assert.deepEqual(persisted.get(createdName), {
    order_id: { stringValue: 'o1' },
    attempt: { integerValue: '1' },
    order_code: { stringValue: 'ON-051226-001' },
    address: { stringValue: '99 Trần Phú' },
    reason: { stringValue: 'Khách từ chối' },
    call_attempts: { integerValue: '3' },
    total: { integerValue: '40000' },
    payment_method: { stringValue: 'vietqr' },
    at: { timestampValue: '2026-12-05T11:00:00Z' },
  });
});

test('batchGet chunks candidates and rejects incomplete responses', async () => {
  const attempts = Array.from({ length: BATCH_GET_CHUNK_SIZE + 5 }, (_, i) => ({
    at: '2026-12-05T10:00:00Z',
    byId: 's1',
    reason: `Lý do ${i}`,
    calls: 2,
  }));
  const orders = [fsOrder('o-many', { attempts })];
  const { fetchImpl, calls } = makeFakeFetch({ orders });
  const adapter = createFirestoreRestAdapter({ projectId: PROJECT, accessToken: 'tok', fetchImpl });
  const store = new MemoryCheckpointStore();

  const res = await runMigration({
    config: parseCliArgs(['--project', PROJECT]),
    adapter,
    checkpointStore: store,
  });
  assert.equal(calls.batchGet.length, 2);
  assert.equal(calls.batchGet[0].length, BATCH_GET_CHUNK_SIZE);
  assert.equal(calls.batchGet[1].length, 5);
  assert.equal(res.state.stats.wouldCreate, BATCH_GET_CHUNK_SIZE + 5);

  // Omitted name in batchGet response must fail rather than treating it as missing.
  const incomplete = makeFakeFetch({
    orders: [fsOrder('o1', { attempts: [{ at: '2026-12-05T10:00:00Z', byId: 's1', reason: 'A', calls: 2 }] })],
    onBatchGet: async () => new Response(JSON.stringify([]), { status: 200 }),
  });
  const badAdapter = createFirestoreRestAdapter({
    projectId: PROJECT,
    accessToken: 'tok',
    fetchImpl: incomplete.fetchImpl,
  });
  await assert.rejects(
    runMigration({
      config: parseCliArgs(['--project', PROJECT]),
      adapter: badAdapter,
      checkpointStore: new MemoryCheckpointStore(),
    }),
    /Incomplete Firestore batchGet/,
  );
});

test('concurrent create collision re-reads chunk and retries only still-missing entries', async () => {
  const orders = [
    fsOrder('o1', {
      attempts: [
        { at: '2026-12-05T10:00:00Z', byId: 's1', reason: 'Lần 1', calls: 2 },
        { at: '2026-12-05T11:00:00Z', byId: 's1', reason: 'Lần 2', calls: 2 },
      ],
    }),
  ];
  const racingDoc = `${ROOT}/shipper_status/s1/failed_deliveries/o1_0`;
  const { fetchImpl, calls, persisted } = makeFakeFetch({
    orders,
    onCommit: async (_writes, commitAttempt, storeMap) => {
      if (commitAttempt === 1) {
        // Simulate Worker concurrently creating o1_0 right before commit.
        storeMap.set(racingDoc, { concurrent: true });
        return new Response(JSON.stringify({ error: { status: 'ALREADY_EXISTS' } }), { status: 409 });
      }
      return null;
    },
  });
  const adapter = createFirestoreRestAdapter({ projectId: PROJECT, accessToken: 'tok', fetchImpl });
  const store = new MemoryCheckpointStore();

  const res = await runMigration({
    config: parseCliArgs(['--project', PROJECT, '--apply']),
    adapter,
    checkpointStore: store,
  });
  assert.equal(res.state.completed, true);
  assert.equal(res.state.stats.created, 1);
  assert.equal(res.state.stats.existingSkipped, 1);
  assert.equal(calls.commit.length, 2);
  assert.equal(calls.commit[1].length, 1);
  assert.deepEqual(persisted.get(racingDoc), { concurrent: true });
  assert.ok(persisted.has(`${ROOT}/shipper_status/s1/failed_deliveries/o1_1`));
});

test('partial chunk failure preserves cursor and rerun is idempotent', async () => {
  const attempts = Array.from({ length: COMMIT_CHUNK_SIZE + 2 }, (_, i) => ({
    at: '2026-12-05T10:00:00Z',
    byId: 's1',
    reason: `Lần ${i}`,
    calls: 2,
  }));
  const orders = [fsOrder('o-big', { attempts })];
  let failSecondChunk = true;
  const { fetchImpl, persisted } = makeFakeFetch({
    orders,
    onCommit: async (_writes, attempt) => {
      if (failSecondChunk && attempt === 2) {
        return new Response(JSON.stringify({ error: { status: 'UNAVAILABLE' } }), { status: 503 });
      }
      return null;
    },
  });
  const adapter = createFirestoreRestAdapter({ projectId: PROJECT, accessToken: 'tok', fetchImpl });
  const store = new MemoryCheckpointStore();

  await assert.rejects(
    runMigration({
      config: parseCliArgs(['--project', PROJECT, '--apply']),
      adapter,
      checkpointStore: store,
    }),
    /HTTP 503/,
  );
  assert.equal(store.saveCount, 0);
  assert.equal(persisted.size, COMMIT_CHUNK_SIZE);

  // Rerun skips the 100 already-created entries and creates only the remaining 2.
  failSecondChunk = false;
  const rerun = await runMigration({
    config: parseCliArgs(['--project', PROJECT, '--apply']),
    adapter,
    checkpointStore: store,
  });
  assert.equal(rerun.state.completed, true);
  assert.equal(rerun.state.stats.existingSkipped, COMMIT_CHUNK_SIZE);
  assert.equal(rerun.state.stats.created, 2);
  assert.equal(persisted.size, COMMIT_CHUNK_SIZE + 2);
});

test('malformed historical by.id or timestamp fails page without advancing checkpoint', async () => {
  const badOwner = makeFakeFetch({
    orders: [fsOrder('o1', { attempts: [{ at: '2026-12-05T10:00:00Z', byId: 'bad/id', reason: 'A' }] })],
  });
  const store1 = new MemoryCheckpointStore();
  await assert.rejects(
    runMigration({
      config: parseCliArgs(['--project', PROJECT, '--apply']),
      adapter: createFirestoreRestAdapter({ projectId: PROJECT, accessToken: 'tok', fetchImpl: badOwner.fetchImpl }),
      checkpointStore: store1,
    }),
    MalformedOrderDataError,
  );
  assert.equal(store1.saveCount, 0);

  const missingAt = makeFakeFetch({
    orders: [fsOrder('o2', { attempts: [{ byId: 's1', reason: 'A' }] })],
  });
  const store2 = new MemoryCheckpointStore();
  await assert.rejects(
    runMigration({
      config: parseCliArgs(['--project', PROJECT, '--apply']),
      adapter: createFirestoreRestAdapter({ projectId: PROJECT, accessToken: 'tok', fetchImpl: missingAt.fetchImpl }),
      checkpointStore: store2,
    }),
    MalformedOrderDataError,
  );
  assert.equal(store2.saveCount, 0);
});

test('HTTP 401/403 throws AuthError immediately without retrying', async () => {
  const { fetchImpl, calls } = makeFakeFetch({
    onQuery: async () => new Response(JSON.stringify({ error: { status: 'PERMISSION_DENIED' } }), { status: 403 }),
  });
  await assert.rejects(
    runMigration({
      config: parseCliArgs(['--project', PROJECT]),
      adapter: createFirestoreRestAdapter({ projectId: PROJECT, accessToken: 'tok', fetchImpl }),
      checkpointStore: new MemoryCheckpointStore(),
    }),
    AuthError,
  );
  assert.equal(calls.query.length, 1);
});

test('FileCheckpointStore persists atomically and enforces exclusive lock', async () => {
  const tmpDir = await fs.mkdtemp(path.join(os.tmpdir(), 'meow-migrate-test-'));
  try {
    const ckPath = path.join(tmpDir, 'checkpoint.json');
    const store1 = new FileCheckpointStore(ckPath);
    const store2 = new FileCheckpointStore(ckPath);

    await store1.acquireLock();
    await assert.rejects(store2.acquireLock(), CheckpointError);

    const state = createInitialCheckpoint({ projectId: PROJECT, databaseId: '(default)', mode: 'dry-run' });
    state.cursor = `${ROOT}/orders/o1`;
    await store1.save(state);
    await store1.releaseLock();

    await store2.acquireLock();
    const loaded = await store2.load({ projectId: PROJECT, databaseId: '(default)', mode: 'dry-run' });
    assert.equal(loaded.cursor, `${ROOT}/orders/o1`);
    await store2.releaseLock();
  } finally {
    await fs.rm(tmpDir, { recursive: true, force: true });
  }
});
