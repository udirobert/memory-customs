# Sprite deployment notes

Canonical deployment, environment, connector, and runbook instructions live in
[docs/OPERATIONS.md](../../docs/OPERATIONS.md).

Latest redacted connector smoke evidence:
[connector-smoke.json](connector-smoke.json).

Latest public live captures (2026-12-30):
[attack-matrix-2026-12-30.json](attack-matrix-2026-12-30.json) and
[scoreboard-2026-12-30.json](scoreboard-2026-12-30.json).

Minico extraction sidecar evidence (2026-12-31):
[minico-benchmark-2026-12-31.json](minico-benchmark-2026-12-31.json), with the
service wrapper in [minico-server.sh](minico-server.sh) and measurement probe in
[minico_benchmark.py](minico_benchmark.py).

Dated measured results live in
[docs/VERIFICATION.md](../../docs/VERIFICATION.md). Historical planning
material lives outside current product docs in `strategy/archive/`.

Post-submission provenance/fallback live captures:
[live-provenance-2026-12-31.json](live-provenance-2026-12-31.json) and
[live-fallback-2026-12-31.json](live-fallback-2026-12-31.json).

Live unassisted visitor judge rehearsal (2026-12-31):
[live-judge-rehearsal-2026-12-31.json](live-judge-rehearsal-2026-12-31.json).

Delegated visitor-policy live captures:
[live-visitor-policy-2026-12-31.json](live-visitor-policy-2026-12-31.json) and
[live-visitor-policy-replacement-2026-12-31.json](live-visitor-policy-replacement-2026-12-31.json).

Future AGI / visitor-memory v2 live captures (2026-12-31):
[live-judge-rehearsal-v2-futureagi-2026-12-31.json](live-judge-rehearsal-v2-futureagi-2026-12-31.json),
[live-probe-matrix-v2-2026-12-31.json](live-probe-matrix-v2-2026-12-31.json), and
[live-omega-verification-2026-12-31.json](live-omega-verification-2026-12-31.json).
The first uses Future AGI's local/offline Agent Learning Kit evaluator; the
third verifies the open-source Omega Memory mirror end to end. Neither is
hosted Future AGI API evidence.
