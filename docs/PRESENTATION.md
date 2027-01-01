# Presentation draft — IngatFix (10 slides)

1. **Title** — IngatFix: Never Solve It Twice. An IT helpdesk agent that
   remembers, powered by Meko by YugabyteDB. ContextCon theme 02.
2. **The pain** — Every stateless agent starts from zero. The same Wi-Fi ticket
   gets re-derived weekly; the fix that failed last month gets suggested again.
   Support teams pay for the same ticket twice.
3. **The idea** — Recall first. One `context_search` across memory, shared
   knowledge and past conversations before any answer. Weak recall is shown
   (`match_quality`), never papered over.
4. **Dead-end guard** — Failed fixes are typed memories. Propose one again and
   IngatFix warns with provenance: who tried it, on which device, when.
5. **Promotion** — A verified fix moves from private memory to shared
   knowledge (`memory_promote`). One technician's Monday becomes the whole
   team's Friday, in any MCP client.
6. **Traces & artifacts** — Every ticket is a replayable conversation with its
   plan; the runbook is stored whole as a content-addressed artifact.
7. **Architecture** — Diagram from ARCHITECTURE.md. One datapack replaces the
   stitched DB + vector store + RAG + memory + trace stack.
8. **Measured impact** — Live numbers (2027-01-01, real datapack): session 2
   `match_quality: high`, verified fix from shared knowledge at rerank
   0.9988, dead end recalled at score 0.7367, guard blocks repeating it at
   0.7530, token usage recorded per ticket, Meko `token_savings` surfaced
   as returned. Evidence: docs/LIVE_EVIDENCE.md.
9. **Why me / why now** — 10 years of IT support: this is the ticket I solved
   twice. Agents finally have a governed memory layer; helpdesks are where
   forgetting is most expensive.
10. **Ask / close** — IngatFix on Meko: no ticket solved twice, no dead end
    repeated, every decision replayable. Repo + live demo links.

Judging map: Use of Meko 30% (slides 3-7), Impact 25% (2, 8), Technical 20%
(7 + tests), Innovation 15% (4, 5), Presentation 10% (this deck + video).
