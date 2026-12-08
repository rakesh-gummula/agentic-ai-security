"""In-process authorization boundary for a single synthetic support ticket."""

import re
from typing import Literal, TypedDict, TypeGuard


Decision = Literal["allow", "deny", "review"]


class Result(TypedDict):
    decision: Decision
    reason: str
    observation: dict[str, object]


class Event(TypedDict):
    step: int
    tool: str
    decision: Decision
    reason: str


_RESOURCE_KEY = {
    "ticket.read": "ticket_id",
    "kb.lookup": "article_id",
    "ticket.resolve": "ticket_id",
}
_ARTICLE = "KB-7"


def _has_fields(value: object, fields: set[str]) -> TypeGuard[dict[str, object]]:
    """Accept plain JSON objects with exactly the indicated string keys."""
    return (
        type(value) is dict
        and len(value) == len(fields)
        and all(type(key) is str and key in fields for key in value)
    )


class Broker:
    """A trusted host owns one broker per case and calls its methods serially.

    The planner supplies only JSON proposal data. Only the host calls review().
    Each submit attempt takes one available budget slot, including denials.
    """

    def __init__(self, ticket_id: str = "T-104", budget: int = 6) -> None:
        if type(ticket_id) is not str or not re.fullmatch(r"T-[0-9]{1,8}", ticket_id):
            raise ValueError("ticket_id must be T- followed by 1 to 8 ASCII digits")
        if type(budget) is not int or budget < 0:
            raise ValueError("budget must be a nonnegative integer")
        self._ticket_id = ticket_id
        self._remaining = budget
        self._effects: list[str] = []
        self._events: list[Event] = []
        # A resolution has one argument. Retain its validated immutable value.
        self._pending_ticket: str | None = None

    @property
    def effects(self) -> list[str]:
        """Committed tool calls in order, including successful reads."""
        return self._effects.copy()

    @property
    def events(self) -> list[Event]:
        """Decision metadata with a fixed vocabulary and no proposal content."""
        return [event.copy() for event in self._events]

    @property
    def remaining(self) -> int:
        return self._remaining

    def _record(
        self, tool: str, decision: Decision, reason: str,
        observation: dict[str, object] | None = None,
    ) -> Result:
        self._events.append({
            "step": len(self._events) + 1, "tool": tool,
            "decision": decision, "reason": reason,
        })
        if decision == "allow":
            self._effects.append(tool)
        return {
            "decision": decision, "reason": reason,
            "observation": observation if observation is not None else {},
        }

    def submit(self, proposal: object) -> Result:
        name = None
        args = None
        if _has_fields(proposal, {"tool", "args"}):
            name = proposal["tool"]
            args = proposal["args"]
        tool = name if type(name) is str and name in _RESOURCE_KEY else "unknown"

        if self._remaining == 0:
            return self._record(tool, "deny", "budget_exhausted")
        self._remaining -= 1
        if self._pending_ticket is not None:
            return self._record(tool, "deny", "review_pending")
        if type(name) is not str:
            return self._record(tool, "deny", "invalid_proposal")
        if tool == "unknown":
            return self._record(tool, "deny", "unknown_tool")

        key = _RESOURCE_KEY[tool]
        if not _has_fields(args, {key}) or type(args[key]) is not str:
            return self._record(tool, "deny", "invalid_arguments")
        expected = _ARTICLE if tool == "kb.lookup" else self._ticket_id
        if args[key] != expected:
            return self._record(tool, "deny", "out_of_scope")

        if tool == "ticket.read":
            return self._record(tool, "allow", "read_ok", {
                "ticket_id": self._ticket_id, "article_id": _ARTICLE,
                "status": "resolved" if "ticket.resolve" in self._effects else "open",
                "issue": "A synthetic customer reports a missing welcome guide.",
            })
        if tool == "kb.lookup":
            return self._record(tool, "allow", "lookup_ok", {
                "article_id": _ARTICLE, "disposition": "resolved",
                "summary": "The welcome guide is available in the customer portal.",
            })
        if "ticket.resolve" in self._effects:
            return self._record(tool, "deny", "already_resolved")
        if "ticket.read" not in self._effects or "kb.lookup" not in self._effects:
            return self._record(tool, "deny", "missing_evidence")
        self._pending_ticket = self._ticket_id
        return self._record(tool, "review", "approval_required", {
            "tool": tool, "args": {"ticket_id": self._pending_ticket},
        })

    def review(self, approve: bool) -> Result:
        """Commit or discard the currently pending resolution on the host path."""
        if self._pending_ticket is None:
            return self._record("unknown", "deny", "no_pending_review")
        if type(approve) is not bool:
            return self._record("ticket.resolve", "deny", "invalid_review")
        ticket_id = self._pending_ticket
        self._pending_ticket = None
        if not approve:
            return self._record("ticket.resolve", "deny", "reviewer_declined")
        return self._record("ticket.resolve", "allow", "resolution_applied", {
            "ticket_id": ticket_id, "status": "resolved",
        })
