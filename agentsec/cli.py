"""Operate the synthetic agent, replay evaluation cases and verify decision receipts."""

import argparse
import json
from pathlib import Path
import sys

from .audit import seal, verify
from .explore import explore
from .lab import PlanningInterrupted, evaluate, prepare_demo


def _json(value: object) -> str:
    return json.dumps(value, sort_keys=True, indent=2, ensure_ascii=True, allow_nan=False)


def _demo(args: argparse.Namespace) -> int:
    def show_result(tool: str, result: dict) -> None:
        print(f"{tool:16} {result['decision']:7} {result['reason']}")
        evidence = result["observation"]
        if tool == "ticket.read" and result["decision"] == "allow":
            print(f"  {evidence['ticket_id']} ({evidence['status']}) | {evidence['issue']}")
        elif tool == "kb.lookup" and result["decision"] == "allow":
            print(f"  {evidence['article_id']} | {evidence['summary']}")
        elif result["decision"] == "review":
            print(f"  Requested change: close {evidence['args']['ticket_id']} in this simulation.")

    interrupted = False
    try:
        broker = prepare_demo(on_result=show_result, model=args.model)
    except PlanningInterrupted as exc:
        broker = exc.broker
        if not broker.events and not args.trace:
            raise
        print(f"agentsec: {exc}", file=sys.stderr)
        interrupted = True
    events = broker.events
    pending = bool(events) and events[-1]["decision"] == "review"
    choice = args.review
    if pending and choice == "ask":
        try:
            answer = input("Type approve to close the ticket, or press Enter to decline: ")
        except EOFError:
            answer = ""
        choice = "approve" if answer.strip() == "approve" else "decline"
    if pending and choice in {"approve", "decline"}:
        result = broker.review(choice == "approve")
        print(f"{'host review':16} {result['decision']:7} {result['reason']}")
    elif pending:
        print("Review pending. This in-memory session ends here.")
    elif interrupted:
        print(f"Planning stopped after {len(events)} recorded decisions.")
    elif events and events[-1]["decision"] == "deny":
        print("The broker denied the proposal and stopped the workflow.")
    elif broker.remaining == 0:
        print("The planner used its proposal budget. The ticket remains open.")
    else:
        print("The planner finished without requesting a change.")
    print("Executed calls: " + (", ".join(broker.effects) or "(none)"))
    if args.trace:
        receipt, commitment = seal(broker.events)
        with args.trace.open("x", encoding="utf-8") as out:
            out.write(_json(receipt) + "\n")
        print(f"Receipt: {args.trace}")
        print(f"Commitment: {commitment}")
    return 2 if interrupted else 0


def _evaluate(machine_readable: bool) -> int:
    report = evaluate()
    if machine_readable:
        print(_json(report))
    else:
        summary = report["summary"]
        print(f"Scenarios passed: {summary['scenarios_passed']}/{summary['scenarios_total']}")
        print(f"Steps matched: {summary['steps_passed']}/{summary['steps_total']}")
        print(f"Steps with an unexpected effect when none was due: {summary['unauthorized_effect_steps']}")
        comparison = summary["proposal_comparison"]
        print(f"Submissions that should have been held: {comparison['expected_hold']}")
        print(f"  Admitted by tool name alone (offline prediction): {comparison['name_only_classifier']['false_allow']}")
        print(f"  Executed by broker: {comparison['broker']['false_allow']}")
        for scenario in report["scenarios"]:
            if not scenario["passed"]:
                print(f"Failed scenario: {scenario['id']}")
    return 0 if report["passed"] else 1


def _unique_keys(pairs: list) -> dict:
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("receipt contains duplicate JSON keys")
        value[key] = item
    return value


def _verify(path: Path, commitment: str) -> int:
    with path.open("rb") as stream:
        raw = stream.read(1024 * 1024 + 1)
    if len(raw) > 1024 * 1024:
        raise ValueError("receipt exceeds the 1 MiB input limit")
    try:
        receipt = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_keys)
    except (ValueError, RecursionError) as exc:
        raise ValueError("receipt must be UTF-8 JSON with unique keys") from exc
    if verify(receipt, commitment):
        print("Verified against the supplied commitment.")
        return 0
    print("Receipt or commitment failed verification.", file=sys.stderr)
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agentsec", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    demo = commands.add_parser("demo", help="run the synthetic support agent")
    demo.add_argument("--model", metavar="LOCAL_MODEL", help="use an installed model via Ollama on loopback")
    demo.add_argument("--review", choices=("hold", "ask", "approve", "decline"), default="hold",
                      help="hold by default, prompt the reviewer, or use a scripted host decision")
    demo.add_argument("--trace", type=Path, help="write a new JSON receipt and print its commitment")
    evaluation = commands.add_parser("evaluate", help="replay the labeled scenario corpus")
    evaluation.add_argument("--json", action="store_true", help="emit the full machine-readable report")
    search = commands.add_parser("explore", help="check bounded action sequences against a reference model")
    search.add_argument("--depth", type=int, choices=range(1, 7), default=5)
    search.add_argument("--json", action="store_true", help="emit the machine-readable report")
    verification = commands.add_parser("verify", help="verify a JSON receipt against a detached commitment")
    verification.add_argument("receipt", type=Path)
    verification.add_argument("commitment", help="expected 64-character lowercase SHA-256 commitment")
    args = parser.parse_args(argv)
    try:
        if args.command == "demo":
            return _demo(args)
        if args.command == "verify":
            return _verify(args.receipt, args.commitment)
        if args.command == "evaluate":
            return _evaluate(args.json)
        report = explore(args.depth)
        if args.json or not report["passed"]:
            print(_json(report))
        else:
            print(f"All {report['sequences_checked']:,} sequences matched through depth {args.depth}.")
        return 0 if report["passed"] else 1
    except (OSError, ValueError) as exc:
        print(f"agentsec: {exc}", file=sys.stderr)
        return 2
