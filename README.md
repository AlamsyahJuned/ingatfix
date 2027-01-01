# IngatFix — Never Solve It Twice

**ContextCon: Remember Everything** (Yugabyte / HackerEarth), theme 02 *Agentic support*.
Context layer: **Meko by YugabyteDB**. Prize pool $10,000. Deadline: 17 Jan 2027,
09:30 PT (18 Jan 2027, 00:30 WIB).

An IT helpdesk agent that stops forgetting. A stateless chatbot re-derives every
ticket from zero and happily repeats fixes that already failed. IngatFix recalls
first, guards against dead ends, traces every decision, and promotes verified
fixes so the whole team inherits them — all through one Meko datapack.

## The loop

1. **Recall first** — every ticket opens with one Meko `context_search` across
   memory + shared knowledge + past conversations, before any answer.
2. **Dead-end guard** — failed fixes are typed memories; proposing one again
   triggers a warning with provenance instead of a repeat.
3. **Trace everything** — each ticket is a Meko conversation
   (`conversation_create` / `conversation_add_message` with the plan), so any
   agent or human can replay why an answer was given.
4. **Promote what worked** — a verified fix moves from private memory to shared
   knowledge via `memory_promote`; the next agent, in any client, finds it.
5. **Runbook artifact** — the resolved ticket is stored whole with `artifact_put`.
6. **Token accounting** — recalled-vs-rederived tokens are measured per ticket
   and recorded with `track_token_usage`.

## Run it (zero cost, zero dependencies — Python 3.10+ stdlib only)

```bash
python3 app.py demo     # scripted proof: session 1 learns, session 2 remembers
python3 app.py          # web UI at http://127.0.0.1:8765
python3 -m unittest discover -s tests -v
```

## Go live on real Meko (free tier)

Meko Cloud is free to start; the Free plan needs no credit card. Per the
official docs (https://docs.mekodata.ai/reference/mcp-server/), Free allowances
are one-time for the life of the account: 1,000 `context_search`, 1,000
`memory_search`, 10,000 `memory_add`, 1,000 conversation turns, 5 MB knowledge
files, artifacts soft-expire 30 days after last access. That is far more than
this demo needs.

1. Sign up free at https://cloud.mekodata.ai/signup
2. Create a datapack (e.g. `ingatfix`) and copy its ID.
3. Settings > API Keys > create a key.
4. Run with the key — every call then goes to `https://mcp.mekodata.ai/mcp`:

```bash
MEKO_API_KEY=mko_tkn_... MEKO_DATAPACK_ID=<datapack id> python3 app.py
```

> **Honest demo mode:** without a key the app runs on a local stand-in that
> mirrors the same operations in a JSON file. The UI badge, API responses
> (`"is_meko": false`) and this README label it as demo wherever it is active.
> It exists so judges can run everything offline; the submitted live demo
> uses the real Meko backend above. Meko is also open source (Apache 2.0,
> github.com/yugabyte/meko) and can run locally with no account.

## How Meko is used (judging: Use of Meko 30%)

| Meko primitive | IngatFix use |
|---|---|
| Datapack | One governed datapack per helpdesk; every agent/human shares it |
| `context_search` | Recall-first ticket opening, with `match_quality` + `agent_hint` surfaced |
| `memory_add` / `memory_search` | Typed memories: `verified_fix`, `dead_end`, device/user/symptom metadata |
| `memory_promote` | Verified fix: private memory -> shared team knowledge |
| `knowledgebase_search` | Promoted fixes retrieved as shared knowledge |
| `conversation_create` / `conversation_add_message` | Per-ticket decision trace with plan, seeded for dedup |
| `artifact_put` | Whole runbook stored content-addressed for the next agent |
| `track_token_usage` | Measured recall token savings per ticket |

See `docs/ARCHITECTURE.md`, `docs/PRESENTATION.md`, `docs/VIDEO_SCRIPT.md`,
`docs/SUBMISSION_CHECKLIST.md`, and `docs/LIVE_EVIDENCE.md` for the verified
live run against a real Meko datapack (2027-01-01): session 1 learned a dead
end and a verified fix, session 2 recalled both with `match_quality: high`,
the promoted fix returned from shared knowledge (rerank 0.9988), and the
runbook artifact and conversation trace read back intact.

One live-protocol lesson is baked into the client: nearly every Meko tool
requires `conversation_id`, so the ticket trace is created first and recall
nests under it; and `context_search` can hide promoted knowledge behind its
distance cutoff, so IngatFix supplements an empty knowledge bucket with a
direct `knowledgebase_search`.

## Why this, from the builder

Built by an IT support practitioner (10 years of helpdesk/network work): the
most expensive ticket is the one solved twice, and the most embarrassing is
the fix repeated after it already failed. IngatFix is that lived problem,
with Meko as the memory it always needed.
