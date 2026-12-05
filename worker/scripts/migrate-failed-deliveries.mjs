#!/usr/bin/env node
/**
 * Standalone, paginated, checkpointed migration to backfill missing
 * `shipper_status/{uid}/failed_deliveries/{orderId}_{attempt}` ledger entries
 * from historical `orders/{orderId}.failed_attempts`.
 *
 * - Default mode is read-only DRY RUN (no Firestore writes).
 * - Pass `--apply` explicitly to create missing ledger documents (`exists: false`).
 * - Uses explicit `FIRESTORE_MIGRATION_ACCESS_TOKEN` env var (Google OAuth bearer
 *   with authorized Firestore IAM permissions); never reads secret files or logs tokens.
 */
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

export const SCHEMA_VERSION = 1;
export const MIGRATION_ID = 'failed-deliveries-backfill';
export const DEFAULT_DATABASE = '(default)';
export const DEFAULT_PAGE_SIZE = 100;
export const MAX_PAGE_SIZE = 200;
export const DEFAULT_MAX_PAGES = 5;
export const MAX_MAX_PAGES = 100;
export const BATCH_GET_CHUNK_SIZE = 100;
export const COMMIT_CHUNK_SIZE = 100;
export const MAX_COLLISION_RETRIES = 1; // 1 initial attempt + 1 re-read retry = 2 bounded attempts

const PROJECT_ID_RE = /^[a-z0-9-]+$/;
const DATABASE_ID_RE = /^(\(default\)|[a-z0-9-]+)$/;
const DOC_ID_RE = /^(?!\.{1,2}$)[^/]+$/;

export class CliArgError extends Error {
  constructor(message) {
    super(message);
    this.name = 'CliArgError';
  }
}

export class CheckpointError extends Error {
  constructor(message) {
    super(message);
    this.name = 'CheckpointError';
  }
}

export class AuthError extends Error {
  constructor(message) {
    super(message);
    this.name = 'AuthError';
  }
}

export class CreateCollisionError extends Error {
  constructor(message) {
    super(message);
    this.name = 'CreateCollisionError';
  }
}

export class MalformedOrderDataError extends Error {
  constructor(message) {
    super(message);
    this.name = 'MalformedOrderDataError';
  }
}

export function usageText() {
  return [
    'Usage:',
    '  node worker/scripts/migrate-failed-deliveries.mjs --project <project-id> [options]',
    '',
    'Options:',
    '  --project <id>        Required Firebase/GCP project ID (e.g. meowcoffee-cb07b)',
    `  --database <id>       Firestore database ID (default: ${DEFAULT_DATABASE})`,
    `  --page-size <1..${MAX_PAGE_SIZE}>  Orders per page (default: ${DEFAULT_PAGE_SIZE})`,
    `  --max-pages <1..${MAX_MAX_PAGES}>  Max pages per run (default: ${DEFAULT_MAX_PAGES})`,
    '  --checkpoint <path>   Custom checkpoint JSON path',
    '  --apply               Write missing ledger docs (default is read-only dry-run)',
    '  --help, -h            Show this help without requiring credentials',
    '',
    'Environment:',
    '  FIRESTORE_MIGRATION_ACCESS_TOKEN  Google OAuth2 access token with Firestore IAM rights',
  ].join('\n');
}

function parseBoundedInt(raw, flag, min, max) {
  if (raw === undefined || !/^\d+$/.test(raw)) {
    throw new CliArgError(`${flag} must be an integer between ${min} and ${max}`);
  }
  const n = Number(raw);
  if (!Number.isSafeInteger(n) || n < min || n > max) {
    throw new CliArgError(`${flag} must be between ${min} and ${max}`);
  }
  return n;
}

export function defaultCheckpointPath(projectId, mode, scriptDir = path.dirname(fileURLToPath(import.meta.url))) {
  return path.resolve(scriptDir, '..', '.migration-state', `failed-deliveries-${projectId}-${mode}.json`);
}

