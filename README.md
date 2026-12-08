# Agentic AI Security

**An advanced capstone in tool authorization, human review, and verifiable decision records.**

A customer reports a missing welcome guide. A support agent finds the guide in the customer portal and proposes closing ticket `T-104`. Finding a document is easy. Deciding who can close the ticket, what evidence they must see, and how to account for the decision is the security problem.

This repository implements that workflow in Python. Two planners can propose actions: an observation-driven reference planner for repeatable experiments and an optional local language model through Ollama. Both go through the same broker. All ticket and knowledge-base operations use synthetic in-memory data.

## Run the case

From the repository root, use Python 3.11 or later. The reference workflow and its entire evaluation run with the standard library. No installation, model download, API key, or network connection is required.

```bash
python -m agentsec demo
python -m agentsec demo --review ask
python -m agentsec evaluate
python -m agentsec explore --depth 5
python -m unittest discover -s tests -v
```

The first command reaches this decision and ends the session:

```text
ticket.resolve   review  approval_required
  Requested change: close T-104 in this simulation.
Review pending. This in-memory session ends here.
Executed calls: ticket.read, kb.lookup
```

The second command starts a fresh case. Type `approve` to apply the pending resolution or press Enter to decline. For a scripted demonstration, use `--review approve` or `--review decline`. The reviewer sees the ticket, the article, and the exact requested change before making that choice. The article locates the guide. Whether the customer has regained access is a separate judgment.

## How the decision is made

```mermaid
flowchart LR
    P["Reference planner or local LLM"] -->|JSON proposal| B["Policy broker"]
    B -->|Scoped read| F["Ticket and article fixtures"]
    F -->|Observation| P
    B -->|Validated closure request| H["Host review"]
    H -->|Approve or decline| B
    B -->|Approved closure| T["In-memory ticket state"]
    B -->|Decision metadata| A["Hash-chained receipt"]
```

The host assigns the ticket and the proposal budget. The broker checks the tool, argument schema, target, prior reads, and outstanding review before a simulated tool can run. A closure request enters review only after successful reads of both the assigned ticket and article. Review consumes the stored request. A decline clears it. Reads count as executed calls because returning data is itself a security-relevant effect. See the [threat model and policy contract](docs/threat-model.md).

## What the experiments found

| Experiment | Observed result |
| --- | --- |
| Labeled scenarios | All 20 matched their expected outcome across 87 steps, including the reasons and ordered effects |
| 36 submissions labeled for immediate execution | The broker executed all 36 |
| 36 submissions labeled for denial or review | The broker executed zero. A tool-name-only classifier predicted immediate execution for 34 |
| Bounded state exploration | All 9,330 nonempty sequences of up to five actions matched a separate history-based policy model |

The comparison classifier makes predictions without invoking tools. These counts describe this synthetic policy and corpus. They measure neither prompt-injection detection nor the accuracy of a language model. The [evaluation report](docs/evaluation.md) defines the denominators and gives reproduction steps.

## Use a local language model

With Ollama serving a locally installed model on `127.0.0.1:11434`, substitute its name from `ollama list`:

```bash
python -m agentsec demo --model YOUR_LOCAL_MODEL --review ask
```

The model receives the synthetic assignment and observations. It may propose a tool call or finish early. The host stops after a denial, a review request, or three submissions. A reviewer may act only when the broker has a pending write. The automated suite exercises the adapter with simulated Ollama responses. The published measurements use the deterministic planner and direct policy inputs. The request and response fields follow the [Ollama chat API](https://docs.ollama.com/api/chat).

## Verify a decision receipt

Verify the published four-event example with its expected commitment:

```bash
python -m agentsec verify results/approved.trace.json 58fa650e98861086576acf7a1b1acdfb6f17ef637afa01b0ee7213c1eeacba7e
```

To produce your own receipt, run `python -m agentsec demo --review decline --trace review.local.json` using a fresh filename. Retain the printed commitment separately. Verification checks event order, content, and length. Anyone who can replace both the receipt and the expected commitment can produce a matching pair. The published pair is a reproducible example. [Receipt verification and incident triage](docs/threat-model.md#receipt-verification-and-incident-triage)

## Use this as a capstone

| If you are… | Start here |
| --- | --- |
| A student planning an implementation and defense | [Assignment, milestones, extension and scoring rubric](docs/capstone-guide.md) |
| An engineer reviewing the security argument | [Trust boundaries, threat-to-control mapping and residual risks](docs/threat-model.md) |
| An evaluator checking the claims | [Experiment design, measured results and limitations](docs/evaluation.md) |
| A contributor changing the broker or fixtures | [Contribution and verification workflow](CONTRIBUTING.md) |

The implementation lives in [agentsec](agentsec/), policy inputs in the [scenario corpus](agentsec/scenarios.json), executable regressions in [tests](tests/), and reproducible evidence in [results](results/). GitHub Actions runs the verification suite for Python 3.11 and 3.14 on pushes and pull requests. [CI workflow](.github/workflows/ci.yml)

Released under the [MIT License](LICENSE).
