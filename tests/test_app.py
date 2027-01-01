import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from app import IngatFix, run_demo  # noqa: E402
from meko_client import LocalDemoBackend, MekoMCPBackend  # noqa: E402


class TestCrossSessionMemory(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = IngatFix(LocalDemoBackend(Path(self.tmp.name) / "s.json"))

    def tearDown(self):
        self.tmp.cleanup()

    def test_second_session_recalls_verified_fix_and_dead_end(self):
        t2 = run_demo(self.app)
        self.assertTrue(t2["known_fixes"], "verified fix must be recalled")
        self.assertIn("power saving", t2["recommendation"])
        self.assertTrue(t2["dead_ends"], "failed fix must be remembered")
        self.assertIn(t2["match_quality"], ("mid", "high"))
        self.assertFalse(t2["is_meko"])  # demo backend is honestly labelled

    def test_promotion_moves_fix_to_shared_knowledge(self):
        t = self.app.open_ticket("Sari", "Laptop X", "screen flickers")
        self.app.resolve_ticket(t["ticket_conversation_id"], "Sari", "Laptop X",
                                "screen flickers", "reseat display cable", True)
        hits = self.app.b.knowledgebase_search("Laptop X screen flickers")
        self.assertTrue(any("reseat display cable" in h["text"] for h in hits))

    def test_dead_end_guard_warns_on_repeat(self):
        t = self.app.open_ticket("Sari", "Laptop X", "Wi-Fi drops after sleep")
        self.app.resolve_ticket(t["ticket_conversation_id"], "Sari", "Laptop X",
                                "Wi-Fi drops after sleep",
                                "reinstall Wi-Fi driver", False)
        g = self.app.guard_fix("Laptop X", "reinstall Wi-Fi driver")
        self.assertFalse(g["safe"])
        self.assertTrue(g["warnings"])

    def test_conversation_trace_and_artifact_stored(self):
        t = self.app.open_ticket("Sari", "Laptop X", "no sound")
        r = self.app.resolve_ticket(t["ticket_conversation_id"], "Sari",
                                    "Laptop X", "no sound",
                                    "restart audio service", True)
        self.assertTrue(r["artifact"]["content_hash"])
        stats = self.app.stats()
        self.assertGreaterEqual(stats["conversations"], 1)
        self.assertGreaterEqual(stats["artifacts"], 1)
        self.assertGreater(stats["tokens_tracked"], 0)


class TestMekoMCPClient(unittest.TestCase):
    """The live client speaks MCP JSON-RPC tools/call with the datapack named
    on every call — verified against a mock transport (no key needed)."""

    def test_tools_call_shape_and_datapack(self):
        calls = []

        def transport(payload):
            calls.append(payload)
            if payload["method"] == "initialize":
                return {"jsonrpc": "2.0", "id": payload["id"],
                        "result": {"protocolVersion": "2025-03-26"}}
            if payload["method"] == "notifications/initialized":
                return {}
            name = payload["params"]["name"]
            # Live-verified shapes (2027-01-01): results wrapper, nested
            # conversation hits, conversation_id required on most tools.
            body = {"conversation_create": {"id": "conv-1"},
                    "context_search": {"results": {"memory": [],
                                       "knowledge_base": [],
                                       "conversation": {"hits": [],
                                                        "thread": []}},
                                       "match_quality": "low",
                                       "agent_hint": "none",
                                       "token_savings": {"total_tokens": 10000}},
                    "memory_add": {"id": "m1"}}[name]
            return {"jsonrpc": "2.0", "id": payload["id"], "result": {
                "content": [{"type": "text", "text": json.dumps(body)}]}}

        b = MekoMCPBackend("test-key", "datapack-123", transport=transport)
        b.conversation_create("ticket")
        out = b.context_search("wifi drops")
        self.assertEqual(out["match_quality"], "low")
        self.assertEqual(out["conversation"], [])
        self.assertEqual(b.memory_add("fact", metadata={"kind": "dead_end"})["id"], "m1")
        tool_calls = [c for c in calls if c["method"] == "tools/call"]
        self.assertEqual([c["params"]["name"] for c in tool_calls],
                         ["conversation_create", "context_search", "memory_add"])
        for c in tool_calls:
            self.assertEqual(c["params"]["arguments"]["datapack_id"],
                             "datapack-123")
        for c in tool_calls[1:]:
            self.assertEqual(c["params"]["arguments"]["conversation_id"],
                             "conv-1")
        # metadata goes as a JSON string, per the live schema
        self.assertEqual(json.loads(
            tool_calls[2]["params"]["arguments"]["metadata"]),
            {"kind": "dead_end"})
        self.assertTrue(b.is_meko)

    def test_sse_body_parsing(self):
        body = 'event: message\ndata: {"jsonrpc":"2.0","id":1,"result":{}}\n\n'
        self.assertEqual(MekoMCPBackend._parse_body(body)["id"], 1)


if __name__ == "__main__":
    unittest.main()
