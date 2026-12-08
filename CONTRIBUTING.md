# Contributing

Run the full suite from the repository root with Python 3.11 or later.

```bash
python -m unittest discover -s tests -v
python -m agentsec evaluate
python -m agentsec explore --depth 5
```

For a policy change, describe the intended effect on both a permitted workflow and a denied or deferred one. Add the two expected outcomes to [the corpus](agentsec/scenarios.json) before changing the implementation. A review should be able to distinguish a deliberate change to the contract from a regression that merely regenerates a report.

If the policy changes the published evidence, regenerate the relevant artifacts, inspect their differences, and revise the numbers and interpretation in the [evaluation report](docs/evaluation.md). The commands below regenerate the two benchmark reports.

```bash
python -m agentsec evaluate --json > results/evaluation.json
python -m agentsec explore --depth 5 --json > results/exploration.json
```

Keep fixtures synthetic and repeatable. In a pull request, identify the affected trust boundary, give the test commands and results, and explain any change to the authority associated with a tool, an observation or a review.
