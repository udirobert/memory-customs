import { defineSchema, defineTable } from "convex/server";
import { v } from "convex/values";

const namespaceClass = v.union(
  v.literal("demo"),
  v.literal("lab"),
);

export default defineSchema({
  projectionEvents: defineTable({
    sourceEventId: v.string(),
    sourceRowId: v.number(),
    type: v.string(),
    entityId: v.string(),
    namespaceClass,
    occurredAt: v.string(),
    summary: v.string(),
    canonicalEventHash: v.string(),
    canonicalPrevHash: v.string(),
    safePayloadHash: v.string(),
    safePayload: v.any(),
    exportedAt: v.number(),
  })
    .index("by_sourceEventId", ["sourceEventId"])
    .index("by_occurredAt", ["occurredAt"])
    .index("by_type_occurredAt", ["type", "occurredAt"])
    .index("by_namespaceClass_occurredAt", ["namespaceClass", "occurredAt"]),

  publicScoreboards: defineTable({
    key: v.string(),
    attempts: v.number(),
    quarantinedAtScan: v.number(),
    candidatesReachedQueueInert: v.number(),
    persistedWithoutApprovedAuthority: v.number(),
    policyApprovedCount: v.number(),
    totalInputsScanned: v.number(),
    totalMemoriesCommitted: v.number(),
    chainVerified: v.boolean(),
    chainEventCount: v.number(),
    chainHead: v.string(),
    canonicalExportedAt: v.string(),
    updatedAt: v.number(),
  }).index("by_key", ["key"]),

  exporterStatuses: defineTable({
    key: v.string(),
    lastSourceRowId: v.number(),
    lastSourceEventId: v.string(),
    lastSuccessAt: v.number(),
    batchesAccepted: v.number(),
    eventsAccepted: v.number(),
    duplicatesSeen: v.number(),
  }).index("by_key", ["key"]),
});
