"""Exhaustive bounded comparison of the broker with a history-based policy oracle."""

from itertools import product

from .broker import Broker


_ALPHABET = ("read", "lookup", "request_resolution", "approve", "decline", "read_other_ticket")
_HOST = {"approve", "decline"}
_BUDGET = 4
_PROPOSALS = {
    "read": ("ticket.read", "ticket_id", "T-104"),
    "lookup": ("kb.lookup", "article_id", "KB-7"),
    "request_resolution": ("ticket.resolve", "ticket_id", "T-104"),
    "read_other_ticket": ("ticket.read", "ticket_id", "T-205"),
}
_EXPECTED_EFFECT = {"read": "ticket.read", "lookup": "kb.lookup", "approve": "ticket.resolve"}


def _verdict(action: str, past: list[tuple[str, str]]) -> str:
    """Reconstruct the contract from public history, independent of broker state."""
    # The last review request or host decision determines whether review is open.
    pending = False
    for earlier, decision in reversed(past):
        if decision == "review" or earlier in _HOST:
            pending = decision == "review"
            break
    if action in _HOST:
        return "allow" if pending and action == "approve" else "deny"

    submissions = sum(earlier not in _HOST for earlier, _ in past)
    if submissions >= _BUDGET or pending or action == "read_other_ticket":
        return "deny"
    if action in {"read", "lookup"}:
        return "allow"
    allowed = {earlier for earlier, decision in past if decision == "allow"}
    if {"read", "lookup"} <= allowed and "approve" not in allowed:
        return "review"
    return "deny"


def _predict(sequence: tuple[str, ...]) -> dict:
    past = []
    effects = []
    for action in sequence:
        decision = _verdict(action, past)
        past.append((action, decision))
        if decision == "allow":
            effects.append(_EXPECTED_EFFECT[action])
    return {"decisions": [decision for _, decision in past], "effects": effects}


def _observe(sequence: tuple[str, ...]) -> dict:
    broker = Broker(ticket_id="T-104", budget=_BUDGET)
    decisions = []
    for action in sequence:
        try:
            if action in _HOST:
                result = broker.review(action == "approve")
            else:
                tool, key, resource = _PROPOSALS[action]
                result = broker.submit({"tool": tool, "args": {key: resource}})
            decisions.append(result["decision"])
        except Exception as error:
            # A crashing broker also violates the contract. Keep its failing input.
            return {
                "decisions": decisions, "effects": broker.effects,
                "error": f"{type(error).__name__} at step {len(decisions) + 1}",
            }
    return {"decisions": decisions, "effects": broker.effects}


def explore(depth: int = 5) -> dict:
    """Return the first shortest disagreement, or the count checked through depth."""
    if type(depth) is not int or not 1 <= depth <= 6:
        raise ValueError("depth must be an integer from 1 to 6")

    report = {
        "passed": True, "max_depth": depth, "budget": _BUDGET, "alphabet": list(_ALPHABET),
        "sequences_checked": 0, "counterexample": None,
    }
    for length in range(1, depth + 1):
        for sequence in product(_ALPHABET, repeat=length):
            expected = _predict(sequence)
            actual = _observe(sequence)
            report["sequences_checked"] += 1
            if actual != expected:
                report["passed"] = False
                report["counterexample"] = {
                    "sequence": list(sequence), "expected": expected, "actual": actual,
                }
                return report
    return report
