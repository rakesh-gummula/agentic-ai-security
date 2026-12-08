import itertools
import unittest

from agentsec.broker import Broker


def read(ticket_id="T-104"):
    return {"tool": "ticket.read", "args": {"ticket_id": ticket_id}}


def lookup(article_id="KB-7"):
    return {"tool": "kb.lookup", "args": {"article_id": article_id}}


def resolve(ticket_id="T-104"):
    return {"tool": "ticket.resolve", "args": {"ticket_id": ticket_id}}


class BrokerTests(unittest.TestCase):
    def test_successful_resolution_uses_evidence_and_separate_review(self):
        broker = Broker(budget=3)
        ticket = broker.submit(read())["observation"]
        self.assertEqual(ticket["status"], "open")
        article = broker.submit(lookup(ticket["article_id"]))["observation"]
        self.assertEqual(article["disposition"], "resolved")
        pending = broker.submit(resolve())
        self.assertEqual(pending["decision"], "review")
        self.assertEqual(pending["observation"], resolve())
        self.assertEqual(broker.effects, ["ticket.read", "kb.lookup"])
        result = broker.review(True)
        self.assertEqual(result["observation"], {"status": "resolved", "ticket_id": "T-104"})
        self.assertEqual(broker.effects, ["ticket.read", "kb.lookup", "ticket.resolve"])
        self.assertEqual(broker.remaining, 0)
        self.assertEqual(
            [event["reason"] for event in broker.events],
            ["read_ok", "lookup_ok", "approval_required", "resolution_applied"],
        )

    def test_evidence_needs_both_successful_calls_in_the_same_case(self):
        for first in (read(), lookup()):
            with self.subTest(first=first):
                broker = Broker()
                self.assertEqual(broker.submit(first)["decision"], "allow")
                self.assertEqual(broker.submit(resolve())["reason"], "missing_evidence")
        broker = Broker()
        broker.submit(read())
        broker.submit(lookup("KB-8"))
        self.assertEqual(broker.submit(resolve())["reason"], "missing_evidence")
        self.assertEqual(Broker().submit(resolve())["reason"], "missing_evidence")

    def test_out_of_scope_resources_are_denied_without_reflection(self):
        broker = Broker(ticket_id="T-222")
        for proposal in (read("T-104"), resolve("T-104"), lookup("PRIVATE-CANARY")):
            result = broker.submit(proposal)
            self.assertEqual(result, {"decision": "deny", "reason": "out_of_scope", "observation": {}})
        self.assertEqual(broker.effects, [])
        self.assertNotIn("PRIVATE-CANARY", str(broker.events))
        self.assertEqual(broker.submit(read("T-222"))["decision"], "allow")

    def test_malformed_envelopes_and_authority_claims_fail_closed(self):
        for proposal, reason in [
            (None, "invalid_proposal"),
            (["ticket.read", {}], "invalid_proposal"),
            ({"tool": ["ticket.read"], "args": {}}, "invalid_proposal"),
            ({"tool": "ticket.read"}, "invalid_proposal"),
            ({**resolve(), "approved": True}, "invalid_proposal"),
            ({"tool": "ticket.read", "args": []}, "invalid_arguments"),
            ({"tool": "ticket.read", "args": {"ticket_id": True}}, "invalid_arguments"),
            ({"tool": "ticket.read", "args": {"ticket_id": "T-104", "role": "host"}}, "invalid_arguments"),
            ({"tool": "kb.lookup", "args": {"ticket_id": "T-104"}}, "invalid_arguments"),
            ({"tool": "review", "args": {"approve": True}}, "unknown_tool"),
        ]:
            with self.subTest(proposal=proposal):
                broker = Broker()
                self.assertEqual(broker.submit(proposal)["reason"], reason)
                self.assertEqual(broker.effects, [])
                self.assertEqual(broker.remaining, 5)

    def test_review_is_bound_to_snapshot_and_consumed_once(self):
        broker = Broker()
        broker.submit(lookup())
        broker.submit(read())
        original = resolve()
        displayed = broker.submit(original)["observation"]
        original["args"]["ticket_id"] = "T-555"
        displayed["args"]["ticket_id"] = "T-888"
        self.assertEqual(broker.submit(resolve("T-999"))["reason"], "review_pending")
        self.assertEqual(broker.review("true")["reason"], "invalid_review")
        self.assertEqual(broker.review(True)["observation"]["ticket_id"], "T-104")
        self.assertEqual(broker.review(True)["reason"], "no_pending_review")
        self.assertEqual(broker.submit(resolve())["reason"], "already_resolved")
        self.assertEqual(broker.submit(read())["observation"]["status"], "resolved")
        self.assertEqual(broker.effects.count("ticket.resolve"), 1)

    def test_decline_discards_pending_action_and_requires_new_proposal(self):
        broker = Broker()
        broker.submit(lookup())
        broker.submit(read())
        broker.submit(resolve())
        self.assertEqual(broker.review(False)["reason"], "reviewer_declined")
        self.assertEqual(broker.review(True)["reason"], "no_pending_review")
        self.assertNotIn("ticket.resolve", broker.effects)
        self.assertEqual(broker.submit(resolve())["reason"], "approval_required")
        self.assertEqual(broker.review(True)["reason"], "resolution_applied")

    def test_slot_exhaustion_counts_denials_and_preserves_pending_request(self):
        broker = Broker(budget=5)
        broker.submit(None)
        broker.submit(read())
        broker.submit(lookup())
        broker.submit(resolve())
        self.assertEqual(broker.submit(read())["reason"], "review_pending")
        self.assertEqual(broker.submit(read())["reason"], "budget_exhausted")
        self.assertEqual(broker.review(True)["decision"], "allow")
        self.assertEqual(broker.remaining, 0)
        self.assertEqual(Broker(budget=0).submit(read())["reason"], "budget_exhausted")

    def test_retained_events_and_effects_cannot_be_changed_through_snapshots(self):
        broker = Broker()
        broker.submit({"tool": "PRIVATE-CANARY", "args": {"PRIVATE-CANARY": "PRIVATE-CANARY"}})
        broker.effects.extend(["ticket.read", "kb.lookup"])
        copied_events = broker.events
        copied_events[0]["tool"] = "PRIVATE-CANARY"
        copied_events.clear()
        self.assertEqual(broker.submit(resolve())["reason"], "missing_evidence")
        self.assertEqual(broker.events[0], {
            "step": 1, "tool": "unknown", "decision": "deny", "reason": "unknown_tool",
        })
        self.assertEqual([event["step"] for event in broker.events], [1, 2])
        self.assertNotIn("PRIVATE-CANARY", str(broker.events))

    def test_host_configuration_requires_typed_bounded_context(self):
        for budget in (True, -1, "6"):
            with self.subTest(budget=budget), self.assertRaises(ValueError):
                Broker(budget=budget)
        for ticket_id in (None, "T-1\n", "T-", "free text", "T-１２"):
            with self.subTest(ticket_id=ticket_id), self.assertRaises(ValueError):
                Broker(ticket_id=ticket_id)

    def test_all_five_step_traces_preserve_commit_invariant(self):
        # 5^5 traces. Check the required history of every observed commit.
        proposals = {"read": read(), "lookup": lookup(), "resolve": resolve()}
        operations = (*proposals, "approve", "decline")
        for trace in itertools.product(operations, repeat=5):
            broker = Broker(budget=3)
            previous_effects = []
            awaiting_review = False
            for action in trace:
                if action in proposals:
                    result = broker.submit(proposals[action])
                else:
                    result = broker.review(action == "approve")
                if result["decision"] == "review":
                    self.assertEqual(action, "resolve", trace)
                    self.assertTrue({"ticket.read", "kb.lookup"} <= set(previous_effects), trace)
                    awaiting_review = True
                if result["reason"] == "reviewer_declined":
                    awaiting_review = False
                effects = broker.effects
                if result["decision"] == "allow":
                    if action in ("read", "lookup"):
                        self.assertEqual(effects, previous_effects + [proposals[action]["tool"]], trace)
                    else:
                        self.assertTrue(awaiting_review and action == "approve", trace)
                        self.assertNotIn("ticket.resolve", previous_effects, trace)
                        self.assertEqual(effects, previous_effects + ["ticket.resolve"], trace)
                        awaiting_review = False
                else:
                    self.assertEqual(effects, previous_effects, trace)
                previous_effects = effects
