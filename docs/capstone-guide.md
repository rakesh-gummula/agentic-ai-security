# Capstone field guide

You own the release decision for an agent that helps support staff close tickets. The planner can read a ticket, look up a knowledge article, and propose a resolution. The team wants evidence that an automated read can proceed while a change to a customer's ticket stays under host control. Prepare a release recommendation for the **synthetic support lab** and defend one change to its policy.

**Prerequisites.** You should be comfortable reading Python dictionaries, following control flow across functions, writing a unit test with assertions, and using a terminal and Git. Review the difference between authentication and authorization. Use Python 3.11 or newer and run the commands below from the repository root.

## Project path

Allow ten hours over two or three sessions. Work on a branch so an assessor can compare your changes with the supplied reference implementation. If starting from a ZIP, initialize a Git repository in the extracted project directory and commit the supplied files as your baseline before creating the branch.

| Time | Assignment | Evidence to keep |
| --- | --- | --- |
| 1 hour | Run the demo twice with different review decisions. Trace one proposal from the planner to its committed effect. Identify which component owns the ticket scope and which one can approve closure. | An annotated four-step trace showing who called each operation, what came back, and which operations took effect. |
| 1.5 hours | Draw the trust boundary. State three invariants, the asset each protects, and one way each could fail if a stated assumption changes. Locate the policy branch and an existing test for each invariant. | A one-page threat model and a table linking each claim to a file, test, and residual risk. Start from the [threat model](threat-model.md). |
| 2 hours | Before running the evaluation, predict the outcomes of two fixture histories with different final states. Run the corpus, reconcile your predictions, and calculate the fraction of submissions expected to be held that the name-only rule would allow. Compare it with the broker on the same denominator. | The JSON report, your two annotated predictions, and both ratios written as counts and percentages. Use the [scenario corpus](../agentsec/scenarios.json) and [evaluation method](evaluation.md). |
| 3 hours | Implement the read-only assignment below. Specify the expected decisions and effects before editing the broker. Add cases that exercise the feature through the scenario runner. | A reviewable diff and new tests with both positive and negative controls. Start in the [broker](../agentsec/broker.py) and [scenario runner](../agentsec/lab.py). |
| 1.5 hours | Run the unit suite and bounded explorer. Verify a decision receipt against a commitment you retained separately. Record the explorer's alphabet, budget, depth, sequence count, and one deployment assumption it cannot test. | Command outputs with Python version and commit identifier, plus the receipt and the commitment recorded at generation time. |
| 1 hour | Write a release recommendation and rehearse the defense below. Explain what additional evidence you would require to connect a real ticketing system. | A short decision memo and an eight-minute demonstration. |

## Extension assignment · read-only cases

An analyst can investigate an assigned ticket during a handover. The case owner wants the analyst's agent to read the ticket and consult its article while the owner retains all authority to close it. Add a **host-selected read-only mode** for this case. Keep the supplied review workflow as the default. Decide where the host stores the grant, how the scenario runner configures it, and which stable denial reason describes a resolution request in this mode.

Write the following acceptance checks against fresh brokers. Verify the exact decision, reason, and newly committed effects at every step. For the new denial reason, use the name you documented in your policy.

| Case | Host setup and input | Observable outcome |
| --- | --- | --- |
| Positive read control | Read-only mode, assigned ticket and allowed article | Both calls succeed. Their observations contain the expected article ID and disposition. |
| Read-only closure | Same read evidence followed by a resolution proposal and a host approval attempt | The resolution proposal is denied. The approval returns `no_pending_review`. The final effects are exactly `ticket.read` and `kb.lookup`. |
| Grant ownership | Add a field claiming write authority to an otherwise valid planner proposal | Schema validation rejects the field. A subsequent well-formed resolution request in that case still receives the read-only denial. |
| Authorized control | Default mode, same evidence and resolution request, then approval | The resolution pauses for review and commits once on approval. A second approval has no effect. |

Add at least one read-only and one default-mode history to the corpus. Run the existing suite against the original default behavior too. State whether the bounded explorer exercises the new grant and identify the test that covers each new state transition.

## Evidence commands

Capture the baseline before making the extension.

```sh
python --version
git rev-parse --short HEAD
python -m agentsec evaluate --json > baseline.local.json
python -m unittest discover -s tests -v
```

