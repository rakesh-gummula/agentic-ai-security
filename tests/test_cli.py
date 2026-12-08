"""User-facing workflows and regression checks for the published evidence."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from agentsec.audit import seal
from agentsec.cli import main
from agentsec.explore import explore
from agentsec.lab import demo, evaluate


ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
APPROVED_COMMITMENT = "58fa650e98861086576acf7a1b1acdfb6f17ef637afa01b0ee7213c1eeacba7e"


def run(*args):
    output, errors = StringIO(), StringIO()
    with redirect_stdout(output), redirect_stderr(errors):
        code = main(list(args))
    return code, output.getvalue(), errors.getvalue()


class PublicWorkflowTests(unittest.TestCase):
    def test_reference_results_and_published_receipt_reproduce(self):
        self.assertEqual(evaluate(), json.loads((RESULTS / "evaluation.json").read_text()))
        self.assertEqual(explore(), json.loads((RESULTS / "exploration.json").read_text()))
        receipt, digest = seal(demo(True).events)
        self.assertEqual(receipt, json.loads((RESULTS / "approved.trace.json").read_text()))
        self.assertEqual(digest, APPROVED_COMMITMENT)
        self.assertIn(digest, (ROOT / "README.md").read_text(encoding="utf-8"))

    def test_interactive_review_requires_explicit_approval_and_handles_closed_stdin(self):
        for answer, reason in [("approve", "resolution_applied"), ("", "reviewer_declined"),
                               ("yes", "reviewer_declined")]:
            with self.subTest(answer=answer), patch("builtins.input", return_value=answer):
                code, output, _ = run("demo", "--review", "ask")
                self.assertEqual(code, 0)
                self.assertIn(reason, output)
        with patch("builtins.input", side_effect=EOFError):
            self.assertIn("reviewer_declined", run("demo", "--review", "ask")[1])
        self.assertIn("Review pending", run("demo")[1])

    def test_receipt_round_trip_tampering_and_existing_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "run.json"
            args = ("demo", "--review", "decline", "--trace", str(path))
            code, output, _ = run(*args)
            self.assertEqual(code, 0)
            digest = output.split("Commitment: ")[-1].strip()
            self.assertEqual(run("verify", str(path), digest)[0], 0)
            original = path.read_bytes()
            self.assertEqual(run(*args)[0], 2)
            self.assertEqual(path.read_bytes(), original)
            trace = json.loads(original)
            trace["records"].pop()
            path.write_text(json.dumps(trace))
            self.assertEqual(run("verify", str(path), digest)[0], 1)

    def test_verify_rejects_ambiguous_or_unreadable_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "input.json"
            self.assertEqual(run("verify", str(path), APPROVED_COMMITMENT)[0], 2)
            for raw in [b'{"count":4,"count":0}', b'{}' * 600000, b'\xff', b'{']:
                with self.subTest(length=len(raw)):
                    path.write_bytes(raw)
                    self.assertEqual(run("verify", str(path), APPROVED_COMMITMENT)[0], 2)
            self.assertEqual(run("verify", str(RESULTS / "approved.trace.json"), "0" * 64)[0], 1)

    def test_model_failure_preserves_an_earlier_read_in_requested_trace(self):
        read = {"tool": "ticket.read", "args": {"ticket_id": "T-104"}}
        with tempfile.TemporaryDirectory() as tmp, patch(
            "agentsec.local_model._request", side_effect=[read, ValueError("Inference interrupted.")]
        ):
            path = Path(tmp) / "partial.json"
            code, output, errors = run("demo", "--model", "fixture", "--review", "approve", "--trace", str(path))
            self.assertEqual(code, 2)
            self.assertIn("Inference interrupted", errors)
            self.assertIn("Executed calls: ticket.read", output)
            self.assertEqual(json.loads(path.read_text())["count"], 1)
            digest = output.split("Commitment: ")[-1].strip()
            self.assertEqual(run("verify", str(path), digest)[0], 0)
