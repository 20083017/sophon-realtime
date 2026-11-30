"""Explicit V2 factory + actual isolated library; only HTTP transport is mocked.

Requires the existing isolated Linux bindings. No service or model is opened.
Source policy fixtures live in the exclusive external proof directory, not here.
"""
import asyncio
import json
import os
from pathlib import Path
import tempfile
import unittest

from live.sophon_live.mario_bridge import BusinessContext, DevBindings, MarioFactory


def completion(response="destination opening", target=None, *, finish="stop"):
    actions = [] if target is None else [{"skill": "script_jump", "params": {"target_script": target}}]
    return {"choices": [{"message": {"content": json.dumps({"response": response, "actions": actions})},
                         "finish_reason": finish}]}


class ScriptParityTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        import httpx
        self.bindings = DevBindings.from_config(json.loads(os.environ["MARIO_TEST_BINDINGS"]))
        self.tmp = tempfile.TemporaryDirectory(dir=self.bindings.fixtures_root)
        self.responses, self.calls, self.events = [], [], []
        self.gates = []
        self.entered = asyncio.Queue()

        async def http(request):
            self.calls.append(json.loads(request.content))
            self.entered.put_nowait(len(self.calls))
            if self.gates:
                await asyncio.wait_for(self.gates[len(self.calls) - 1].wait(), 3)
            return httpx.Response(200, json=self.responses.pop(0))

        self.factory = await MarioFactory.open(self.bindings, transport=httpx.MockTransport(http),
                                               resource_root=Path(self.tmp.name), reply_version=2)

        async def emit(event, *receipt):
            self.events.append((event, receipt))

        self.bridge = await self.factory.create("synthetic-v2-session", emit)

    async def asyncTearDown(self):
        for gate in self.gates:
            gate.set()
        await asyncio.wait_for(self.factory.close(), 5)
        self.assertFalse(self.factory.library.active_tasks)
        self.assertEqual(self.factory.library.manager.count(), 0)
        self.assertTrue(self.factory.library.client.client.is_closed)
        self.tmp.cleanup()

    def submit(self, query="synthetic original query", task="synthetic task"):
        return self.bridge.submit({"type": "session.delegation.created", "delegation": {
            "id": "synthetic-delegation", "type": "delegation", "target": "client", "task": task}},
            turn_id="synthetic-turn", business_context=BusinessContext(query, task))

    async def test_original_query_once_opening_once_no_empty_release(self):
        self.responses.extend([completion("", "Script_4"), completion()])
        self.submit()
        await asyncio.wait_for(self.bridge.drain(), 5)
        state = self.factory.library.manager.get_session(self.bridge.uid)
        result = self.factory.library.last_outcomes[self.bridge.uid]
        self.assertEqual((state.current_script, state.revision, state.global_round_count), ("Script_4", 2, 1))
        self.assertEqual([r.user_text for r in state.global_history], ["synthetic original query"])
        self.assertEqual(state.global_history[0].mario_text, "destination opening")
        self.assertEqual(result.segments, ("destination opening",))
        self.assertEqual(result.transitions, (("Script_1", "Script_4", 1),))
        self.assertEqual(result.openings, (("Script_4", 2),))
        self.assertEqual(len(self.calls), 2)
        self.assertNotIn("synthetic task", self.calls[0]["messages"][0]["content"])
        self.assertIn("synthetic original query", self.calls[0]["messages"][0]["content"])
        self.assertIn("（无", self.calls[1]["messages"][0]["content"])
        comments = [e["content"] for e, _ in self.events if e["type"] == "session.commentary.append"]
        self.assertEqual(comments, ["destination opening"])
        self.assertEqual(result.provenance, "generated/business; not heard or played back")
        schema = self.calls[0]["response_format"]["json_schema"]
        self.assertEqual(schema["name"], "mario_reply_v2")
        self.assertNotIn("minLength", schema["schema"]["properties"]["response"])

    async def test_failed_destination_retains_transition_without_speech(self):
        self.responses.extend([completion("", "Script_4"), completion(finish="length")])
        self.submit()
        await asyncio.wait_for(self.bridge.drain(), 5)
        result = self.factory.library.last_outcomes[self.bridge.uid]
        self.assertEqual((result.status, result.revision, result.segments), ("failed", 1, ()))
        self.assertEqual(result.transitions, (("Script_1", "Script_4", 1),))
        self.assertEqual(result.openings, ())
        self.assertFalse([e for e, _ in self.events if e["type"] == "session.commentary.append"])
        self.assertEqual(self.factory.library.manager.get_session(self.bridge.uid).current_script, "Script_4")
        self.assertTrue([e for e, _ in self.events if e["type"] == "error"])

    async def test_epoch_invalidation_cancels_before_first_commit(self):
        self.responses.append(completion("", "Script_4"))
        self.gates = [asyncio.Event()]
        self.submit()
        await asyncio.wait_for(self.entered.get(), 3)
        self.bridge.invalidate()
        self.gates[0].set()
        await asyncio.wait_for(self.bridge.drain(), 5)
        state = self.factory.library.manager.get_session(self.bridge.uid)
        self.assertEqual((state.current_script, state.revision, state.global_round_count), ("Script_1", 0, 0))
        self.assertFalse(state.global_history)
        self.assertFalse(self.events)

    async def test_invalid_factory_version_fails_before_open(self):
        for version in [True, "2", 0, 3]:
            with self.subTest(version=version), self.assertRaises(ValueError):
                await MarioFactory.open(self.bindings, reply_version=version)


class SourcePolicyFixtureTests(unittest.TestCase):
    def test_actual_loader_inventory_is_not_ten_script_parity(self):
        fixture = json.loads(Path(os.environ["MARIO_PARITY_POLICY"]).read_text(encoding="utf-8"))
        self.assertEqual({row["name"] for row in fixture["loaded_inventory"]},
                         {f"Script_{i}" for i in (0, 1, 2, 3, 4, 6, 7, 8, 9, 10)})
        self.assertEqual(fixture["enabled_transitions"], {"Script_1": ["Script_4"], "Script_4": []})
        self.assertEqual(fixture["full_unmodified_model_baseline"], "PENDING")
        self.assertEqual(fixture["staged_only"], ["Script_0", "Script_6"])
        self.assertTrue(fixture["policy_exceptions"])
        for row in fixture["loaded_inventory"]:
            self.assertEqual(len(row["sha256"]), 64)
