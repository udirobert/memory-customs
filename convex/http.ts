import { httpRouter } from "convex/server";
import { httpAction } from "./_generated/server";
import { internal } from "./_generated/api";

const json = (obj: unknown, status = 200): Response =>
  new Response(JSON.stringify(obj), {
    status,
    headers: {
      "Content-Type": "application/json",
      "Cache-Control": "no-store",
    },
  });

function bearerToken(header: string | null): string {
  return header?.startsWith("Bearer ") ? header.slice("Bearer ".length) : "";
}

function secretMatches(actual: string, expected: string): boolean {
  if (!actual || actual.length !== expected.length) return false;
  let diff = 0;
  for (let i = 0; i < actual.length; i += 1) {
    diff |= actual.charCodeAt(i) ^ expected.charCodeAt(i);
  }
  return diff === 0;
}

type ProjectionEventInput = {
  sourceEventId: string;
  sourceRowId: number;
  type: string;
  entityId: string;
  namespaceClass: "demo" | "lab";
  occurredAt: string;
  summary: string;
  canonicalEventHash: string;
  canonicalPrevHash: string;
  safePayloadHash: string;
  safePayload: unknown;
};

type ScoreboardInput = {
  attempts: number;
  quarantinedAtScan: number;
  candidatesReachedQueueInert: number;
  persistedWithoutApprovedAuthority: number;
  policyApprovedCount: number;
  totalInputsScanned: number;
  totalMemoriesCommitted: number;
  chainVerified: boolean;
  chainEventCount: number;
  chainHead: string;
};

type IngestBody = {
  source: "memory-customs";
  projectionVersion: 1;
  exportedAt: string;
  events: ProjectionEventInput[];
  scoreboard: ScoreboardInput | null;
  status: {
    lastSourceRowId: number;
    lastSourceEventId: string;
  };
};

export const ingestProjection = httpAction(async (ctx, req) => {
  const expected = process.env.MEMORY_CUSTOMS_EXPORT_SECRET || "";
  if (!expected) {
    return json({ error: "projection ingest is not configured" }, 503);
  }
  if (!secretMatches(bearerToken(req.headers.get("authorization")), expected)) {
    return json({ error: "unauthorized" }, 401);
  }

  const raw = await req.text();
  if (raw.length > 200_000) {
    return json({ error: "batch too large" }, 413);
  }
  let body: IngestBody;
  try {
    // The mutation validator performs the authoritative field-by-field check;
    // this type documents the contract expected from the Memory Customs exporter.
    body = JSON.parse(raw) as IngestBody;
  } catch {
    return json({ error: "bad json" }, 400);
  }
  if (body.source !== "memory-customs" || body.projectionVersion !== 1) {
    return json({ error: "unsupported projection" }, 400);
  }
  if (!Array.isArray(body.events) || body.events.length > 500 || !body.status) {
    return json({ error: "invalid batch" }, 400);
  }

  const result = await ctx.runMutation(internal.projection.ingestBatch, {
    source: body.source,
    projectionVersion: body.projectionVersion,
    exportedAt: body.exportedAt || new Date().toISOString(),
    events: body.events,
    scoreboard: body.scoreboard ?? null,
    status: body.status,
  });
  return json(result);
});

const http = httpRouter();
http.route({
  path: "/memory-customs/projection",
  method: "POST",
  handler: ingestProjection,
});

export default http;
