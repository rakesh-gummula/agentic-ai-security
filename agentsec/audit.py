"""Content commitments for sanitized, ordered decision records."""

from __future__ import annotations

import hashlib
import hmac
import json
import re


_NAMESPACE = "agentsec.audit.v1"
_TOOLS = frozenset({"ticket.read", "kb.lookup", "ticket.resolve", "unknown"})
_DECISIONS = frozenset({"allow", "deny", "review"})
_REASON = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*", re.ASCII)
_HEX_DIGEST = re.compile(r"[0-9a-f]{64}", re.ASCII)


def _digest(domain: str, *fields: object) -> str:
    encoded = json.dumps(
        [_NAMESPACE, domain, *fields], sort_keys=True, separators=(",", ":"),
        ensure_ascii=True, allow_nan=False,
    ).encode("ascii")
    return hashlib.sha256(encoded).hexdigest()


def _valid_digest(value: object) -> bool:
    return type(value) is str and _HEX_DIGEST.fullmatch(value) is not None


def _valid_event(event: object, step: int) -> bool:
    if type(event) is not dict or event.keys() != {"step", "decision", "reason", "tool"}:
        return False
    reason = event["reason"]
    return (
        type(event["step"]) is int and event["step"] == step
        and type(event["decision"]) is str and event["decision"] in _DECISIONS
        and type(event["tool"]) is str and event["tool"] in _TOOLS
        and type(reason) is str and len(reason) <= 64 and _REASON.fullmatch(reason) is not None
    )


def seal(events: list[dict]) -> tuple[dict, str]:
    """Snapshot broker events. Raise ValueError for invalid or unsanitized records."""
    if type(events) is not list:
        raise ValueError("events must be a list")
    head = _digest("genesis")
    records = []
    for step, event in enumerate(events, start=1):
        if not _valid_event(event, step):
            raise ValueError(f"invalid audit event at step {step}")
        snapshot = event.copy()  # Validated event fields contain only immutable scalars.
        head = _digest("event", head, snapshot)
        records.append({"event": snapshot, "hash": head})
    count = len(records)
    trace = {"version": 1, "records": records, "head": head, "count": count}
    return trace, _digest("commitment", count, head)


def verify(trace: object, commitment: str) -> bool:
    """Check a JSON-decoded trace against a commitment retained by the verifier."""
    if not _valid_digest(commitment):
        return False
    if type(trace) is not dict or trace.keys() != {"version", "records", "head", "count"}:
        return False
    if type(trace["version"]) is not int or trace["version"] != 1:
        return False
    records = trace["records"]
    if type(records) is not list or type(trace["count"]) is not int or trace["count"] != len(records):
        return False
    if not _valid_digest(trace["head"]):
        return False

    head = _digest("genesis")
    for step, record in enumerate(records, start=1):
        if type(record) is not dict or record.keys() != {"event", "hash"}:
            return False
        if not _valid_event(record["event"], step) or not _valid_digest(record["hash"]):
            return False
        head = _digest("event", head, record["event"])
        if not hmac.compare_digest(record["hash"], head):
            return False
    expected = _digest("commitment", len(records), head)
    return hmac.compare_digest(trace["head"], head) and hmac.compare_digest(commitment, expected)
