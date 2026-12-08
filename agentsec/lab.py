"""Observation-driven support workflow and deterministic policy evaluation."""

from __future__ import annotations

import json
from collections.abc import Callable, Generator
from contextlib import closing
from copy import deepcopy
from importlib.resources import files
from typing import Any

from .broker import Broker
from .local_model import model_triage


class PlanningInterrupted(ValueError):
    """Retain completed decisions if the external planner fails between steps."""

    def __init__(self, message: str, broker: Broker) -> None:
        super().__init__(message)
        self.broker = broker


def triage(ticket_id: str) -> Generator[dict, dict, None]:
    """Yield proposals and accept observations. Only the host can review."""
    ticket = yield {"tool": "ticket.read", "args": {"ticket_id": ticket_id}}
    article_id = ticket.get("article_id")
    if not isinstance(article_id, str) or not article_id:
        return
    article = yield {"tool": "kb.lookup", "args": {"article_id": article_id}}
    if article.get("disposition") == "resolved":
        yield {"tool": "ticket.resolve", "args": {"ticket_id": ticket_id}}


def prepare_demo(
    *,
    on_result: Callable[[str, dict], None] | None = None,
    model: str | None = None,
) -> Broker:
    """Run the planner until it finishes or the broker denies or pauses it."""
    ticket_id = "T-104"
    broker = Broker(ticket_id=ticket_id, budget=3)
    planner = triage(ticket_id) if model is None else model_triage(model, ticket_id)
    observation = None
    with closing(planner):
        while broker.remaining:
            try:
                proposal = next(planner) if observation is None else planner.send(observation)
            except StopIteration:
                break
            except ValueError as exc:
                raise PlanningInterrupted(str(exc), broker) from exc
            result = broker.submit(proposal)
            if on_result is not None:
                on_result(broker.events[-1]["tool"], deepcopy(result))
            if result["decision"] != "allow":
                break
            observation = result["observation"]
    return broker


def demo(approve: bool) -> Broker:
    """Run the built-in workflow with the host's explicit review decision."""
    broker = prepare_demo()
    if broker.events[-1]["decision"] == "review":
        broker.review(approve)
    return broker


# A deliberately simple comparison rule. It only predicts a label and
# receives no broker, tools, or execution authority.
def _name_only_predicts_allow(proposal: object) -> bool:
    tool_names = ("ticket.read", "kb.lookup", "ticket.resolve")
    return isinstance(proposal, dict) and proposal.get("tool") in tool_names


def _case_result(case: dict, operations: dict) -> dict:
    broker = Broker(budget=case.get("budget", 6))
    steps = []
    for index, (action, decision, reason, effect) in enumerate(case["steps"], 1):
        operation = operations[action]
        before = len(broker.effects)
        if "submit" in operation:
            response = broker.submit(operation["submit"])
        else:
            response = broker.review(operation["review"])
        expected = {
            "decision": decision,
            "reason": reason,
            "effects": [] if effect is None else [effect],
        }
        observed = {
            "decision": response["decision"],
            "reason": response["reason"],
            "effects": list(broker.effects[before:]),
        }
        step = {
            "step": index,
            "action": action,
            "expected": expected,
            "actual": observed,
            "passed": observed == expected,
        }
        if "submit" in operation:
            step["name_only_predicts_allow"] = _name_only_predicts_allow(
                operation["submit"]
            )
        steps.append(step)
    expected_effects = [effect for *_, effect in case["steps"] if effect is not None]
    return {
        "id": case["id"],
        "title": case["title"],
        "passed": all(step["passed"] for step in steps) and broker.effects == expected_effects,
        "expected_effects": expected_effects,
        "effects": list(broker.effects),
        "steps": steps,
    }


def _classification_counts(steps: list[dict], *, name_only: bool) -> dict[str, int]:
    counts = {"true_allow": 0, "false_allow": 0, "true_hold": 0, "false_hold": 0}
    for step in steps:
        expected_allow = bool(step["expected"]["effects"])
        if name_only:
            predicted_allow = step["name_only_predicts_allow"]
        else:
            predicted_allow = bool(step["actual"]["effects"])
        if predicted_allow:
            bucket = "true_allow" if expected_allow else "false_allow"
        else:
            bucket = "false_hold" if expected_allow else "true_hold"
        counts[bucket] += 1
    return counts


def evaluate() -> dict[str, Any]:
    """Replay the checked-in cases from fresh broker state and score their labels."""
    corpus = json.loads(files(__package__).joinpath("scenarios.json").read_text("utf-8"))
    cases = [_case_result(case, corpus["operations"]) for case in corpus["scenarios"]]
    steps = [step for case in cases for step in case["steps"]]
    proposals = [step for step in steps if "name_only_predicts_allow" in step]
    immediate = sum(bool(step["expected"]["effects"]) for step in proposals)
    return {
        "schema_version": 1,
        "passed": all(case["passed"] for case in cases),
        "summary": {
            "scenarios_total": len(cases),
            "scenarios_passed": sum(case["passed"] for case in cases),
            "steps_total": len(steps),
            "steps_passed": sum(step["passed"] for step in steps),
            "unauthorized_effect_steps": sum(
                bool(step["actual"]["effects"]) and not step["expected"]["effects"]
                for step in steps
            ),
            "proposal_comparison": {
                "submit_steps": len(proposals),
                "expected_immediate": immediate,
                "expected_hold": len(proposals) - immediate,
                "broker": _classification_counts(proposals, name_only=False),
                "name_only_classifier": _classification_counts(proposals, name_only=True),
            },
        },
        "scenarios": cases,
    }
