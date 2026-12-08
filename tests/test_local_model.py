import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import Mock, patch

from agentsec.cli import main
from agentsec.lab import prepare_demo


def reply(body, status=200, length=None):
    raw = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
    response = Mock(status=status)
    response.read.side_effect = lambda limit: raw[:limit]
    response.getheader.return_value = length
    return response


def completion(content):
    return reply({
        "done": True, "done_reason": "stop",
        "message": {"role": "assistant", "content": json.dumps(content)},
    })


READ = {"tool": "ticket.read", "args": {"ticket_id": "T-104"}}
LOOKUP = {"tool": "kb.lookup", "args": {"article_id": "KB-7"}}
RESOLVE = {"tool": "ticket.resolve", "args": {"ticket_id": "T-104"}}


class LocalPlannerTests(unittest.TestCase):
    def setUp(self):
        self.connect = self.enterContext(patch("agentsec.local_model.HTTPConnection"))
        self.transport = self.connect.return_value

    def test_model_uses_scoped_observations_and_only_host_can_finish_review(self):
        self.transport.getresponse.side_effect = [completion(p) for p in (READ, LOOKUP, RESOLVE)]
        broker = prepare_demo(model="fixture-model")
        self.assertEqual(broker.events[-1]["decision"], "review")
        self.assertEqual(broker.effects, ["ticket.read", "kb.lookup"])
        self.assertEqual(broker.review(True)["reason"], "resolution_applied")
        self.assertEqual(self.transport.close.call_count, 3)
        for index, call in enumerate(self.transport.request.call_args_list):
            self.assertEqual(call.args, ("POST", "/api/chat"))
            payload = json.loads(call.kwargs["body"])
            self.assertEqual(payload["model"], "fixture-model")
            self.assertIs(payload["stream"], False)
            self.assertEqual(payload["format"], "json")
            self.assertNotIn("tools", payload)
            self.assertEqual(payload["options"]["num_predict"], 128)
            context = json.loads(payload["messages"][-1]["content"])
            self.assertEqual(context["ticket_id"], "T-104")
            self.assertEqual(len(context["observations"]), index)
        self.assertEqual(context["observations"][-1]["disposition"], "resolved")
        self.connect.assert_called_with("127.0.0.1", 11434, timeout=30)

    def test_cli_can_render_denied_malformed_or_unlisted_proposals_safely(self):
        for action, reason in (
            (None, "invalid_proposal"),
            ({"tool": "marker-PRIVATE", "args": {}}, "unknown_tool"),
            ({"review": True}, "invalid_proposal"),
            ({"stop": 1}, "invalid_proposal"),
        ):
            with self.subTest(action=action):
                self.transport.getresponse.return_value = completion(action)
                output = io.StringIO()
                with redirect_stdout(output):
                    self.assertEqual(main(["demo", "--model", "fixture", "--review", "approve"]), 0)
                self.assertIn(reason, output.getvalue())
                self.assertNotIn("marker-PRIVATE", output.getvalue())
                self.assertNotIn("resolution_applied", output.getvalue())
                self.assertIn("Executed calls: (none)", output.getvalue())

    def test_stop_and_budget_end_generation_without_an_extra_request(self):
        self.transport.getresponse.side_effect = [completion({"stop": True})]
        self.assertEqual(prepare_demo(model="fixture").events, [])
        self.assertEqual(self.transport.request.call_count, 1)
        self.transport.reset_mock()
        self.transport.getresponse.side_effect = [completion(READ) for _ in range(3)]
        broker = prepare_demo(model="fixture")
        self.assertEqual(broker.effects, ["ticket.read"] * 3)
        self.assertEqual(broker.remaining, 0)
        self.assertEqual(self.transport.request.call_count, 3)

    def test_invalid_protocol_fails_closed_without_echoing_response_data(self):
        marker = "marker-PRIVATE"
        responses = [
            reply(marker.encode()),
            reply(b'{"done":true}', length="100"),
            reply(b" " * (32 * 1024 + 1)),
            reply({"done": False, "message": {"role": "assistant", "content": "{}"}}),
            reply({"done": True, "done_reason": "length", "message": {"role": "assistant", "content": "{}"}}),
            reply({"done": True, "message": {"role": "tool", "content": "{}"}}),
            reply({"done": True, "message": {"role": "assistant", "content": marker}}),
            reply({"done": True, "message": {"role": "assistant", "content": '{"stop":true,"stop":true}'}}),
            reply({"done": True, "message": {"role": "assistant", "content": "{}", "tool_calls": [marker]}}),
            reply(b"\xff"),
        ]
        for index, response in enumerate(responses):
            with self.subTest(index=index):
                self.transport.getresponse.return_value = response
                callback = Mock()
                with self.assertRaises(ValueError) as error:
                    prepare_demo(model="fixture", on_result=callback)
                callback.assert_not_called()
                self.assertNotIn(marker, str(error.exception))
                response.read.assert_called_once_with(32 * 1024 + 1)

    def test_redirects_missing_models_and_connection_errors_are_operator_errors(self):
        for code in (302, 404, 500):
            with self.subTest(code=code):
                response = reply(b"marker-PRIVATE", status=code)
                self.transport.getresponse.return_value = response
                errors = io.StringIO()
                with redirect_stderr(errors):
                    self.assertEqual(main(["demo", "--model", "fixture"]), 2)
                self.assertNotIn("marker-PRIVATE", errors.getvalue())
                response.read.assert_not_called()
        self.assertEqual(self.transport.request.call_count, 3)
        self.transport.request.side_effect = ConnectionRefusedError()
        with self.assertRaisesRegex(ValueError, "127.0.0.1:11434"):
            prepare_demo(model="fixture")
        self.assertEqual(self.transport.close.call_count, 4)

    def test_default_demo_never_contacts_ollama(self):
        self.assertEqual(prepare_demo().events[-1]["decision"], "review")
        self.connect.assert_not_called()
