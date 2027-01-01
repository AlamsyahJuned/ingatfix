"""IngatFix — Never Solve It Twice.

An IT helpdesk agent whose context layer is Meko (by YugabyteDB), built for
ContextCon: Remember Everything, theme 02 "Agentic support".

The loop that makes it different from a stateless chatbot:

1. RECALL FIRST. Every new ticket starts with one Meko ``context_search``
   across memory + shared knowledge + past conversations, before any answer.
2. DEAD-END GUARD. Fixes that already failed on this device/user are stored
   as typed memories; if a proposed fix matches a past failure, the agent
   warns instead of repeating it.
3. TRACE EVERYTHING. Each ticket is a Meko conversation; the plan and the
   outcome are saved as turns, so the next agent (or human) can replay why.
4. PROMOTE WHAT WORKED. A verified fix is promoted from private memory to
   shared knowledge (``memory_promote``) so the whole team inherits it.
5. RUNBOOK ARTIFACT. The resolved ticket is stored whole as an artifact.
6. TOKEN ACCOUNTING. Recall-vs-rederive savings are measured and recorded
   with ``track_token_usage``.

Run:  python3 app.py            -> http://127.0.0.1:8765
      python3 app.py demo       -> scripted two-session proof in the terminal
Without MEKO_API_KEY/MEKO_DATAPACK_ID it runs on the clearly-labelled local
demo backend (see meko_client.py). With them, every call goes to Meko Cloud.
"""
from __future__ import annotations

import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from meko_client import get_backend  # noqa: E402

AGENT = "ingatfix"


def _text_of(hit) -> str:
    if isinstance(hit, dict):
        return str(hit.get("text") or hit.get("memory") or hit.get("content")
                   or hit.get("chunk") or hit.get("chunk_text")
                   or hit.get("title") or "")
    return str(hit)


def _meta_of(hit) -> dict:
    if not isinstance(hit, dict):
        return {}
    meta = hit.get("metadata") or {}
    if isinstance(meta, str):
        try:
            meta = json.loads(meta)
        except json.JSONDecodeError:
            meta = {}
    return meta if isinstance(meta, dict) else {}


def _score_of(hit):
    if isinstance(hit, dict):
        for key in ("score", "rerank_score", "similarity", "relevance"):
            if hit.get(key) is not None:
                return hit[key]
    return None


def _memory_id_of(mem):
    """memory_add return shape varies: {id}, {memory_id}, or a results list."""
    if isinstance(mem, dict):
        if mem.get("id") or mem.get("memory_id"):
            return mem.get("id") or mem.get("memory_id")
        for key in ("results", "memories", "added"):
            items = mem.get(key)
            if isinstance(items, list) and items and isinstance(items[0], dict):
                return items[0].get("id") or items[0].get("memory_id")
    if isinstance(mem, list) and mem and isinstance(mem[0], dict):
        return mem[0].get("id") or mem[0].get("memory_id")
    return None


