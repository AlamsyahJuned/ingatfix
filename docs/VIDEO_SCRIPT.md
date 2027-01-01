# Video demo script — under 5 minutes (target 3:30)

Record screen + voice. Show the backend badge reading "Meko Cloud (live
datapack)". Live backend verified 2027-01-01 against datapack `ingatfix`
(docs/LIVE_EVIDENCE.md); use a fresh datapack or fresh symptom for recording
so session 1 still starts at `match_quality: low`, because the seeded
datapack now remembers. Never show the API key on screen.

- **0:00-0:25 Hook.** "This Wi-Fi ticket was solved last Monday. Watch a
  stateless agent solve it again from zero — and suggest the fix that already
  failed. IngatFix never does that, because its context layer is Meko."
- **0:25-1:10 Session 1.** Open ticket: Sari, ASUS ExpertBook, Wi-Fi drops
  after sleep. Show `match_quality: low`, first occurrence. Apply the driver
  reinstall, mark failed -> stored as dead end. Apply power-saving fix, mark
  worked -> promoted to shared knowledge. Point at the Meko datapack.
- **1:10-2:00 Session 2, different user/agent.** Budi, same device, Wi-Fi
  disconnects after waking. Recall: verified fix recommended first from
  shared knowledge, dead end listed as do-not-repeat,
  `match_quality: high`. (Live note: if the knowledge bucket comes back
  empty, IngatFix supplements with `knowledgebase_search`; that is a feature
  to mention, not a glitch.)
- **2:00-2:40 Dead-end guard.** Propose "reinstall Wi-Fi driver" again ->
  warning with provenance. "The agent remembers what not to do."
- **2:40-3:10 Trace + artifact + tokens.** Open the ticket conversation trace
  (plan + turns), the runbook artifact, and the tracked token usage.
  "Every decision replayable, savings measured, not claimed."
- **3:10-3:30 Close.** Architecture slide. "One datapack: memory, knowledge,
  traces, artifacts. No ticket solved twice. IngatFix, on Meko by
  YugabyteDB." Repo link on screen.

Fallback if live Meko is unreachable while recording: run `python3 app.py demo`
in terminal and say plainly it is the offline demo backend; re-record live
before submitting.
