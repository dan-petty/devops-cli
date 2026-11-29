# Design

## Decisions
- **Read merged PR compare stats via `GitHubClient` protocol**: `jev_shadow_report.py` defines a small `ClosingPullCompareClient` protocol (`get_closing_pull`, `get_pull`, `get_compare_files`) passed optionally to `report_of(issues, repo=..., client=...)` and wired in `_report_shadow` from `get_github_session().client`. Pure unit tests without closing-PR mocks continue to omit `client` cleanly.
- **Halves split and percentile band edges**: Signal items are split by `decision_fit.halves` under a fixed seed (`5274` default, injectable). Each fit half computes the 33rd and 67th percentiles via linear interpolation over sorted changed-lines values, classifying `<= low_edge` as `Low`, `<= high_edge` as `Medium`, and `> high_edge` as `High`. Both A->B and B->A checks are reported alongside overall match counts and probability-band breakdown.
- **Persisted edges file (`src/devops_cli/roadmap/effort_signal_edges.json`)**: `EffortSignalEdges` holds `step`, `model`, `fitted`, `cases`, `split`, `seed`, `low_edge`, and `high_edge`. `load_effort_signal_edges` loads saved edges; when `cases > 0` (or explicit `edges` are supplied), `report_of` classifies items using those edges without re-fitting.
- **Empty priority compatibility between `ModelProposal`, `intake_jev`, and `intake`**: `ModelProposal.priority` defaults to `""` while `proposal_schema` keeps `priority` required for the triage model. In `intake.py`'s `_priority_choice`, an empty priority string defaults to `CONST_ROADMAP_P2_PRIORITY` (`"P2-Medium"`) so full `plan_intake` runs with `JevIntakeModel` succeed without asking Jev for priority.
- **Situation-only rubric strings and single-dimension Value High**: `_rubric` returns `[meaning for _name, meaning in levels]` so prompt criteria omit `Low: `/`Medium: `/`High: ` while `level_name` still maps score integers `0..2` to `"Low"`, `"Medium"`, `"High"`. `CONST_ROADMAP_JEV_VALUE_LEVELS` `High` becomes `"The change helps most users."`.

## Rejected alternatives
- **Adding diff stats to `PullRequest` model or reading raw unified diffs**: Rejected because `get_compare_files` already returns typed `PullRequestFile` entries with `changes` and truncation detection.
- **Hard-coding changed-line thresholds as constants**: Rejected because ADR 0019 rule 4 and ADR 0020 section 3 require fitting cuts on fixed halves and storing them as data.
