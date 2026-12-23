# Design

## Decisions
Point to the upstream issue, and build nothing in this repository.

## Rejected alternatives
- **Set the error status in the OTel Collector.** Rejected: LiteLLM now sets the attribute `a2a.task.state: failed` on the span (BerriAI/litellm#58345), so a Collector rule would copy a fact that the span holds.
