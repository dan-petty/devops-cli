# Proposal: #9118

## Why
#8071 removed the two panels that showed extended runs. No panel now shows how often a soft-cap decision point extends a run, or how often the extension succeeds. An operator cannot tell a working extension from a failing one. The 3 soft-cap points of #9116 write a `decision` line for each extension and a `decision outcome` line when the extended run ends.

## What Changes
Two panels join the row `Roadmap job success` of `k8s/devops/dashboards/roadmap-service-telemetry.json`:
- `Outcomes: soft-cap extensions (7 d)`: the count of ended extensions for each soft-cap point.
- `Outcomes: soft-cap extension success share (7 d)`: the share of them that ended in `success`.

## Capabilities
Modified: `roadmap-service-telemetry-dashboard`.

## Impact
No setting, series or dependency changes. Loki reads the `decision outcome` lines that exist already. Each panel is a bar gauge of 3 bars at most. The panels have one unit each, as the dashboard rules ask, so the issue's one panel is two.

## Feasibility
`git grep -n "decision outcome" -- k8s/devops/dashboards` found no panel that reads the outcome lines by point. Both queries ran against the live Loki through the Grafana route and returned `success` with no series, because no soft-cap outcome line exists before the release of #9116.

## Existing Tool Considered
Grafana and Loki, in use. LogQL divides two grouped counts, so no join of lines is needed. No dependency is added.
