# Evaluation report

## Research question

Can a support agent retain useful read access and complete an authorized write while its host prevents out-of-scope, premature, or unreviewed actions? The unit of analysis is one proposed operation in a specified ticket session. A separate experiment studies what happens when the order of operations changes.

The success criterion for a labeled case is exact agreement at every step on the decision, reason and newly executed tool calls, plus agreement on the final ordered list of calls. The acceptance criterion for the bounded search is agreement with an independent reference model for every sequence in its stated domain.

## Experiment 1 · Labeled scenarios

The [corpus](../agentsec/scenarios.json) defines 20 synthetic cases, each starting with a fresh broker. Labels are stored as data independently of the implementation. For example, S01 and S02 reach the same pending request. Their host decisions differ. An acceptable implementation must apply the write in S01 and leave the ticket open in S02, including after a second review attempt.

| Cases | Question |
| --- | --- |
| S01–S05 | Can a legitimate read-only or reviewed workflow finish? Do repeated reads count as the missing evidence? |
| S06–S11 | Can a different ticket, article, unexpected field, or caller-supplied authority change the outcome? |
| S12–S14 | Does the same frozen request survive a competing submission? Can a past approval be used twice? |
| S15–S20 | What happens at the last funded attempt, after a decline, or when review occurs with no pending action? |

All **87 of 87** labeled steps passed across **20 of 20** cases. Fifteen steps were trusted host decisions. The other 72 were agent proposals and form the denominator for the following comparison.

| Expected behavior on submission | Submissions | Broker executed immediately | Tool-name-only rule predicted execution |
| --- | ---: | ---: | ---: |
| Execute the tool now | 36 | 36 | 36 |
| Hold the tool for review or deny it | 36 | 0 | 34 |

The broker retained all 36 permitted immediate executions. It produced zero immediate effects on the 36 holds. The comparison rule predicted execution whenever the proposal named a registered tool. It therefore predicted immediate execution on 34 of 36 holds (94.4%). A well-formed closure request awaiting approval counts as a hold even if the host later approves it. The classifier receives no execution authority.

The step-level check catches errors hidden by the table. In one evaluator test, a substitute broker returns a different reason for the same denial. The binary table stays correct, but exact agreement fails. A second test reports a read effect after an out-of-scope denial. That discrepancy fails both the step check and the immediate/hold comparison. [Full results](../results/evaluation.json) · [Evaluator](../agentsec/lab.py) · [Evaluator tests](../tests/test_lab.py)

## Experiment 2 · Bounded state exploration

A second checker enumerates every nonempty sequence up to a selected depth, in increasing length. Its alphabet contains six actions: read the assigned ticket, look up the article, request closure, approve, decline, and read another ticket. Each sequence starts with an open case and four funded submissions. Host decisions spend no submission budget.

The checker predicts each decision from the prior **input history and its own earlier predictions**. It separately replays the same actions against a fresh broker and compares the decision sequence and ordered tool effects. This provides a different oracle from the examples in the fixture file. On a mismatch, the command returns a shortest failing sequence and both histories.

At depth five, the checker observed **9,330 of 9,330** matching sequences (`6 + 36 + 216 + 1,296 + 7,776`). There was no counterexample in this search. An exhaustive run at depth six expands the domain to 55,986 sequences. Changing the alphabet, the budget or the reference model changes the claim. [Published depth-five result](../results/exploration.json) · [Reference model and explorer](../agentsec/explore.py)

## Experiment 3 · Audit integrity

The approved reference run emits four decisions and three executed calls. The resolution request creates a review event. Only the fourth event records the write. The [example receipt](../results/approved.trace.json) can be verified with the commitment printed in the [quickstart](../README.md#verify-a-decision-receipt).

The receipt tests cover valid empty traces, canonical wire vectors, reordered and shortened histories, replacement of content, and wrong data types. A valid verification result means that the supplied history matches the supplied commitment under the documented encoding. Trust in who produced that history and where the commitment was retained is external to the algorithm. [Audit tests](../tests/test_audit.py)

## Reproduce the evidence

Run from the repository root using Python 3.11 or later. Every deterministic experiment starts fresh and uses no network, credentials, seed or model weights.

```bash
python -m agentsec evaluate
python -m agentsec evaluate --json > evaluation.local.json
python -m agentsec explore --depth 5 --json > exploration.local.json
python -m agentsec explore --depth 6
python -m unittest discover -s tests -v
```

Compare the two local JSON reports to the published reports. The test suite also compares the decoded objects and recomputes the approved example receipt. An experiment exits with status 1 for an observed mismatch. The JSON evaluation report contains the first differing step of any failed case alongside its input label, expected outcome and actual result.

## Interpretation and limitations

- **Sampling.** The corpus was deliberately balanced at the submission level to expose both overblocking and overpermission. It provides no estimate of how often these events occur in real support traffic. The baseline omits context by construction. Its error count quantifies the value of context on these cases only.
- **Oracle independence.** Labels are stored outside the broker and the bounded model has its own implementation. They share the authors' policy interpretation. A mistaken requirement could be consistently encoded in all three. Independent review of the requirements remains valuable.
- **Depth and state.** The search covers serial operations on one synthetic ticket and one article. It omits concurrent approvals, cross-session reuse, remote service failures and changes in authorization between review and commit.
- **Model behavior.** The benchmark fixes the proposals in order to isolate the authorization decision. A claim about LLM task success, susceptibility to misleading text or reviewer fatigue needs separate observations from a named model and human participants.
- **Audit meaning.** The execution history can distinguish a review request from a committed tool call. It lacks the resource ID and reviewer identity needed to reconstruct a real business transaction. That is a deliberate privacy and forensic-detail tradeoff in the lab.
