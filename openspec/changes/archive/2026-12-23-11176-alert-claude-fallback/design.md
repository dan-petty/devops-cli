# Design: #11176

## Decisions
- **15 calls in 1 hour.** The first hour of 2026-12-01 had 127 fallbacks. The largest burst of HTTP 429 in the 30 days before 2026-12-23 had 12, and `increase` reads it as 10, because it does not count the first sample of a new series.
- **One alert for each HTTP status.** The status points to the cause: 400 for the credit, 408 for no output in time. HTTP 429 has two sources: a rate limit of Anthropic, or the cooldown of the gateway after repeated failures of any kind, for example HTTP 500, 401 or 429. The label `exception_class` names the source, and the runbook row gives the counter that holds the original status.
- **Claude models only.** The DeepSeek groups fall back to a second DeepSeek model by design.

## Rejected alternatives
- A share of the calls: a small number of calls makes the ratio unstable, and the count was clear in the incident.
- An alert on the log line of the credit: the log held 3 such lines for 1,143 calls.