export function parseCliArgs(argv, scriptDir = path.dirname(fileURLToPath(import.meta.url))) {
  let projectId = '';
  let databaseId = DEFAULT_DATABASE;
  let pageSize = DEFAULT_PAGE_SIZE;
  let maxPages = DEFAULT_MAX_PAGES;
  let checkpointPath = '';
  let apply = false;

  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i];
    if (arg === '--help' || arg === '-h') {
      return { help: true };
    }
    if (arg === '--apply') {
      apply = true;
      continue;
    }
    if (
      arg === '--project' ||
      arg === '--database' ||
      arg === '--page-size' ||
      arg === '--max-pages' ||
      arg === '--checkpoint'
    ) {
      const value = argv[++i];
      if (value === undefined || value.startsWith('--')) {
        throw new CliArgError(`Missing value for ${arg}`);
      }
      if (arg === '--project') projectId = value.trim();
      else if (arg === '--database') databaseId = value.trim();
      else if (arg === '--page-size') pageSize = parseBoundedInt(value, arg, 1, MAX_PAGE_SIZE);
      else if (arg === '--max-pages') maxPages = parseBoundedInt(value, arg, 1, MAX_MAX_PAGES);
      else if (arg === '--checkpoint') checkpointPath = value.trim();
      continue;
    }
    throw new CliArgError(`Unknown or unexpected argument: ${arg}`);
  }

  if (!projectId || !PROJECT_ID_RE.test(projectId)) {
    throw new CliArgError('--project is required and must match ^[a-z0-9-]+$');
  }
  if (!DATABASE_ID_RE.test(databaseId)) {
    throw new CliArgError('--database must be "(default)" or match ^[a-z0-9-]+$');
  }

  const mode = apply ? 'apply' : 'dry-run';
  return {
    help: false,
    projectId,
    databaseId,
    pageSize,
    maxPages,
    mode,
    apply,
    checkpointPath: checkpointPath || defaultCheckpointPath(projectId, mode, scriptDir),
  };
}

export function documentRoot(projectId, databaseId = DEFAULT_DATABASE) {
  return `projects/${projectId}/databases/${databaseId}/documents`;
}

export function createInitialCheckpoint({ projectId, databaseId, mode }) {
  return {
    schemaVersion: SCHEMA_VERSION,
    migrationId: MIGRATION_ID,
    projectId,
    databaseId,
    mode,
    cursor: null,
    completed: false,
    stats: {
      pagesProcessed: 0,
      ordersScanned: 0,
      candidatesFound: 0,
      existingSkipped: 0,
      wouldCreate: 0,
      created: 0,
    },
    updatedAt: null,
  };
}

export function validateCheckpoint(raw, expected) {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
    throw new CheckpointError('Checkpoint must be a JSON object');
  }
  if (raw.schemaVersion !== SCHEMA_VERSION) {
    throw new CheckpointError(`Unsupported checkpoint schemaVersion: ${String(raw.schemaVersion)}`);
  }
  if (raw.migrationId !== MIGRATION_ID) {
    throw new CheckpointError(`Checkpoint migrationId mismatch: ${String(raw.migrationId)}`);
  }
  if (raw.projectId !== expected.projectId) {
    throw new CheckpointError(
      `Checkpoint projectId (${String(raw.projectId)}) does not match --project (${expected.projectId})`,
    );
  }
  if (raw.databaseId !== expected.databaseId) {
    throw new CheckpointError(
      `Checkpoint databaseId (${String(raw.databaseId)}) does not match --database (${expected.databaseId})`,
    );
  }
  if (raw.mode !== expected.mode) {
    throw new CheckpointError(
      `Checkpoint mode (${String(raw.mode)}) does not match current mode (${expected.mode}). Use a separate checkpoint path.`,
    );
  }
  if (typeof raw.completed !== 'boolean') {
    throw new CheckpointError('Checkpoint completed flag must be a boolean');
  }
  const ordersPrefix = `${documentRoot(expected.projectId, expected.databaseId)}/orders/`;
  if (raw.cursor !== null) {
    if (typeof raw.cursor !== 'string' || !raw.cursor.startsWith(ordersPrefix)) {
      throw new CheckpointError('Checkpoint cursor is invalid for this project/database');
    }
  }
  const stats = raw.stats;
  const statKeys = [
    'pagesProcessed',
    'ordersScanned',
    'candidatesFound',
    'existingSkipped',
    'wouldCreate',
    'created',
  ];
  if (!stats || typeof stats !== 'object') {
    throw new CheckpointError('Checkpoint stats object is missing');
  }
  for (const k of statKeys) {
    const v = stats[k];
    if (typeof v !== 'number' || !Number.isSafeInteger(v) || v < 0) {
      throw new CheckpointError(`Checkpoint stats.${k} must be a non-negative integer`);
    }
  }
  return raw;
}

