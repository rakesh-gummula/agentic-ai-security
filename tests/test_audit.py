import copy
import json
import unittest

from agentsec.audit import seal, verify


class AuditReceiptTests(unittest.TestCase):
    def setUp(self):
        self.events = [
            {"step": 1, "tool": "ticket.read", "decision": "allow", "reason": "ticket_read"},
            {"step": 2, "tool": "unknown", "decision": "deny", "reason": "unknown_tool"},
        ]
        self.trace, self.commitment = seal(self.events)

    def test_v1_wire_vectors(self):
        vectors = [
            ([], "3f5ded510fbdb43a4de3dda50e194107e7d4995fb16635a3e260fc325dd29e8b",
             "1cb2a5b55d73545c14eef89e6592335e4b96b0571b61d5ad4948be5f6115986c"),
            (self.events[:1], "3e929ed1fea0fa680f12a4680671da78ca6fd2672e20752d1c6fb46e3ae6e2d6",
             "e74452fb3ce065d7f0d803dfb4f4c189bb74ecdbddd88bfe63c931762804cdbf"),
        ]
        for events, head, expected in vectors:
            with self.subTest(count=len(events)):
                trace, commitment = seal(events)
                self.assertEqual((trace["head"], commitment), (head, expected))
                self.assertTrue(verify(trace, expected))

    def test_json_round_trip_is_independent_of_object_key_order(self):
        reordered = [dict(reversed(list(event.items()))) for event in self.events]
        self.assertEqual(seal(reordered), (self.trace, self.commitment))
        self.assertTrue(verify(json.loads(json.dumps(self.trace, indent=2)), self.commitment))

    def test_seal_snapshots_its_input(self):
        self.events[0]["reason"] = "changed"
        self.assertTrue(verify(self.trace, self.commitment))
        self.assertNotEqual(self.events[0], self.trace["records"][0]["event"])

    def test_changed_or_reordered_records_fail(self):
        for key, value in [("reason", "changed"), ("decision", "deny"), ("tool", "kb.lookup")]:
            with self.subTest(key=key):
                trace = copy.deepcopy(self.trace)
                trace["records"][0]["event"][key] = value
                self.assertFalse(verify(trace, self.commitment))
        self.trace["records"].reverse()
        self.assertFalse(verify(self.trace, self.commitment))

    def test_resealed_prefix_and_extension_fail_against_original_commitment(self):
        extra = {"step": 3, "tool": "ticket.resolve", "decision": "review", "reason": "review_needed"}
        for events in [self.events[:1], self.events + [extra]]:
            trace, local_commitment = seal(events)
            self.assertTrue(verify(trace, local_commitment))
            self.assertFalse(verify(trace, self.commitment))

    def test_malformed_event_rejected_during_seal_and_verify(self):
        for field, bad in [
            ("reason", "raw ticket body"), ("reason", "x" * 65), ("reason", "snake__case"),
            ("reason", "valid\n"), ("reason", "réason"), ("reason", None),
            ("tool", ["ticket.read"]), ("tool", "unknown.custom"), ("decision", {}),
            ("decision", "approved"), ("step", True), ("step", 1.0), ("step", 0),
            ("args", {"article_id": "KB-7"}),
        ]:
            with self.subTest(field=field, bad=bad):
                trace = copy.deepcopy(self.trace)
                event = trace["records"][0]["event"]
                event[field] = bad
                with self.assertRaises(ValueError):
                    seal([event])
                self.assertFalse(verify(trace, self.commitment))

    def test_malformed_envelopes_and_commitments_fail_closed(self):
        bad_traces = [
            None, [], self.events, {},
            {**self.trace, "metadata": {}}, {**self.trace, "count": 5},
            {**self.trace, "records": {}}, {**self.trace, "records": [0, 1]},
            {**self.trace, "version": 2}, {**self.trace, "version": True},
            {**self.trace, "head": "0" * 64},
        ]
        single, single_commitment = seal(self.events[:1])
        self.assertFalse(verify({**single, "count": True}, single_commitment))
        for trace in bad_traces:
            with self.subTest(trace=trace):
                self.assertFalse(verify(trace, self.commitment))
        for commitment in [None, 1, self.commitment.upper(), "", "0" * 64, "é" * 64]:
            with self.subTest(commitment=commitment):
                self.assertFalse(verify(self.trace, commitment))
        for events in [None, {}, (self.events[0],), [None]]:
            with self.subTest(events=events), self.assertRaises(ValueError):
                seal(events)

    def test_record_hash_and_metadata_are_checked(self):
        record = self.trace["records"][0]
        for changed in [{**record, "hash": "f" * 64}, {**record, "args": {}}, {"event": record["event"]}]:
            self.trace["records"][0] = changed
            self.assertFalse(verify(self.trace, self.commitment))
