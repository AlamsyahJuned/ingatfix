# Architecture — IngatFix

```
User / technician ──► Web UI / API (app.py, stdlib http.server)
                          │  open_ticket: recall -> recommend
                          │  guard_fix:   dead-end check
                          │  resolve:     store outcome -> promote -> artifact
                          ▼
                    IngatFix core (app.py)
                          │  one interface, two backends
              ┌───────────┴────────────┐
              ▼                        ▼
   MekoMCPBackend (live)     LocalDemoBackend (offline, labelled)
   MCP JSON-RPC tools/call   JSON file mirroring the same operations
   https://mcp.mekodata.ai/mcp
   Bearer API key, datapack_id on every call
              │
              ▼
   Meko datapack (YugabyteDB: SQL + vector + full-text)
   memory · knowledge · conversations/traces · artifacts
```

## Design decisions

- **Recall before reasoning.** The ticket trace (`conversation_create`) is
  created first because live Meko requires `conversation_id` on
  `context_search` and nearly every other tool; recall then nests under it. `match_quality` (high/mid/low) and `agent_hint` are shown
  to the technician, so weak recall is visible, never silently guessed over.
- **Typed memories, not chat logs.** Outcomes are stored with
  `kind=verified_fix|dead_end` plus device/user/symptom metadata. That typing
  is what makes the dead-end guard and the promotion rule enforceable.
- **Promotion is the team boundary.** A fix stays private memory until it is
  verified, then `memory_promote` moves it to shared knowledge. One agent's
  learning becomes every agent's advantage — the hackathon's core premise.
- **Traces over transcripts.** Each ticket conversation stores the plan
  (`context_search recall -> dead-end guard -> recommend`) with the turns, so
  an auditor can replay the decision, not just read the chat.
- **Measured savings.** Recalled characters are counted per ticket and logged
  via `track_token_usage` (`{"recorded": true}` live), and Meko's own
  `token_savings` from `context_search` is surfaced as returned.
- **Knowledge supplement.** Live, `context_search` returned an empty
  knowledge bucket for a promoted fix its distance cutoff hid, while
  `knowledgebase_search` found it at rerank 0.9997. An empty bucket is
  supplemented with a direct knowledge search.
- **Zero-dependency, zero-cost.** Python stdlib only. No paid model is
  required: the recommendation logic is deterministic over recalled context,
  and any MCP client (Claude, Cursor, Codex) can sit on the same datapack.
- **Honest fallback.** No key = local demo backend, labelled in UI, API and
  README. The interface is identical, so going live is two env vars.

## Failure handling

- Meko tool errors and JSON-RPC errors raise with the server's message;
  nothing is swallowed. Free-tier quota errors (`free_tier_limit_reached`)
  surface the same way, naming the meter.
- Conversation creation is deduped by `session_id`; message writes are seeded,
  so retries do not double-store a turn.
- `memory_add` has no server-side dedup (per docs), so IngatFix stores each
  outcome once, at resolve time only.