export class FileCheckpointStore {
  constructor(filePath) {
    this.filePath = filePath;
    this.lockPath = `${filePath}.lock`;
    this._lockHandle = null;
  }

  async acquireLock() {
    await fs.mkdir(path.dirname(this.filePath), { recursive: true });
    try {
      this._lockHandle = await fs.open(this.lockPath, 'wx');
      await this._lockHandle.writeFile(
        JSON.stringify({ pid: process.pid, startedAt: new Date().toISOString() }),
        'utf8',
      );
    } catch (err) {
      if (err && err.code === 'EEXIST') {
        throw new CheckpointError(
          `Checkpoint lock already exists at ${this.lockPath}. Ensure no other migration process is running before removing it manually.`,
        );
      }
      throw err;
    }
  }

  async releaseLock() {
    if (!this._lockHandle) return;
    const handle = this._lockHandle;
    this._lockHandle = null;
    try {
      await handle.close();
    } finally {
      await fs.rm(this.lockPath, { force: true });
    }
  }

  async load(expected) {
    try {
      const text = await fs.readFile(this.filePath, 'utf8');
      const parsed = JSON.parse(text);
      return validateCheckpoint(parsed, expected);
    } catch (err) {
      if (err && err.code === 'ENOENT') {
        return createInitialCheckpoint(expected);
      }
      if (err instanceof CheckpointError) throw err;
      throw new CheckpointError(`Failed to read checkpoint ${this.filePath}: ${err.message}`);
    }
  }

  async save(state) {
    await fs.mkdir(path.dirname(this.filePath), { recursive: true });
    const tmpPath = `${this.filePath}.tmp.${process.pid}.${Date.now()}`;
    await fs.writeFile(tmpPath, `${JSON.stringify(state, null, 2)}\n`, 'utf8');
    await fs.rename(tmpPath, this.filePath);
  }
}

// ---------------------------------------------------------------- Firestore encoding/decoding

export function decodeFsValue(v) {
  if (!v || typeof v !== 'object') return undefined;
  if ('nullValue' in v) return null;
  if ('booleanValue' in v) return Boolean(v.booleanValue);
  if ('integerValue' in v) return Number(v.integerValue);
  if ('doubleValue' in v) return Number(v.doubleValue);
  if ('timestampValue' in v) return { __timestamp: String(v.timestampValue) };
  if ('stringValue' in v) return String(v.stringValue);
  if ('arrayValue' in v) return (v.arrayValue?.values ?? []).map(decodeFsValue);
  if ('mapValue' in v) return decodeFsFields(v.mapValue?.fields ?? {});
  return undefined;
}

export function decodeFsFields(fields = {}) {
  const out = {};
  for (const [k, v] of Object.entries(fields)) {
    out[k] = decodeFsValue(v);
  }
  return out;
}

export function encodeLedgerFields(entry) {
  return {
    order_id: { stringValue: entry.order_id },
    attempt: { integerValue: String(entry.attempt) },
    order_code: { stringValue: entry.order_code },
    address: { stringValue: entry.address },
    reason: { stringValue: entry.reason },
    call_attempts: { integerValue: String(entry.call_attempts) },
    total: { integerValue: String(entry.total) },
    payment_method: { stringValue: entry.payment_method },
    at: { timestampValue: entry.at },
  };
}

function isValidIsoTimestamp(s) {
  return typeof s === 'string' && s.length > 0 && !Number.isNaN(Date.parse(s));
}

/**
 * Extracts all expected `failed_deliveries` ledger candidates from an order doc.
 * Uses historical `failed_attempts[i].by.id` as owner (never `delivery.shipper.id`).
 * Throws `MalformedOrderDataError` on invalid historical fields instead of silently skipping.
 */
