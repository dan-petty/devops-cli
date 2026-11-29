# Proposal: #5274

## Why
`devops roadmap eval jev --from-shadow` compares Jev's shadow answers against final issue labels, which match the `triage` model wherever no person edited them. Measuring Jev's `effort` accuracy needs a later, independent effort signal from merged closing pull requests. In addition, the owner-approved intake updates remove the uncalibrated `priority` question from Jev requests, pass Value/Effort situation descriptions without degree prefixes, and narrow the Value `High` description to one dimension.

## What Changes
- Extend `src/devops_cli/roadmap/jev_shadow_report.py` and `src/devops_cli/commands/roadmap_eval_jev.py` to fetch closing merged pull requests (`get_closing_pull`, `get_pull`, `get_compare_files`), sum `changes` as primary changed-lines effort signal, record `changed_files` and `implement.trace` model seconds, and treat open items, items without a merged pull request, or truncated compares as no signal.
- Fit Low/Medium/High effort band edges (33rd and 67th percentiles) on two fixed strata halves from `decision_fit.halves`, evaluate swapped halves (A->B and B->A), store/load fitted edges in `src/devops_cli/roadmap/effort_signal_edges.json`, and render an Effort signal section with Jev probability-band accuracy and the >=100-item bar stated before the data while keeping older `priority` marks readable.
- Remove `JevField.PRIORITY` from `_questions`, `asked_fields`, `proposal_from`, and `observation_of`, default `ModelProposal.priority` to `""` while keeping `priority` required in `proposal_schema`, omit degree prefixes in `_rubric`, and simplify `CONST_ROADMAP_JEV_VALUE_LEVELS` `High` text.

## Capabilities
- Modified capability: `roadmap-intake-jev`

## Impact
`devops roadmap eval jev --from-shadow` evaluates real closing-PR diff size offline with no model request and no writes. Jev requests no longer spend tokens on priority or redundant degree prefixes.

## Feasibility
Confirmed against `src/devops_cli/roadmap/jev_shadow_report.py`, `src/devops_cli/commands/roadmap_eval_jev.py`, `src/devops_cli/github/client.py`, `src/devops_cli/roadmap/explain.py`, `src/devops_cli/roadmap/decision_fit.py`, `src/devops_cli/roadmap/intake/intake_jev.py`, `src/devops_cli/roadmap/intake/intake_jev_shadow.py`, and `src/devops_cli/roadmap/intake/intake_model.py`.

## Existing Tool Considered
Alternatives check records `in-use` for `dan-petty/devops-cli` (`devops roadmap eval jev --from-shadow`), extending the existing shadow report and GitHub client compare methods rather than adding an external estimation tool (estimated build/keep cost: ~0.5M tokens, 4 hours).
