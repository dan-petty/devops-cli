# Design: #11176

## Decisions
- **15 calls in 1 hour.** The first hour of 2026-12-01 had 127 fallbacks. The largest burst of HTTP 429 in the 30 days before 2026-12-23 had 10.
- **One alert for each HTTP status.** The status gives the cause: 400 for the credit, 408 for no output in time, 429 for a rate limit.
- **Claude models only.** The DeepSeek groups fall back to a second DeepSeek model by design.

## Rejected alternatives
- A share of the calls: a small number of calls makes the ratio unstable, and the count was clear in the incident.
- An alert on the log line of the credit: the log held 3 such lines for 1,143 calls.
