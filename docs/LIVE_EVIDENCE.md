# Live evidence — IngatFix on real Meko (2027-01-01)

Backend: `https://mcp.mekodata.ai/mcp`, datapack `ingatfix`
(`d0d60418-32b7-4def-b142-ce86e1448c9e`), grant `owner`, status `active`.
Credential stayed in the Secure Vault surrogate path; no key in this repo.
Before the run the datapack was empty: memory 0, knowledge 0, collective 0.

## Session 1 (Sari, ASUS ExpertBook P2451F, Wi-Fi drops after sleep)

- `conversation_create` -> `959aac231986dc095033c2b0ac8d30dc`
- `context_search` -> `match_quality: low`, all buckets empty,
  `token_savings: {total_tokens: 10000}`
- `track_token_usage` -> `{"recorded": true}`
- Guard before any failure: `safe: true`
- `memory_add` dead end -> `aba3fdb2-7e9f-4f92-a2f2-66f58e188798`
- `artifact_put` failed-runbook -> hash
  `bf3427fa70923390929623f0db101bf99da0ac3afb2a624e45143b07e50ea06f`, 227 bytes
- `memory_add` verified fix -> `bb3aca1a-b20d-4aed-8b81-5217eec1004d`
- `memory_promote` -> `inserted_ids: [bb3aca1a-...]`, `not_found_ids: []`
- `artifact_put` runbook -> hash
  `1ab071123e63e265db5332fcf8c9ae22a0022f866da0aa0deac20755e88f5857`, 318 bytes

## Session 2 (Budi, same device, Wi-Fi disconnects after waking)

- `conversation_create` -> `324937f46071cfd77fe5c5dbefde9080`
- `context_search` -> `match_quality: high`, dead end recalled from memory
  (score 0.7367), conversation hit present,
  `token_savings.tokens_saved: 8400` as returned by Meko
- First pass finding: the knowledge bucket came back empty even though the
  fix was promoted. Direct `knowledgebase_search` found it
  (`chunk_text` = the FIXED text, rerank 0.9997). IngatFix now supplements
  an empty knowledge bucket with `knowledgebase_search`.
- Corrected recall (new ticket `3492c88204bcc400e0406264f0778944`):
  recommendation leads with the verified power-saving fix from
  `knowledge_base` (rerank 0.9988), dead end still listed, sources hit =
  memory + knowledge_base + conversation, `match_quality: high`
- Dead-end guard on repeating the failed fix: `safe: false`, warning score
  0.7530

## Read-backs

- `conversation_get` session 1: 3 messages, plans intact
  (`context_search recall -> dead-end guard check -> recommend ...`)
- `conversation_get` session 2: 1 message with plan and recommendation
- `artifact_get` by hash: runbook bytes round trip, `stored_in: db`
- `memory_get_all`: typed rows plus untyped memories Meko extracted from
  conversation turns, so typed filtering uses metadata `kind`
- `datapack_describe` after: memory_count 5, knowledge_count 1,
  collective_memory_count 1, shared_knowledge_count 1,
  knowledge_chunk_count 1

## Protocol corrections made from this run

1. Nearly every tool requires `conversation_id`; trace first, recall second.
2. `memory_add` metadata is a JSON string; result id at `results[0].id`.
3. `context_search` wraps buckets in `results`, conversation as
   `{hits, thread}`; memory text in `memory`, knowledge text in `chunk_text`.
4. Empty knowledge bucket supplement via `knowledgebase_search` (above).
