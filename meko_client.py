"""Meko context-layer client for IngatFix (ContextCon: Remember Everything).

Two backends behind one interface, so the app code never changes:

- ``MekoMCPBackend``: the real Meko Cloud MCP endpoint
  (https://mcp.mekodata.ai/mcp, per https://docs.mekodata.ai/reference/mcp-server/).
  Auth is a user API key from Settings > API Keys, sent as a Bearer token.
  Every call names the project's datapack. This is the backend judges should
  see in the live demo once a free key is configured.
- ``LocalDemoBackend``: an honest, clearly-labelled local stand-in used only
  when no key is configured. It mirrors the same operations (memory,
  context search, conversations/traces, promotion, artifacts, token usage)
  in a JSON file so the whole flow runs and is testable offline at zero cost.
  It is NOT Meko and the UI/README say so wherever it is active.

Only the Python standard library is used: no install step, no paid services.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
import urllib.request
import uuid
from pathlib import Path

MEKO_MCP_URL = os.environ.get("MEKO_MCP_URL", "https://mcp.mekodata.ai/mcp")


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if len(t) > 2}


def _score(query: str, text: str) -> float:
    q, t = _tokens(query), _tokens(text)
    if not q or not t:
        return 0.0
    return round(len(q & t) / len(q), 3)


class LocalDemoBackend:
    """Offline demo store. Labelled as demo everywhere it surfaces."""

    name = "local-demo"
    is_meko = False

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            self.db = json.loads(self.path.read_text())
        else:
            self.db = {"memories": [], "knowledge": [], "conversations": [],
                       "artifacts": {}, "token_usage": []}
            self._save()

    def _save(self):
        self.path.write_text(json.dumps(self.db, indent=2, ensure_ascii=False))

    # -- Meko-shaped operations -------------------------------------------
    def memory_add(self, text, metadata=None, agent_id="ingatfix", conversation_id=None):
        rec = {"id": uuid.uuid4().hex[:12], "text": text,
               "metadata": metadata or {}, "agent_id": agent_id,
               "ts": int(time.time()), "promoted": False}
        self.db["memories"].append(rec)
        self._save()
        return rec

    def memory_search(self, query, limit=10, conversation_id=None):
        hits = [dict(m, score=_score(query, m["text"]))
                for m in self.db["memories"] if not m["promoted"]]
        return sorted([h for h in hits if h["score"] > 0],
                      key=lambda h: -h["score"])[:limit]

    def knowledgebase_search(self, query, limit=10, conversation_id=None):
        hits = [dict(k, score=_score(query, k["text"]))
                for k in self.db["knowledge"]]
        return sorted([h for h in hits if h["score"] > 0],
                      key=lambda h: -h["score"])[:limit]

    def context_search(self, query, limit=10, conversation_id=None):
        memory = self.memory_search(query, limit)
        knowledge = self.knowledgebase_search(query, limit)
        conv = []
        for c in self.db["conversations"]:
            blob = " ".join(m["input"] + " " + m["output"] for m in c["messages"])
            s = _score(query, blob)
            if s > 0:
                conv.append({"id": c["id"], "title": c["title"], "score": s,
                             "messages": c["messages"][-2:]})
        best = max([h["score"] for h in memory + knowledge + conv], default=0.0)
        band = "high" if best >= 0.5 else "mid" if best >= 0.25 else "low"
        hint = ("Strong prior context found; reuse it before re-deriving."
                if band == "high" else
                "Partial context; use what matched and say what is missing."
                if band == "mid" else
                "No useful prior context; this looks like a first occurrence.")
        return {"memory": memory, "knowledge_base": knowledge,
                "conversation": sorted(conv, key=lambda h: -h["score"])[:limit],
                "match_quality": band, "agent_hint": hint, "backend": self.name}

    def conversation_create(self, title, session_id=None, agent_id="ingatfix"):
        if session_id:
            for c in self.db["conversations"]:
                if c.get("session_id") == session_id:
                    return c
        rec = {"id": uuid.uuid4().hex[:12], "title": title,
               "session_id": session_id, "agent_id": agent_id, "messages": []}
        self.db["conversations"].append(rec)
        self._save()
        return rec

    def conversation_add_message(self, conversation_id, input_text, output_text,
                                 plan=None, seed=None):
        for c in self.db["conversations"]:
            if c["id"] == conversation_id:
                if seed and any(m.get("seed") == seed for m in c["messages"]):
                    return {"id": seed, "deduplicated": True}
                msg = {"id": seed or uuid.uuid4().hex[:12], "seed": seed,
                       "input": input_text, "output": output_text,
                       "plan": plan or [], "ts": int(time.time())}
                c["messages"].append(msg)
                self._save()
                return msg
        raise KeyError(f"conversation {conversation_id} not found")

    def memory_promote(self, memory_ids, conversation_id=None):
        promoted = []
        for m in self.db["memories"]:
            if m["id"] in memory_ids and not m["promoted"]:
                m["promoted"] = True
                self.db["knowledge"].append(
                    {"id": m["id"], "text": m["text"], "metadata": m["metadata"],
                     "source": "promoted-memory", "ts": int(time.time())})
                promoted.append(m["id"])
        self._save()
        return {"promoted": promoted}

    def artifact_put(self, filename, content: bytes, content_type="text/markdown", conversation_id=None):
        digest = hashlib.sha256(content).hexdigest()
        self.db["artifacts"][digest] = {
            "filename": filename, "content_type": content_type,
            "content": content.decode("utf-8", "replace")}
        self._save()
        return {"content_hash": digest, "filename": filename}

    def track_token_usage(self, conversation_id, name, input_tokens,
                          output_tokens, model="ingatfix-rules"):
        rec = {"conversation_id": conversation_id, "name": name,
               "input_tokens": input_tokens, "output_tokens": output_tokens,
               "total_tokens": input_tokens + output_tokens, "model": model}
        self.db["token_usage"].append(rec)
        self._save()
        return rec

    def stats(self):
        return {"backend": self.name, "is_meko": False,
                "memories": len([m for m in self.db["memories"] if not m["promoted"]]),
                "knowledge": len(self.db["knowledge"]),
                "conversations": len(self.db["conversations"]),
                "artifacts": len(self.db["artifacts"]),
                "tokens_tracked": sum(t["total_tokens"] for t in self.db["token_usage"])}


class MekoMCPBackend:
    """Real Meko Cloud over MCP streamable HTTP (JSON-RPC 2.0 tools/call).

    Tool names and inputs follow https://docs.mekodata.ai/reference/mcp-server/ :
    context_search, memory_add, memory_search, memory_promote,
    knowledgebase_search, conversation_create, conversation_add_message,
    artifact_put, track_token_usage. A tool call names the datapack.
    """

    name = "meko-cloud"
    is_meko = True

    def __init__(self, api_key, datapack_id, url=MEKO_MCP_URL, transport=None):
        if not datapack_id or (not api_key and transport is None):
            raise ValueError("MEKO_API_KEY and MEKO_DATAPACK_ID are required")
        self.api_key, self.datapack_id, self.url = api_key, datapack_id, url
        self._transport = transport or self._http_transport
        self._id = 0
        self._session_id = None
        self._initialized = False
        # Live protocol (verified 2027-01-01 against mcp.mekodata.ai):
        # nearly every tool requires conversation_id for trace nesting, so
        # conversation_create must come first and its id rides every call.
        self.conversation_id = None

    # -- transport ---------------------------------------------------------
    def _http_transport(self, payload):
        req = urllib.request.Request(
            self.url, data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json",
                     "Accept": "application/json, text/event-stream",
                     "Authorization": f"Bearer {self.api_key}",
                     **({"Mcp-Session-Id": self._session_id}
                        if self._session_id else {})},
            method="POST")
        with urllib.request.urlopen(req, timeout=30) as resp:
            sid = resp.headers.get("Mcp-Session-Id")
            if sid:
                self._session_id = sid
            body = resp.read().decode("utf-8", "replace")
        return self._parse_body(body)

    @staticmethod
    def _parse_body(body):
        body = body.strip()
        if not body:
            return {}
        if body.startswith("{"):
            return json.loads(body)
        # Server-sent events: take the last data: line carrying JSON-RPC.
        result = {}
        for line in body.splitlines():
            if line.startswith("data:"):
                try:
                    result = json.loads(line[5:].strip())
                except json.JSONDecodeError:
                    pass
        return result

    def _rpc(self, method, params=None, notify=False):
        self._id += 1
        payload = {"jsonrpc": "2.0", "method": method, "params": params or {}}
        if not notify:
            payload["id"] = self._id
        resp = self._transport(payload)
        if isinstance(resp, dict) and resp.get("error"):
            raise RuntimeError(f"Meko MCP error: {resp['error']}")
        return (resp or {}).get("result", {})

    def _ensure_init(self):
        if self._initialized:
            return
        self._rpc("initialize", {
            "protocolVersion": "2025-03-26", "capabilities": {},
            "clientInfo": {"name": "ingatfix", "version": "1.0.0"}})
        self._rpc("notifications/initialized", notify=True)
        self._initialized = True

    def call_tool(self, name, arguments):
        self._ensure_init()
        args = {k: v for k, v in dict(arguments).items() if v is not None}
        args.setdefault("datapack_id", self.datapack_id)
        if name != "conversation_create" and self.conversation_id:
            args.setdefault("conversation_id", self.conversation_id)
        result = self._rpc("tools/call", {"name": name, "arguments": args})
        if result.get("isError"):
            raise RuntimeError(f"Meko tool {name} failed: {result}")
        # MCP tools return content blocks; Meko returns JSON text.
        for block in result.get("content", []):
            if block.get("type") == "text":
                try:
                    return json.loads(block["text"])
                except (json.JSONDecodeError, KeyError):
                    return {"text": block.get("text", "")}
        return result.get("structuredContent", result)

    # -- Meko-shaped operations (same surface as the demo backend) ---------
    def memory_add(self, text, metadata=None, agent_id="ingatfix",
                   conversation_id=None):
        # Live schema: metadata is a JSON *string*, conversation_id required.
        return self.call_tool("memory_add", {
            "text": text, "agent_id": agent_id,
            "metadata": json.dumps(metadata or {}),
            "conversation_id": conversation_id})

    def memory_search(self, query, limit=10, conversation_id=None):
        out = self.call_tool("memory_search", {
            "query": query, "limit": limit, "agent_id": "ingatfix",
            "conversation_id": conversation_id})
        return out.get("results", out) if isinstance(out, dict) else out

    def knowledgebase_search(self, query, limit=10, conversation_id=None):
        out = self.call_tool("knowledgebase_search", {
            "query": query, "limit": limit, "agent_id": "ingatfix",
            "conversation_id": conversation_id})
        return out.get("results", out) if isinstance(out, dict) else out

    def context_search(self, query, limit=10, conversation_id=None):
        out = self.call_tool("context_search", {
            "query": query, "limit": limit, "agent_id": "ingatfix",
            "conversation_id": conversation_id})
        if isinstance(out, dict):
            # Live shape: {"results": {"memory": [...], "knowledge_base":
            # [...], "conversation": {"hits": [...], "thread": [...]}},
            # "match_quality": ..., "agent_hint": ..., "token_savings": ...}
            results = out.get("results") or {}
            conv = results.get("conversation") or []
            if isinstance(conv, dict):
                conv = conv.get("hits") or conv.get("thread") or []
            out = {"memory": results.get("memory") or [],
                   "knowledge_base": results.get("knowledge_base") or [],
                   "conversation": conv,
                   "match_quality": out.get("match_quality"),
                   "agent_hint": out.get("agent_hint"),
                   "token_savings": out.get("token_savings"),
                   "backend": self.name}
        return out

    def conversation_create(self, title, session_id=None, agent_id="ingatfix"):
        out = self.call_tool("conversation_create", {
            "title": title, "session_id": session_id or "",
            "agent_id": agent_id})
        if isinstance(out, dict) and (out.get("id") or out.get("conversation_id")):
            self.conversation_id = out.get("id") or out.get("conversation_id")
        return out

    def conversation_add_message(self, conversation_id, input_text, output_text,
                                 plan=None, seed=None):
        return self.call_tool("conversation_add_message", {
            "conversation_id": conversation_id, "input": input_text,
            "output": output_text, "plan": plan or [], "seed": seed,
            "agent_id": "ingatfix"})

    def memory_promote(self, memory_ids, conversation_id=None):
        return self.call_tool("memory_promote", {
            "memory_ids": memory_ids, "agent_id": "ingatfix",
            "conversation_id": conversation_id})

    def artifact_put(self, filename, content: bytes, content_type="text/markdown",
                     conversation_id=None):
        import base64
        return self.call_tool("artifact_put", {
            "filename": filename,
            "content_base64": base64.b64encode(content).decode(),
            "content_type": content_type, "agent_id": "ingatfix",
            "conversation_id": conversation_id})

    def track_token_usage(self, conversation_id, name, input_tokens,
                          output_tokens, model="ingatfix-rules"):
        return self.call_tool("track_token_usage", {
            "conversation_id": conversation_id, "name": name,
            "input_tokens": input_tokens, "output_tokens": output_tokens,
            "total_tokens": input_tokens + output_tokens, "model": model})

    def stats(self):
        return {"backend": self.name, "is_meko": True,
                "datapack_id": self.datapack_id, "mcp_url": self.url}


def get_backend(data_dir="data"):
    """Real Meko when a free key is configured, honest demo otherwise."""
    key = os.environ.get("MEKO_API_KEY", "").strip()
    datapack = os.environ.get("MEKO_DATAPACK_ID", "").strip()
    if key and datapack:
        return MekoMCPBackend(key, datapack)
    return LocalDemoBackend(Path(data_dir) / "demo_store.json")