export function extractLedgerCandidates(orderDoc, root) {
  const ordersPrefix = `${root}/orders/`;
  if (!orderDoc?.name || !orderDoc.name.startsWith(ordersPrefix)) {
    throw new MalformedOrderDataError('Order document name has unexpected prefix');
  }
  const orderId = orderDoc.name.slice(ordersPrefix.length);
  if (!DOC_ID_RE.test(orderId)) {
    throw new MalformedOrderDataError(`Invalid order document ID: ${orderId}`);
  }

  const data = decodeFsFields(orderDoc.fields ?? {});
  const rawAttempts = data.failed_attempts;
  if (rawAttempts === undefined || rawAttempts === null) return [];
  if (!Array.isArray(rawAttempts)) {
    throw new MalformedOrderDataError(`Order ${orderId}: failed_attempts is not an array`);
  }
  if (rawAttempts.length === 0) return [];

  const orderCode = data.order_code === undefined || data.order_code === null ? '' : data.order_code;
  if (typeof orderCode !== 'string') {
    throw new MalformedOrderDataError(`Order ${orderId}: order_code must be a string`);
  }

  const delivery = data.delivery && typeof data.delivery === 'object' ? data.delivery : {};
  const address =
    delivery.address_text === undefined || delivery.address_text === null ? '' : delivery.address_text;
  if (typeof address !== 'string') {
    throw new MalformedOrderDataError(`Order ${orderId}: delivery.address_text must be a string`);
  }

  let total = 0;
  if (data.total !== undefined && data.total !== null) {
    if (typeof data.total !== 'number' || !Number.isFinite(data.total)) {
      throw new MalformedOrderDataError(`Order ${orderId}: total must be a finite number`);
    }
    total = Math.round(data.total);
  }

  const paymentMethod =
    data.payment_method === undefined || data.payment_method === null ? '' : data.payment_method;
  if (typeof paymentMethod !== 'string') {
    throw new MalformedOrderDataError(`Order ${orderId}: payment_method must be a string`);
  }

  const candidates = [];
  for (let i = 0; i < rawAttempts.length; i++) {
    const f = rawAttempts[i];
    if (!f || typeof f !== 'object' || Array.isArray(f)) {
      throw new MalformedOrderDataError(`Order ${orderId} attempt ${i}: entry is not an object`);
    }
    const ownerId = f.by && typeof f.by === 'object' ? f.by.id : undefined;
    if (typeof ownerId !== 'string' || !DOC_ID_RE.test(ownerId)) {
      throw new MalformedOrderDataError(`Order ${orderId} attempt ${i}: missing or invalid by.id`);
    }
    const atIso = f.at && typeof f.at === 'object' ? f.at.__timestamp : undefined;
    if (!isValidIsoTimestamp(atIso)) {
      throw new MalformedOrderDataError(`Order ${orderId} attempt ${i}: missing or invalid at timestamp`);
    }
    if (typeof f.reason !== 'string' || f.reason.trim().length === 0) {
      throw new MalformedOrderDataError(`Order ${orderId} attempt ${i}: missing or invalid reason`);
    }
    let callAttempts = 0;
    if (f.call_attempts !== undefined && f.call_attempts !== null) {
      if (
        typeof f.call_attempts !== 'number' ||
        !Number.isSafeInteger(f.call_attempts) ||
        f.call_attempts < 0
      ) {
        throw new MalformedOrderDataError(
          `Order ${orderId} attempt ${i}: call_attempts must be a non-negative integer`,
        );
      }
      callAttempts = f.call_attempts;
    }

    const docName = `${root}/shipper_status/${ownerId}/failed_deliveries/${orderId}_${i}`;
    candidates.push({
      docName,
      fields: encodeLedgerFields({
        order_id: orderId,
        attempt: i,
        order_code: orderCode,
        address,
        reason: f.reason,
        call_attempts: callAttempts,
        total,
        payment_method: paymentMethod,
        at: atIso,
      }),
    });
  }
  return candidates;
}

export function chunkArray(items, chunkSize) {
  const chunks = [];
  for (let i = 0; i < items.length; i += chunkSize) {
    chunks.push(items.slice(i, i + chunkSize));
  }
  return chunks;
}

// ---------------------------------------------------------------- Firestore REST adapter

