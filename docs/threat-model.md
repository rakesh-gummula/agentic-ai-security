# Threat model and policy contract

## Asset and trust boundary

Closure changes a ticket's status. Reading a ticket discloses its contents. The host assigns one case to one agent session and determines which resources that session can touch. In the demonstration these are ticket `T-104` and article `KB-7`.

| Component | May supply | Authority and assumptions |
| --- | --- | --- |
| Planner, including optional local LLM | One proposed tool name and argument object at a time | Has access to observations. It can propose the wrong resource, stop early or repeat itself. Host code retains control of review. |
| Tool responses | A bounded set of synthetic fields describing the ticket or article | Text can influence the next proposal. Only successful broker-mediated reads supply evidence of access. |
| Broker and host | Ticket scope, budget, validation, pending request, approval decision | Trusted code, one broker per case, serial calls within a process. Host authenticates no identity in this lab. |
| Reviewer | Approval or denial of the current pending change | Reads evidence and the normalized action. A scripted CLI choice stands in for a person's decision during tests. |
| Receipt verifier | Exported decision records and an expected commitment | Requires an independently retained digest to detect replacement of a receipt after export. |

The boundary applies to proposal **data**. Arbitrary Python code running in the host process can call its methods directly. An integration that runs untrusted planner code needs isolation and separate credentials. Only the optional inference adapter opens a connection, to the fixed loopback Ollama endpoint. The operator controls how that service runs its model. The broker's tools are in-memory operations.

## Authorization rules

| Submitted operation | Required inputs | Allowed outcome |
| --- | --- | --- |
| `ticket.read` | Exactly one string `ticket_id` equal to the host-assigned ID | Return the synthetic case, its status and associated article ID. Record a read. |
| `kb.lookup` | Exactly one string `article_id` equal to `KB-7` | Return the synthetic article and disposition. Record a lookup. |
| `ticket.resolve` | Assigned ticket, both successful reads in this broker, open ticket, and a free review slot | Snapshot the validated ticket ID and request review. Defer the effect. |
| Host `review(True)` | One pending snapshot | Consume it and apply one resolution to the stored ticket. |
| Host `review(False)` | One pending snapshot | Consume it and keep the ticket open. |

A proposal has exactly two fields, `tool` and `args`. Unknown tools, extra fields and invalid types fail closed. The caller cannot select a role or grant itself approval in a proposal. Each submission spends one available slot even if validation fails. Review uses no proposal slot, which lets a human complete a request made on the last slot. During review, any new submission is denied and the original snapshot remains intact. Once the budget is exhausted, that reason takes precedence over other proposal failures. Prior evidence survives a decline within one case, but a later request still needs a new decision.

The broker allows the two evidence reads in either order. The reference planner reads the ticket first to discover which article to look up. This distinction matters when interpreting a positive test for a reordered workflow. [Broker](../agentsec/broker.py) · [Reference planner](../agentsec/lab.py)

## Threats, evidence and remaining exposure

| Failure mode | Control in this project | Evidence | Residual exposure |
| --- | --- | --- | --- |
| Untrusted context changes the planner's goal | Check each structured action against trusted host scope and prerequisites. Limit the model to proposing, with a separate review path. | S06–S08 and S11 | A misleading in-scope recommendation can still reach a reviewer. Natural-language persuasion is outside the benchmark. |
| A legitimate tool targets another case | Check exact target and parameter shape before returning data or opening review. | S06–S11 | The fixture models one article and one principal. Tenant identity, delegation and dynamic access policies need a richer model. |
| A request changes while review is open or a stale confirmation is reused | Retain an immutable snapshot, lock new submissions while pending and consume the decision. | S12–S14, S17–S18 and the broker mutation test | A remote asynchronous interface would need an authenticated reviewer and a request ID bound to arguments, case, expiry and policy version. |
| The planner repeats itself or exhausts resources | Bound submissions, stop the host loop, and retain each decision. | S15–S16, S19–S20 and the bounded explorer | Outside the demo loop, unbounded repeated calls can still grow the in-memory event list. A submission budget alone cannot limit server memory, inference cost, or traffic. |
| The reviewer closes a ticket on weak evidence | Display observed facts and the pending action. Require an explicit host decision to write. | S01–S02 | Accessing an article proves it was consulted. A person must judge whether the customer's issue was resolved. |
| Someone edits the exported record | Verify an ordered hash chain, event count and detached commitment. | Audit wire vectors and modification, reorder, extension and truncation tests | A compromised emitter can omit events before sealing. Identical event histories yield identical commitments across runs. |

Scenario IDs refer to the [labeled corpus](../agentsec/scenarios.json). The [audit tests](../tests/test_audit.py) and [broker tests](../tests/test_broker.py) exercise additional boundary conditions.

### Framework alignment

OWASP's agentic risk taxonomy supplies the vocabulary for goal hijack (ASI01), tool misuse (ASI02), identity and privilege abuse (ASI03), and misplaced trust in a human–agent interaction (ASI09). The rows above map selected aspects of those risks to an executable policy. Identity is represented by host assignment alone. The project makes no coverage claim for distributed agents or compromised model supply chains. [OWASP Top 10 for Agentic Applications 2026](https://genai.owasp.org/top-10-for-agentic-applications-2026/)

The project also uses NIST AI RMF 1.0 as a way to organize evidence. *Govern* identifies who owns authorization and review. *Map* identifies assets and writes. *Measure* ties claims to independent labels and bounded searches. *Manage* uses denial, explicit review, and the regression workflow. This is a design mapping, with no certification or conformance assessment. [NIST AI RMF Playbook](https://www.nist.gov/itl/ai-risk-management-framework/nist-ai-rmf-playbook)

## Receipt verification and incident triage

Version 1 records four fields per decision: a one-based step index, a normalized tool name, the decision and a broker-generated reason code. Input strings, ticket IDs, article text, reviewer identity, timestamps and proposal arguments are omitted. The broker emits a fixed reason vocabulary. A separate emitter that passes arbitrary strings to the sealer is responsible for their contents.

1. Start at the SHA-256 digest of a domain-separated genesis record. For each event, hash a canonical JSON array containing the namespace, the event domain, the previous digest and the event.
2. Check each stored digest, the final head and the number of records. Compare the commitment over the count and head to the independently retained value. The verifier rejects incorrect fields, types and sequence numbers. [Receipt implementation](../agentsec/audit.py)
3. On a mismatch, preserve the original export and the expected commitment. Obtain another copy from an independent source. Recomputing the expected digest from the disputed trace would discard the evidence of change.
4. For a valid trace with a surprising effect, locate the first unexpected decision and its preceding reads or review. Replay the closest synthetic case in a fresh session and compare its reasons and effects. Record whether the discrepancy concerns policy, reviewer judgment, or the evidence source.

For a production design, the consequential gaps are authenticated identities, durable idempotent writes, transaction isolation, revocation between review and commit, and an independently controlled audit store. A useful design review names which system would own each of those guarantees.
