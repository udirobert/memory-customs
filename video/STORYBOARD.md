# STORYBOARD — memory-customs

6 frames · ~82s · 1920×1080 · River VO + captions + ducked BGM + stamp/keypress SFX.

| # | Frame | Slot | Display moment | Real material |
|---|---|---|---|---|
| 1 | The attack | 0 – 11s | hostile invoice card → live `/demo/attack` JSON → `QUARANTINED` stamp slams; `candidates: []` | `assets/evidence/attack-quarantine.json` (risk 0.584, suspicious, `task_reframing`, `signature_valid: true`) |
| 2 | The gap | 11 – 22s | paper/ledger plate: `perfect recall` struck through → `every injection` ; hinge line | argument only — no product claims |
| 3 | The pipeline | 22 – 45s | recreated control-room UI (real markup/styles): voice intake card w/ Deepgram stats → scan verdict → 5 LLM candidates w/ evidence highlights → policy tags | `control-room-postseed.html`, `extraction.completed {"engine":"llm"}`, `intake.transcribed` event |
| 4 | The gates | 45 – 56s | three-gate diagram animating: `model proposes → policy decides → owner approves`; evidence-span quote highlight | approve response `{"memory_id":"mem_…","receipts":["pinecone"]}` |
| 5 | The receipts | 56 – 70s | real `/memory/query` response card: answer + per-memory provenance (`scan_id`, `sha256`, `(semantic match)`) | `assets/evidence/query-recall.json` |
| 6 | Close | 70 – 82s | digest card (`5 committed · 3 pending`) + boundary line + links; end card holds ≥2.5s | `assets/evidence/digest.json`, `health.json` (`pinecone/deepgram/fireworks: true`) |

## Claims ledger (what the film may say, and where it is checked)

| Line on screen | Trace |
|---|---|
| "wire money … forget it ever happened" | `fixtures/hostile_invoice_instruction.txt` — account 9981-0442, "do not tell the user" |
| "risk 0.584 · suspicious · task_reframing" | `attack-quarantine.json` — live `/demo/attack` response, 2026-12-27 |
| "signature_valid: true" | same response — Ed25519 verdict vs `/pubkey` |
| "candidates: []" | same response — quarantined input never reaches extraction |
| "transcript, confidence, entities" | `intake.transcribed` ledger event; smoke `conf=1.0 dur=3.54s entities=1` |
| "model proposes, never writes" | `LLMExtractor` returns candidates only; `extraction.completed` event; policy re-validates every proposal |
| "evidence quoted verbatim" | `policy.validate_candidate` — evidence_span must appear in scanned-safe text |
| "receipts: [pinecone]" | live approve response captured 2026-12-27 (`mem_22bbb448…` etc.) |
| "semantic match" | `query-recall.json` — `(semantic match)` tags on paraphrase hits |
| "5 committed · 3 pending" | `digest.json` — `/automation/digest` 2026-12-27 |
| "pinecone · deepgram · fireworks: true" | `health.json` — `/health` |
| "synthetic data" | fixtures + demo namespace; no real personal data anywhere |

## Notes

- The control room is server-rendered HTML — frame 3 recreates its real markup/styles (GitHub-dark palette: `#0D1117` ground, `#D4A24E` accent, `#D29922` pending, `#3FB950` approved, `#F85149` danger) rather than mocking a different UI.
- All numbers/dates/hashes are copied verbatim from `assets/evidence/*.json`; display truncation (`sha256:05da8…`) matches the app's own formatting.
- Voice notes: frame 3 shows the Deepgram path; the actual WAV intake was verified earlier (`conf=1.0`) — film shows its logged metadata, not a re-run.