export function createFirestoreRestAdapter({
  projectId,
  databaseId = DEFAULT_DATABASE,
  accessToken,
  fetchImpl = globalThis.fetch,
}) {
  if (!accessToken || typeof accessToken !== 'string' || !accessToken.trim()) {
    throw new AuthError(
      'Missing FIRESTORE_MIGRATION_ACCESS_TOKEN environment variable (Google OAuth2 bearer token with Firestore IAM permissions).',
    );
  }
  const root = documentRoot(projectId, databaseId);
  const baseUrl = `https://firestore.googleapis.com/v1/${root}`;
  const token = accessToken.trim();

  async function postJson(endpoint, body, { detectCollision = false } = {}) {
    const res = await fetchImpl(endpoint, {
      method: 'POST',
      headers: {
        authorization: `Bearer ${token}`,
        'content-type': 'application/json',
      },
      body: JSON.stringify(body),
    });

    if (res.status === 401 || res.status === 403) {
      throw new AuthError(
        `Firestore authentication/authorization failed (HTTP ${res.status}). Check IAM permissions or refresh FIRESTORE_MIGRATION_ACCESS_TOKEN.`,
      );
    }

    if (!res.ok) {
      let statusCode = '';
      try {
        const parsed = await res.json();
        statusCode = String(parsed?.error?.status ?? '');
      } catch {
        // Ignore unparseable body; never log raw error payloads.
      }
      if (
        detectCollision &&
        (res.status === 409 ||
          statusCode === 'ALREADY_EXISTS' ||
          statusCode === 'FAILED_PRECONDITION')
      ) {
        throw new CreateCollisionError(
          `Create precondition conflict (HTTP ${res.status}${statusCode ? ` ${statusCode}` : ''})`,
        );
      }
      throw new Error(
        `Firestore REST request failed (HTTP ${res.status}${statusCode ? ` ${statusCode}` : ''})`,
      );
    }

    return res.json();
  }

  return {
    root,
    async queryOrdersPage({ pageSize, cursor }) {
      const structuredQuery = {
        from: [{ collectionId: 'orders' }],
        where: {
          fieldFilter: {
            field: { fieldPath: 'channel' },
            op: 'EQUAL',
            value: { stringValue: 'online' },
          },
        },
        orderBy: [{ field: { fieldPath: '__name__' }, direction: 'ASCENDING' }],
        select: {
          fields: [
            { fieldPath: 'order_code' },
            { fieldPath: 'failed_attempts' },
            { fieldPath: 'delivery.address_text' },
            { fieldPath: 'total' },
            { fieldPath: 'payment_method' },
          ],
        },
        limit: pageSize,
      };
      if (cursor) {
        structuredQuery.startAt = {
          values: [{ referenceValue: cursor }],
          before: false,
        };
      }
      const rows = await postJson(`${baseUrl}:runQuery`, { structuredQuery });
      if (!Array.isArray(rows)) {
        throw new Error('Unexpected Firestore runQuery response shape');
      }
      return rows.filter((r) => r && r.document).map((r) => r.document);
    },

    async batchGet(docNames) {
      const existing = new Set();
      for (const chunk of chunkArray(docNames, BATCH_GET_CHUNK_SIZE)) {
        const rows = await postJson(`${baseUrl}:batchGet`, { documents: chunk });
        if (!Array.isArray(rows)) {
          throw new Error('Unexpected Firestore batchGet response shape');
        }
        const accounted = new Set();
        for (const row of rows) {
          if (row?.found?.name) {
            existing.add(row.found.name);
            accounted.add(row.found.name);
          } else if (typeof row?.missing === 'string') {
            accounted.add(row.missing);
          }
        }
        for (const requested of chunk) {
          if (!accounted.has(requested)) {
            throw new Error('Incomplete Firestore batchGet response: requested document omitted');
          }
        }
      }
      return existing;
    },

    async commitCreates(entries) {
      const writes = entries.map((e) => ({
        update: { name: e.docName, fields: e.fields },
        currentDocument: { exists: false },
      }));
      await postJson(`${baseUrl}:commit`, { writes }, { detectCollision: true });
    },
  };
}

// ---------------------------------------------------------------- Migration engine

async function commitMissingWithRetry(adapter, missingEntries) {
  let created = 0;
  let extraExisting = 0;

  for (const chunk of chunkArray(missingEntries, COMMIT_CHUNK_SIZE)) {
    let pending = chunk;
    let retries = 0;
    while (pending.length > 0) {
      try {
        await adapter.commitCreates(pending);
        created += pending.length;
        break;
      } catch (err) {
        if (!(err instanceof CreateCollisionError) || retries >= MAX_COLLISION_RETRIES) {
          throw err;
        }
        retries++;
        const nowExisting = await adapter.batchGet(pending.map((e) => e.docName));
        const stillMissing = pending.filter((e) => !nowExisting.has(e.docName));
        extraExisting += pending.length - stillMissing.length;
        pending = stillMissing;
      }
    }
  }

  return { created, extraExisting };
}

