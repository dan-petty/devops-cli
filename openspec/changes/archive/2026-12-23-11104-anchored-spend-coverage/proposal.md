# Proposal: #11104

## Why
`AiSpendTelemetryCoverageLow` measures the coverage of the spend telemetry too high (#11104). A Job writes a short series, and `increase` extrapolates it to more than the Job spent. The live coverage was 1.10 to 1.23 at one time on each of four days, so a loss of 20% to 40% of the telemetry gives no alert.

## What Changes
- Capability `ai-spend-alerts`: each increase of the rule uses an `anchored` range.
- A promtool case has short Job series and a true coverage of 0.7.
- `k8s/README.md` gives the reason in the row of the alert.
- `CONST_PROMQL_KEYWORDS` gets `anchored` and `smoothed`, so the PromQL reader of devops-cli does not take them for metric names.

## Capabilities
- Modified: `ai-spend-alerts`.

## Impact
The alert can fire when it did not before. With the new rule the live coverage at the same four times is 0.93 to 1.03, so no alert fires at the merge. Over the last 14 days the new rule fires two times. The old rule also finds the first gap, of 2026-12-16. Only the new rule finds the second, of 2026-12-21, when 0.40 USD of the gateway spend had no devops-cli series. The change fits one pull request.

## Feasibility
- `anchored` is a stable feature of Prometheus 3.17.0, the version of the server, and the live server accepts it.
- Over 24 hours, the counter of the Jobs gives 5.42 USD with `anchored` and 6.66 USD without it. The gateway counter gives 5.43 USD.

## Existing Tool Considered
Prometheus has the range selector. The change adds two words to a list and no other code.