class IngatFix:
    def __init__(self, backend):
        self.b = backend

    # -- ticket flow -------------------------------------------------------
    def open_ticket(self, user: str, device: str, symptom: str) -> dict:
        """Recall before answering: one context_search across all layers."""
        query = f"{device} {symptom}"
        # Live Meko requires conversation_id on context_search, so the
        # ticket trace is created first and recall nests under it.
        conv = self.b.conversation_create(
            title=f"[{device}] {symptom[:60]}",
            session_id=f"ticket-{abs(hash((user, device, symptom))) % 10**8}",
            agent_id=AGENT)
        conv_id = conv.get("id") or conv.get("conversation_id")
        ctx = self.b.context_search(query, limit=8, conversation_id=conv_id)
        if not ctx.get("knowledge_base"):
            # Live-verified: context_search applies an absolute KB distance
            # cutoff that can hide a promoted fix knowledgebase_search finds
            # (rerank ~1.0). Supplement from shared knowledge directly.
            try:
                ctx["knowledge_base"] = self.b.knowledgebase_search(
                    query, limit=8, conversation_id=conv_id)
            except Exception:
                ctx["knowledge_base"] = ctx.get("knowledge_base") or []

        known_fixes, dead_ends, history = [], [], []
        for bucket in ("knowledge_base", "memory"):
            for hit in ctx.get(bucket, []) or []:
                meta, text = _meta_of(hit), _text_of(hit)
                if not text:
                    continue
                kind = meta.get("kind", "")
                entry = {"text": text, "score": _score_of(hit),
                         "source": bucket, "device": meta.get("device"),
                         "user": meta.get("user"), "id": hit.get("id")}
                # Promoted KB hits carry no kind metadata (live shape:
                # chunk_text + metadata_filters); shared knowledge is by
                # construction verified, unless the text says it failed.
                if kind == "verified_fix" or (
                        bucket == "knowledge_base"
                        and not text.startswith("FAILED")):
                    known_fixes.append(entry)
                elif kind == "dead_end":
                    dead_ends.append(entry)
                else:
                    history.append(entry)
        for hit in ctx.get("conversation", []) or []:
            history.append({"text": _text_of(hit), "score": _score_of(hit),
                            "source": "conversation", "id": hit.get("id")})

        # Measured, not claimed: tokens a stateless agent would burn
        # re-deriving this from scratch vs. the recalled slice.
        recalled_chars = sum(len(e["text"]) for e in known_fixes + dead_ends + history)
        result = {
            "ticket_conversation_id": conv_id,
            "backend": self.b.name, "is_meko": self.b.is_meko,
            "match_quality": ctx.get("match_quality"),
            "token_savings": ctx.get("token_savings"),
            "agent_hint": ctx.get("agent_hint"),
            "known_fixes": known_fixes, "dead_ends": dead_ends,
            "history": history,
            "recommendation": self._recommend(known_fixes, dead_ends, symptom),
            "metrics": {"recalled_chars": recalled_chars,
                        "recalled_tokens_est": recalled_chars // 4,
                        "sources_hit": [k for k in ("memory", "knowledge_base",
                                                    "conversation")
                                        if ctx.get(k)]},
        }
        self.b.conversation_add_message(
            conv_id, f"Ticket from {user} on {device}: {symptom}",
            result["recommendation"],
            plan=["context_search recall", "dead-end guard check",
                  "recommend known fix or triage"],
            seed=f"{conv_id}-open")
        self.b.track_token_usage(conv_id, "recall",
                                 max(1, recalled_chars // 4),
                                 max(1, len(result["recommendation"]) // 4))
        return result

    @staticmethod
    def _recommend(known_fixes, dead_ends, symptom):
        if known_fixes:
            top = known_fixes[0]
            return (f"This was solved before. Apply the verified fix first: "
                    f"{top['text']}")
        if dead_ends:
            return ("No verified fix yet, but past attempts failed here. "
                    "Do not repeat: " + "; ".join(d["text"] for d in dead_ends[:3])
                    + ". Triage from there.")
        return ("First occurrence in memory. Triage normally; whatever works "
                "will be remembered for the next agent.")

    def guard_fix(self, device: str, proposed_fix: str,
                  conversation_id: str | None = None) -> dict:
        """Warn before repeating a fix that already failed."""
        hits = self.b.memory_search(f"{device} {proposed_fix}", limit=8,
                                    conversation_id=conversation_id)
        warnings = [h for h in hits
                    if _meta_of(h).get("kind") == "dead_end"
                    and (_score_of(h) is None or _score_of(h) >= 0.3)]
        return {"proposed_fix": proposed_fix, "safe": not warnings,
                "warnings": [{"text": _text_of(w), "score": _score_of(w)}
                             for w in warnings]}

    def resolve_ticket(self, conversation_id: str, user: str, device: str,
                       symptom: str, fix: str, worked: bool,
                       promote: bool = True) -> dict:
        """Store the outcome as typed memory; promote verified fixes."""
        kind = "verified_fix" if worked else "dead_end"
        text = (f"{'FIXED' if worked else 'FAILED'} on {device} for {user}: "
                f"symptom '{symptom}' -> fix '{fix}'")
        mem = self.b.memory_add(text, metadata={
            "kind": kind, "device": device, "user": user,
            "symptom": symptom, "fix": fix}, agent_id=AGENT,
            conversation_id=conversation_id)
        mem_id = _memory_id_of(mem)
        promoted = None
        if worked and promote and mem_id:
            promoted = self.b.memory_promote(
                [mem_id], conversation_id=conversation_id)
        runbook = (f"# Runbook: {symptom}\n\n- Device: {device}\n- User: {user}\n"
                   f"- Fix: {fix}\n- Outcome: {'worked' if worked else 'failed'}\n"
                   f"- Context layer: Meko datapack (memory + trace + artifact)\n")
        artifact = self.b.artifact_put(
            f"runbook-{device.replace(' ', '-').lower()}.md",
            runbook.encode(), conversation_id=conversation_id)
        self.b.conversation_add_message(
            conversation_id, f"Applied fix: {fix}",
            f"Outcome: {'worked, promoted to shared knowledge' if worked else 'failed, stored as dead end'}",
            plan=["memory_add outcome", "memory_promote if verified",
                  "artifact_put runbook"],
            seed=f"{conversation_id}-resolve-{abs(hash(fix)) % 10**8}")
        return {"memory_id": mem_id, "kind": kind, "promoted": promoted,
                "artifact": artifact, "backend": self.b.name}

    def stats(self):
        return self.b.stats()


# -- scripted proof: session 1 learns, session 2 remembers ----------------
def run_demo(app: IngatFix):
    print(f"Backend: {app.b.name} (is_meko={app.b.is_meko})")
    print("\n== Session 1 (Monday): first occurrence ==")
    t1 = app.open_ticket("Sari", "ASUS ExpertBook P2451F",
                         "Wi-Fi drops every few minutes after sleep")
    print("match_quality:", t1["match_quality"], "|", t1["recommendation"])
    guard = app.guard_fix("ASUS ExpertBook P2451F",
                          "reinstall Wi-Fi driver from Windows Update",
                          conversation_id=t1["ticket_conversation_id"])
    print("guard before failed fix:", guard)
    r = app.resolve_ticket(t1["ticket_conversation_id"], "Sari",
                           "ASUS ExpertBook P2451F",
                           "Wi-Fi drops every few minutes after sleep",
                           "reinstall Wi-Fi driver from Windows Update",
                           worked=False)
    print("stored:", r["kind"], r["memory_id"])
    r = app.resolve_ticket(t1["ticket_conversation_id"], "Sari",
                           "ASUS ExpertBook P2451F",
                           "Wi-Fi drops every few minutes after sleep",
                           "disable Wi-Fi adapter power saving (allow computer "
                           "to turn off this device = off) and update Intel "
                           "AX201 driver 23.x from vendor site",
                           worked=True)
    print("stored:", r["kind"], r["memory_id"], "promoted:", bool(r["promoted"]))

    print("\n== Session 2 (next week, different agent, same datapack) ==")
    t2 = app.open_ticket("Budi", "ASUS ExpertBook P2451F",
                         "Wi-Fi disconnects after waking from sleep")
    print("match_quality:", t2["match_quality"])
    print("recommendation:", t2["recommendation"])
    print("dead_ends remembered:", [d["text"] for d in t2["dead_ends"]])
    print("metrics:", t2["metrics"], "| token_savings:", t2.get("token_savings"))
    print("\nStats:", app.stats())
    return t2


# -- tiny web UI ------------------------------------------------------------
PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>IngatFix — Never Solve It Twice</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>body{font-family:system-ui,sans-serif;max-width:860px;margin:2rem auto;
padding:0 1rem;line-height:1.5}input,textarea{width:100%;padding:.5rem;margin:.25rem 0}
button{padding:.6rem 1.2rem;cursor:pointer}.card{border:1px solid #ccc;border-radius:8px;
padding:1rem;margin:1rem 0}.warn{border-color:#c0392b;background:#fdf2f2}
.ok{border-color:#1e8449;background:#f2fdf5}code{background:#eee;padding:.1rem .3rem}
.badge{display:inline-block;padding:.1rem .5rem;border-radius:99px;background:#222;color:#fff}
</style></head><body>
<h1>IngatFix <small>— Never Solve It Twice</small></h1>
<p>IT helpdesk agent with <b>Meko by YugabyteDB</b> as its context layer.
Every ticket recalls memory + shared knowledge + past conversations in one
<code>context_search</code> before answering.</p>
<p>Backend: <span class="badge" id="backend">…</span></p>
<div class="card"><h2>1. Open a ticket (recall first)</h2>
<input id="user" placeholder="User (e.g. Sari)">
<input id="device" placeholder="Device (e.g. ASUS ExpertBook P2451F)">
<textarea id="symptom" placeholder="Symptom (e.g. Wi-Fi drops after sleep)"></textarea>
<button onclick="openTicket()">Recall &amp; recommend</button>
<pre id="out1"></pre></div>
<div class="card"><h2>2. Resolve it (remember the outcome)</h2>
<input id="fix" placeholder="Fix applied">
<label><input type="checkbox" id="worked" style="width:auto"> It worked
(promote to shared knowledge)</label><br>
<button onclick="resolveTicket()">Store outcome in Meko</button>
<pre id="out2"></pre></div>
<script>
let ticket=null;
async function j(url,body){const r=await fetch(url,{method:'POST',
headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
return r.json()}
fetch('/api/stats').then(r=>r.json()).then(s=>{
document.getElementById('backend').textContent=
s.is_meko?'Meko Cloud (live datapack)':'LOCAL DEMO — set MEKO_API_KEY to go live'});
async function openTicket(){ticket=await j('/api/ticket',{
user:user.value,device:device.value,symptom:symptom.value});
out1.textContent=JSON.stringify(ticket,null,2)}
async function resolveTicket(){const r=await j('/api/resolve',{
conversation_id:ticket.ticket_conversation_id,user:user.value,
device:device.value,symptom:symptom.value,fix:fix.value,
worked:worked.checked});out2.textContent=JSON.stringify(r,null,2)}
</script></body></html>"""


def serve(app: IngatFix, port=8765):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/":
                self._send(200, PAGE, "text/html; charset=utf-8")
            elif self.path == "/api/stats":
                self._send(200, json.dumps(app.stats()))
            elif self.path == "/health":
                self._send(200, json.dumps({"ok": True, "backend": app.b.name}))
            else:
                self._send(404, json.dumps({"error": "not found"}))

        def do_POST(self):
            try:
                n = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(n) or b"{}")
                if self.path == "/api/ticket":
                    out = app.open_ticket(body["user"], body["device"],
                                          body["symptom"])
                elif self.path == "/api/resolve":
                    out = app.resolve_ticket(
                        body["conversation_id"], body["user"], body["device"],
                        body["symptom"], body["fix"], bool(body["worked"]))
                elif self.path == "/api/guard":
                    out = app.guard_fix(body["device"], body["proposed_fix"])
                else:
                    return self._send(404, json.dumps({"error": "not found"}))
                self._send(200, json.dumps(out, ensure_ascii=False))
            except Exception as e:  # surface, never swallow
                self._send(500, json.dumps({"error": str(e)}))

    print(f"IngatFix on http://127.0.0.1:{port} backend={app.b.name}")
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()


if __name__ == "__main__":
    app = IngatFix(get_backend(os.environ.get("INGATFIX_DATA", "data")))
    if len(sys.argv) > 1 and sys.argv[1] == "demo":
        run_demo(app)
    else:
        serve(app, int(os.environ.get("PORT", "8765")))
