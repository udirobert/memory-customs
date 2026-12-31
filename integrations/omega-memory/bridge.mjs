#!/usr/bin/env node
/**
 * Narrow Omega Memory bridge for Memory Customs.
 *
 * Input is one JSON command on stdin; output is one JSON object on stdout.
 * The bridge receives only approved canonical memory claims. It never receives
 * raw intake text, evidence spans, scan content, pending drafts, or credentials.
 */
import { FileMemoryStore, verifiablyDeleteMemory } from '@future-agi/omega-memory';

export const OMEGA_PACKAGE = '@future-agi/omega-memory';
export const OMEGA_PACKAGE_VERSION = '1.9.3';
export const ACTIVE_TAG = 'mc-active';
const INTEGRATION = 'memory-customs/omega-memory-v1';

async function readStdin() {
  let data = '';
  for await (const chunk of process.stdin) data += chunk;
  return JSON.parse(data || '{}');
}

function requireString(value, name) {
  if (typeof value !== 'string' || !value.trim()) throw new TypeError(`missing ${name}`);
  return value;
}

function cleanMetadata(metadata) {
  return metadata && typeof metadata === 'object' && !Array.isArray(metadata) ? metadata : {};
}

function canonicalId(record) {
  return cleanMetadata(record.metadata).canonicalMemoryId;
}

function omegaKind(kind) {
  return kind === 'preference' ? 'preference' : 'semantic';
}

function activeTags(kind) {
  return ['memory-customs', ACTIVE_TAG, `kind:${kind === 'preference' ? 'preference' : 'fact'}`];
}

async function ownerRecords(store, ownerId) {
  const rows = await store.list('user');
  return rows.filter((row) => row.ownerId === ownerId);
}

function findCanonical(rows, id) {
  return rows.find((row) => canonicalId(row) === id);
}

function metadataForMemory(memory) {
  const metadata = {
    integration: INTEGRATION,
    canonicalMemoryId: memory.canonicalMemoryId,
    canonicalNamespace: memory.namespace,
    approvedBy: memory.approvedBy,
    approvedAt: memory.approvedAt,
    originalKind: memory.kind,
  };
  if (memory.memorySlot) metadata.memorySlot = memory.memorySlot;
  if (memory.supersedesCanonicalId) metadata.supersedesCanonicalId = memory.supersedesCanonicalId;
  return metadata;
}

async function upsert(input) {
  const memory = input.memory || {};
  const ownerId = requireString(memory.namespace, 'memory.namespace');
  const canonicalMemoryId = requireString(memory.canonicalMemoryId, 'memory.canonicalMemoryId');
  const claim = requireString(memory.claim, 'memory.claim');
  const kind = requireString(memory.kind || 'fact', 'memory.kind');
  const store = new FileMemoryStore(requireString(input.filePath, 'filePath'));
  const rows = await ownerRecords(store, ownerId);

  const superseded = [];
  if (memory.supersedesCanonicalId) {
    const prior = findCanonical(rows, memory.supersedesCanonicalId);
    if (prior) {
      const priorMetadata = cleanMetadata(prior.metadata);
      const updatedPrior = await store.update(prior.id, {
        tags: (prior.tags || []).filter((tag) => tag !== ACTIVE_TAG),
        metadata: {
          ...priorMetadata,
          supersededBy: canonicalMemoryId,
          omegaSupersededAt: new Date().toISOString(),
        },
      });
      if (updatedPrior) superseded.push({ recordId: prior.id, canonicalMemoryId: canonicalId(prior) });
    }
  }

  const metadata = metadataForMemory(memory);
  const patch = {
    content: claim,
    kind: omegaKind(kind),
    tags: activeTags(kind),
    importance: 0.7,
    metadata,
  };
  const existing = findCanonical(rows, canonicalMemoryId);
  const record = existing
    ? await store.update(existing.id, patch)
    : await store.put({
        scope: 'user',
        ownerId,
        kind: patch.kind,
        content: patch.content,
        tags: patch.tags,
        importance: patch.importance,
        metadata,
      });
  if (!record) throw new Error('omega upsert failed');
  return {
    ok: true,
    operation: 'upsert',
    package: OMEGA_PACKAGE,
    packageVersion: OMEGA_PACKAGE_VERSION,
    recordId: record.id,
    canonicalMemoryId,
    updatedExisting: Boolean(existing),
    superseded,
  };
}

