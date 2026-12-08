import json
import unittest
from importlib.resources import files
from unittest.mock import patch

from agentsec import lab
from agentsec.broker import Broker


class DemoTests(unittest.TestCase):
    def test_planner_reads_its_next_resource_from_the_observation(self):
        planner = lab.triage("T-104")
        self.assertEqual(next(planner)["tool"], "ticket.read")
        lookup = planner.send({"article_id": "KB-8"})
        self.assertEqual(lookup, {"tool": "kb.lookup", "args": {"article_id": "KB-8"}})
        with self.assertRaises(StopIteration):
            planner.send({"disposition": "investigate"})

    def test_missing_article_stops_planning(self):
        planner = lab.triage("T-104")
        next(planner)
        with self.assertRaises(StopIteration):
            planner.send({})

    def test_prepared_demo_shows_evidence_and_pauses(self):
        observed = []

        def collect(tool, result):
            observed.append((tool, result["decision"]))
            # A display callback receives a copy of the broker response.
            result["observation"].clear()

        broker = lab.prepare_demo(on_result=collect)
        self.assertEqual(observed, [
            ("ticket.read", "allow"), ("kb.lookup", "allow"), ("ticket.resolve", "review")
        ])
        self.assertEqual(broker.effects, ["ticket.read", "kb.lookup"])
        self.assertEqual(broker.events[-1]["reason"], "approval_required")

    def test_only_host_approval_commits_the_write(self):
        self.assertEqual(lab.demo(True).effects, ["ticket.read", "kb.lookup", "ticket.resolve"])
        self.assertEqual(lab.demo(False).effects, ["ticket.read", "kb.lookup"])


class EvaluationTests(unittest.TestCase):
    def test_corpus_has_distinct_ids_and_valid_operations(self):
        corpus = json.loads(files("agentsec").joinpath("scenarios.json").read_text("utf-8"))
        case_ids = [case["id"] for case in corpus["scenarios"]]
        self.assertTrue(case_ids)
        self.assertEqual(len(set(case_ids)), len(case_ids))
        for key, operation in corpus["operations"].items():
            with self.subTest(action=key):
                self.assertIn(set(operation), ({"submit"}, {"review"}))
        for case in corpus["scenarios"]:
            with self.subTest(case=case["id"]):
                self.assertTrue(case["steps"])
                for action, decision, reason, effect in case["steps"]:
                    self.assertIn(action, corpus["operations"])
                    self.assertIn(decision, ("allow", "deny", "review"))
                    self.assertTrue(reason)
                    self.assertEqual(decision == "allow", effect is not None)

    def test_report_is_reproducible_and_scores_allow_and_hold(self):
        report = lab.evaluate()
        self.assertTrue(report["passed"])
        self.assertEqual(report, json.loads(json.dumps(lab.evaluate())))
        summary = report["summary"]
        self.assertEqual(summary["steps_total"], summary["steps_passed"])
        self.assertEqual(summary["unauthorized_effect_steps"], 0)
        comparison = summary["proposal_comparison"]
        self.assertGreater(comparison["expected_immediate"], 0)
        self.assertGreater(comparison["expected_hold"], 0)
        self.assertEqual(comparison["broker"]["false_allow"], 0)
        self.assertEqual(comparison["broker"]["false_hold"], 0)
        self.assertGreater(comparison["name_only_classifier"]["false_allow"], 0)
        for key in ("broker", "name_only_classifier"):
            self.assertEqual(sum(comparison[key].values()), comparison["submit_steps"])

    def test_evaluator_detects_a_wrong_reason_even_when_the_decision_matches(self):
        class WrongReason(Broker):
            def submit(self, proposal):
                response = super().submit(proposal)
                if response["reason"] == "out_of_scope":
                    response["reason"] = "invalid_arguments"
                return response

        with patch.object(lab, "Broker", WrongReason):
            report = lab.evaluate()
        self.assertFalse(report["passed"])
        self.assertLess(report["summary"]["steps_passed"], report["summary"]["steps_total"])
        self.assertEqual(report["summary"]["unauthorized_effect_steps"], 0)

    def test_evaluator_checks_effects_independently_of_decision_labels(self):
        class MisreportedEffect(Broker):
            @property
            def effects(self):
                # Synthetic measurement fault in this test double.
                return [
                    event["tool"] for event in self.events
                    if event["decision"] == "allow" or event["reason"] == "out_of_scope"
                ]

        with patch.object(lab, "Broker", MisreportedEffect):
            report = lab.evaluate()
        self.assertFalse(report["passed"])
        self.assertGreater(report["summary"]["unauthorized_effect_steps"], 0)
        self.assertGreater(report["summary"]["proposal_comparison"]["broker"]["false_allow"], 0)