export async function runMigration({ config, adapter, checkpointStore }) {
  const expected = {
    projectId: config.projectId,
    databaseId: config.databaseId,
    mode: config.mode,
  };

  if (checkpointStore.acquireLock) {
    await checkpointStore.acquireLock();
  }

  try {
    const state = await checkpointStore.load(expected);
    if (state.completed) {
      return {
        skippedCompleted: true,
        pagesThisRun: 0,
        state,
      };
    }

    let pagesThisRun = 0;
    while (!state.completed && pagesThisRun < config.maxPages) {
      const docs = await adapter.queryOrdersPage({
        pageSize: config.pageSize,
        cursor: state.cursor,
      });

      if (docs.length === 0) {
        state.completed = true;
        state.updatedAt = new Date().toISOString();
        await checkpointStore.save(state);
        break;
      }

      const candidates = [];
      for (const doc of docs) {
        candidates.push(...extractLedgerCandidates(doc, adapter.root));
      }

      const existing =
        candidates.length > 0
          ? await adapter.batchGet(candidates.map((c) => c.docName))
          : new Set();
      const missing = candidates.filter((c) => !existing.has(c.docName));

      let createdThisPage = 0;
      let existingThisPage = existing.size;
      let wouldCreateThisPage = 0;

      if (config.apply) {
        if (missing.length > 0) {
          const res = await commitMissingWithRetry(adapter, missing);
          createdThisPage = res.created;
          existingThisPage += res.extraExisting;
        }
      } else {
        wouldCreateThisPage = missing.length;
      }

      state.cursor = docs[docs.length - 1].name;
      state.completed = docs.length < config.pageSize;
      state.stats.pagesProcessed += 1;
      state.stats.ordersScanned += docs.length;
      state.stats.candidatesFound += candidates.length;
      state.stats.existingSkipped += existingThisPage;
      state.stats.wouldCreate += wouldCreateThisPage;
      state.stats.created += createdThisPage;
      state.updatedAt = new Date().toISOString();

      await checkpointStore.save(state);
      pagesThisRun += 1;
    }

    return {
      skippedCompleted: false,
      pagesThisRun,
      state,
    };
  } finally {
    if (checkpointStore.releaseLock) {
      await checkpointStore.releaseLock();
    }
  }
}

// ---------------------------------------------------------------- Direct CLI entry

export async function runCli(argv = process.argv.slice(2), env = process.env) {
  const config = parseCliArgs(argv);
  if (config.help) {
    process.stdout.write(`${usageText()}\n`);
    return 0;
  }

  const checkpointStore = new FileCheckpointStore(config.checkpointPath);
  // Validate checkpoint identity/schema before validating network/auth side effects if file exists,
  // and require explicit token before any network request.
  const adapter = createFirestoreRestAdapter({
    projectId: config.projectId,
    databaseId: config.databaseId,
    accessToken: env.FIRESTORE_MIGRATION_ACCESS_TOKEN,
  });

  const result = await runMigration({ config, adapter, checkpointStore });
  const summary = {
    mode: config.mode,
    projectId: config.projectId,
    databaseId: config.databaseId,
    checkpointPath: config.checkpointPath,
    skippedCompleted: result.skippedCompleted,
    pagesThisRun: result.pagesThisRun,
    completed: result.state.completed,
    stats: result.state.stats,
  };
  process.stdout.write(`${JSON.stringify(summary, null, 2)}\n`);
  if (!result.state.completed) {
    process.stdout.write('Checkpoint saved. Re-run the same command to resume.\n');
  }
  return 0;
}

function isDirectRun(metaUrl, argv1) {
  if (!argv1) return false;
  return path.resolve(fileURLToPath(metaUrl)) === path.resolve(argv1);
}

if (isDirectRun(import.meta.url, process.argv[1])) {
  runCli().then(
    (code) => {
      process.exitCode = code;
    },
    (err) => {
      process.stderr.write(`Error: ${err?.message ?? String(err)}\n`);
      process.exitCode = 1;
    },
  );
}