function chainCanonicalIds(rows, rootCanonicalId) {
  const chain = new Set([rootCanonicalId]);
  let changed = true;
  while (changed) {
    changed = false;
    for (const row of rows) {
      const id = canonicalId(row);
      const supersededBy = cleanMetadata(row.metadata).supersededBy;
      if (id && supersededBy && chain.has(supersededBy) && !chain.has(id)) {
        chain.add(id);
        changed = true;
      }
    }
  }
  return chain;
}

async function erase(input) {
  const ownerId = requireString(input.namespace, 'namespace');
  const rootCanonicalId = requireString(input.canonicalMemoryId, 'canonicalMemoryId');
  const store = new FileMemoryStore(requireString(input.filePath, 'filePath'));
  const rows = await ownerRecords(store, ownerId);
  const canonicalIds = chainCanonicalIds(rows, rootCanonicalId);
  const targets = rows.filter((row) => canonicalIds.has(canonicalId(row)));
  const receipts = [];
  for (const row of targets) {
    const receipt = await verifiablyDeleteMemory(store, row.id, {
      verifyAttempts: 1,
      verifyRetryDelayMs: 1,
      reason: input.reason || 'memory-customs forget propagation',
      requestedBy: 'memory-customs',
    });
    receipts.push({
      recordId: row.id,
      canonicalMemoryId: canonicalId(row),
      found: receipt.found,
      deleted: receipt.deleted,
      verified: receipt.verified,
      auditContentResidual: receipt.auditContentResidual,
      physicalResidual: receipt.physicalResidual,
      auditEntriesRedacted: receipt.auditEntriesRedacted,
    });
  }
  return {
    ok: true,
    operation: 'erase',
    package: OMEGA_PACKAGE,
    packageVersion: OMEGA_PACKAGE_VERSION,
    canonicalMemoryId: rootCanonicalId,
    targetCount: targets.length,
    deletedCount: receipts.filter((receipt) => receipt.deleted).length,
    verifiedCount: receipts.filter((receipt) => receipt.verified).length,
    allVerified: targets.length > 0 && receipts.every((receipt) => receipt.verified),
    receipts,
  };
}

async function search(input) {
  const ownerId = requireString(input.namespace, 'namespace');
  const text = requireString(input.text, 'text');
  const store = new FileMemoryStore(requireString(input.filePath, 'filePath'));
  const results = await store.search({
    text,
    scopes: ['user'],
    ownerId,
    tags: [ACTIVE_TAG],
    limit: Math.max(1, Math.min(Number(input.limit || 5), 20)),
  });
  return {
    ok: true,
    operation: 'search',
    package: OMEGA_PACKAGE,
    packageVersion: OMEGA_PACKAGE_VERSION,
    results: results.map((result) => ({
      recordId: result.record.id,
      canonicalMemoryId: canonicalId(result.record),
      content: result.record.content,
      score: result.score,
      memorySlot: cleanMetadata(result.record.metadata).memorySlot || null,
    })),
  };
}

async function status(input) {
  const ownerId = requireString(input.namespace, 'namespace');
  const store = new FileMemoryStore(requireString(input.filePath, 'filePath'));
  const rows = await ownerRecords(store, ownerId);
  return {
    ok: true,
    operation: 'status',
    package: OMEGA_PACKAGE,
    packageVersion: OMEGA_PACKAGE_VERSION,
    activeCount: rows.filter((row) => (row.tags || []).includes(ACTIVE_TAG)).length,
    inactiveCount: rows.filter((row) => !(row.tags || []).includes(ACTIVE_TAG)).length,
  };
}

async function main() {
  const input = await readStdin();
  if (input.command === 'upsert') return upsert(input);
  if (input.command === 'erase') return erase(input);
  if (input.command === 'search') return search(input);
  if (input.command === 'status') return status(input);
  throw new TypeError('unknown command');
}

try {
  const result = await main();
  process.stdout.write(`${JSON.stringify(result)}\n`);
} catch (error) {
  process.stdout.write(JSON.stringify({
    ok: false,
    error: error && error.name ? error.name : 'Error',
    code: error && typeof error.code === 'string' ? error.code : null,
    reason: error && typeof error.reason === 'string' ? error.reason : null,
  }) + '\n');
  process.exitCode = 1;
}