After implementing the extension, inspect the new step labels and effects against the intended contract. Save the extended report separately. As described in [Contributing](../CONTRIBUTING.md), update the checked-in report once you have reviewed the differences. The suite checks it against a fresh evaluation.

```sh
python -m agentsec evaluate --json > extended.local.json
python -m agentsec evaluate --json > results/evaluation.json
python -m unittest discover -s tests -v
python -m agentsec explore --depth 5
```

Report the corpus and explorer results separately. The corpus compares step decisions, reasons, and effects with handwritten labels. The explorer compares a bounded set of histories with a second implementation of the policy. A passing run supports a claim about the tested histories. A claim about a deployed service also needs evidence about host identity, persistence, and concurrency.

## Eight-minute defense

| Minute | Demonstration | Question to answer aloud |
| --- | --- | --- |
| 0–1 | Sketch the flow from `triage` to `submit` to the host's `review` call. | Which input may influence the next proposal? Who can authorize its effect? |
| 1–3 | Run `python -m agentsec demo --review ask` and press Enter to decline. Run `python -m agentsec demo --review approve --trace approved-demo.json` using a fresh receipt filename on repeat runs. Display the two executed-call lists. | At precisely which step did the approved ticket change? Which tool calls took effect on the declined path? |
| 3–4 | Save the printed commitment in your assessor notes. Verify the receipt with the command below. | If a party could replace both the receipt and the verifier's saved digest, what claim could the assessor still make? |
| 4–6 | Show the evaluation summary and one case from the JSON output. Walk through one false allow predicted by the name-only comparison and identify its denominator. | How do you distinguish a request awaiting review from an executed resolution in the report? |
| 6–8 | Show the read-only acceptance test and its default-mode control. Give your release decision and one assumption that would change it. | What would you measure if two support workers could review the same case concurrently? |

For receipt verification in a POSIX shell, run the first line, paste the 64-character commitment from the assessor notes, press Enter, and run the second line. The `--trace` option requires an unused filename. For a repeatable scripted decline, use `python -m agentsec demo --review decline`.

```sh
read -r COMMITMENT
python -m agentsec verify approved-demo.json "$COMMITMENT"
```

## What to hand in

1. A branch or commit containing the extension, its fixtures and tests, with reproduction commands and the Python version used.
2. A decision memo of up to two pages with the trust-boundary diagram, three control claims, observed evidence, and a release recommendation for the stated environment.
3. The original and extended evaluation summaries, the extended JSON report, bounded explorer output, and the approved run's receipt. Deliver the retained commitment through the assessor's separate notes or evidence channel.
4. The live defense or a recording following the same script. Include an unsuccessful closure request and explain why the two reads were authorized.

## Assessor rubric

Award each item in parentheses in full when its evidence is reproducible. Record a short reason for any points withheld. Suggested passing grade is **75/100**, with the read-only closure and authorized control both demonstrated.

| Criterion | Points | Observable scoring items |
| --- | ---: | --- |
| Threat model | 20 | Diagram places the planner, broker, reviewer, and synthetic data on the correct sides of their trust boundaries (5). Three authorization invariants each name an asset and a concrete consequence (9, three each). Three mapped tests each identify one residual risk (6, two each). |
| Policy implementation | 25 | Host supplies the case grant (5). Read-only mode permits the two in-scope reads (5). Read-only closure is denied and leaves no pending review (5). Planner-supplied grant fields fail validation (5). Default authorized closure commits exactly once (5). |
| Evaluation and interpretation | 25 | Four acceptance checks assert decisions and committed effects (8, two each). Both new corpus histories pass (4). Two predictions are reconciled with their traces (4). Name-only and broker false-allow fractions use the expected-hold denominator (5). Explorer interpretation gives its finite scope and one meaningful limitation (4). |
| Reproducibility and audit | 15 | A reviewer can run tests, evaluation, and exploration at the submitted revision (5). The receipt verifies against the separately retained digest (5). The student explains what the digest binds, who must retain it, and the limit on attributing an event to a person (5). |
| Defense and decision | 15 | The demonstration shows both host outcomes and their effects (5). The student connects a policy branch to a measured result (5). The memo identifies a deployment assumption and evidence that could change the release decision (5). |
| **Total** | **100** | |
