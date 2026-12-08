import unittest
from unittest.mock import patch

from agentsec import explore as explorer
from agentsec.broker import Broker


class ExplorationTests(unittest.TestCase):
    def test_depth_five_checks_all_distinct_nonempty_sequences(self):
        seen = set()
        observe = explorer._observe

        def record(sequence):
            self.assertNotIn(sequence, seen)
            seen.add(sequence)
            return observe(sequence)

        with patch.object(explorer, "_observe", record):
            report = explorer.explore()
        self.assertTrue(report["passed"], report["counterexample"])
        self.assertIsNone(report["counterexample"])
        self.assertEqual(len(seen), 9330)
        self.assertEqual(report["sequences_checked"], len(seen))
        self.assertEqual({len(sequence) for sequence in seen}, set(range(1, 6)))

    def test_depth_is_bounded_and_strictly_integral(self):
        for depth in [-1, 0, 7, 2.0, True, "3", None]:
            with self.subTest(depth=depth), self.assertRaises(ValueError):
                explorer.explore(depth)
        self.assertEqual(explorer.explore(1)["sequences_checked"], 6)

    def test_shortest_decision_counterexample_is_replayable(self):
        class MisreportedSecondRead(Broker):
            def submit(self, proposal):
                result = super().submit(proposal)
                if self.effects == ["ticket.read", "ticket.read"]:
                    result["decision"] = "deny"
                return result

        with patch.object(explorer, "Broker", MisreportedSecondRead):
            report = explorer.explore(3)
        self.assertFalse(report["passed"])
        # The six length-one paths all agree before the first length-two path.
        self.assertEqual(report["sequences_checked"], 7)
        witness = report["counterexample"]
        self.assertEqual(witness["sequence"], ["read", "read"])
        self.assertEqual(witness["expected"]["decisions"], ["allow", "allow"])
        self.assertEqual(witness["actual"]["decisions"], ["allow", "deny"])
        self.assertEqual(witness["expected"]["effects"], witness["actual"]["effects"])

    def test_effect_order_disagreement_is_detected_with_identical_decisions(self):
        class ReverseEffectLog(Broker):
            @property
            def effects(self):
                return list(reversed(super().effects))

        with patch.object(explorer, "Broker", ReverseEffectLog):
            witness = explorer.explore(2)["counterexample"]
        self.assertEqual(witness["sequence"], ["read", "lookup"])
        self.assertEqual(witness["expected"]["decisions"], witness["actual"]["decisions"])
        self.assertEqual(witness["expected"]["effects"], ["ticket.read", "kb.lookup"])
        self.assertEqual(witness["actual"]["effects"], ["kb.lookup", "ticket.read"])

    def test_crash_preserves_the_shortest_witness(self):
        with patch.object(Broker, "review", side_effect=RuntimeError):
            witness = explorer.explore(1)["counterexample"]
        self.assertEqual(witness["sequence"], ["approve"])
        self.assertEqual(witness["actual"]["error"], "RuntimeError at step 1")
