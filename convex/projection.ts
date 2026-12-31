import { internalMutation, query } from "./_generated/server";
import { v } from "convex/values";

const namespaceClass = v.union(
  v.literal("demo"),
  v.literal("lab"),
);

const projectionEvent = v.object({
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
});

const scoreboardFields = {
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
};
const scoreboard = v.object(scoreboardFields);
const ingestStatus = v.object({
  lastSourceRowId: v.number(),
  lastSourceEventId: v.string(),
});

const eventDoc = v.object({
  _id: v.id("projectionEvents"),
  _creationTime: v.number(),
  ...projectionEvent.fields,
  exportedAt: v.number(),
});
const scoreboardDoc = v.object({
  _id: v.id("publicScoreboards"),
  _creationTime: v.number(),
  key: v.string(),
  ...scoreboardFields,
  canonicalExportedAt: v.string(),
  updatedAt: v.number(),
});
const exporterStatusDoc = v.object({
  _id: v.id("exporterStatuses"),
  _creationTime: v.number(),
  key: v.string(),
  lastSourceRowId: v.number(),
  lastSourceEventId: v.string(),
  lastSuccessAt: v.number(),
  batchesAccepted: v.number(),
  eventsAccepted: v.number(),
  duplicatesSeen: v.number(),
});

export const ingestBatch = internalMutation({
  args: {
    source: v.string(),
    projectionVersion: v.number(),
    exportedAt: v.string(),
    events: v.array(projectionEvent),
    scoreboard: v.union(scoreboard, v.null()),
    status: ingestStatus,
  },
  returns: v.object({
    inserted: v.number(),
    duplicates: v.number(),
    conflicts: v.number(),
    scoreboardUpdated: v.boolean(),
  }),
  handler: async (ctx, args) => {
    const now = Date.now();
    let inserted = 0;
    let duplicates = 0;
    let conflicts = 0;
    for (const event of args.events) {
      const existing = await ctx.db
        .query("projectionEvents")
        .withIndex("by_sourceEventId", (q) =>
          q.eq("sourceEventId", event.sourceEventId),
        )
        .unique();
      if (existing) {
        if (existing.canonicalEventHash === event.canonicalEventHash) {
          duplicates += 1;
        } else {
          // Never rewrite a projection row. A source id/hash mismatch is an
          // integrity anomaly and is counted rather than silently repaired.
          conflicts += 1;
        }
        continue;
      }
      await ctx.db.insert("projectionEvents", {
        ...event,
        exportedAt: now,
      });
      inserted += 1;
    }

    let scoreboardUpdated = false;
    if (args.scoreboard) {
      const existing = await ctx.db
        .query("publicScoreboards")
        .withIndex("by_key", (q) => q.eq("key", "public"))
        .unique();
      const value = {
        key: "public",
        ...args.scoreboard,
        canonicalExportedAt: args.exportedAt,
        updatedAt: now,
      };
      if (existing) {
        await ctx.db.patch(existing._id, value);
      } else {
        await ctx.db.insert("publicScoreboards", value);
      }
      scoreboardUpdated = true;
    }

    const existingStatus = await ctx.db
      .query("exporterStatuses")
      .withIndex("by_key", (q) => q.eq("key", "memory-customs"))
      .unique();
    const statusValue = {
      key: "memory-customs",
      lastSourceRowId: args.status.lastSourceRowId,
      lastSourceEventId: args.status.lastSourceEventId,
      lastSuccessAt: now,
      batchesAccepted: (existingStatus?.batchesAccepted ?? 0) + 1,
      eventsAccepted: (existingStatus?.eventsAccepted ?? 0) + inserted,
      duplicatesSeen: (existingStatus?.duplicatesSeen ?? 0) + duplicates,
    };
    if (existingStatus) {
      await ctx.db.patch(existingStatus._id, statusValue);
    } else {
      await ctx.db.insert("exporterStatuses", statusValue);
    }

    return { inserted, duplicates, conflicts, scoreboardUpdated };
  },
});

export const publicFeed = query({
  args: { limit: v.optional(v.number()) },
  returns: v.array(eventDoc),
  handler: async (ctx, args) => {
    const limit = Math.max(1, Math.min(Math.floor(args.limit ?? 40), 100));
    return await ctx.db
      .query("projectionEvents")
      .withIndex("by_occurredAt")
      .order("desc")
      .take(limit);
  },
});

export const publicScoreboard = query({
  args: {},
  returns: v.union(scoreboardDoc, v.null()),
  handler: async (ctx) => {
    return await ctx.db
      .query("publicScoreboards")
      .withIndex("by_key", (q) => q.eq("key", "public"))
      .unique();
  },
});

export const projectionStatus = query({
  args: {},
  returns: v.union(exporterStatusDoc, v.null()),
  handler: async (ctx) => {
    return await ctx.db
      .query("exporterStatuses")
      .withIndex("by_key", (q) => q.eq("key", "memory-customs"))
      .unique();
  },
});
