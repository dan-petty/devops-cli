# Proposal

## Why

`docs/TELEMETRY.md` of #12165 lists two metrics that no code of `src/devops_cli` records:
`devops_cli_roadmap_person_cause_outflow_total` and `devops_cli_roadmap_person_cause_age_seconds`.
A reader of the page adds a panel or a query for either name and Prometheus returns no data, because
no `emit()` call of the repository names them. The inflow counter
`devops_cli_roadmap_person_cause_inflow_total` works: `src/devops_cli/roadmap/watch_row.py:977` and
`src/devops_cli/roadmap/steps/premise.py` record it, and the alert `RoadmapPersonCauseInflowHigh` of
`k8s/devops/monitoring/prometheus-rules-values.yaml:877` reads it.

No dashboard and no alert rule reads the two names, so a page that lists only metrics that the code
sends is the smaller and correct fix.

## What Changes

- `src/devops_cli/telemetry/instruments.py`: delete the declarations
  `ROADMAP_PERSON_CAUSE_OUTFLOW_TOTAL` (lines 745-752) and `ROADMAP_PERSON_CAUSE_AGE` (lines 753-761),
  their entries in the `INSTRUMENTS` tuple (lines 1487-1488) and in `__all__` (lines 1801 and 1803).
  **BREAKING**: the two names and their constants leave the public surface of the module. A Python
  import of `ROADMAP_PERSON_CAUSE_OUTFLOW_TOTAL` or `ROADMAP_PERSON_CAUSE_AGE` fails after this
  change. The repository holds no such import outside the module itself.
- `docs/TELEMETRY.md`: `uv run devops docs generate` rebuilds the metric table from `INSTRUMENTS`,
  which drops the two rows. No sentence of the page names the two metrics by hand.
- The inflow counter `ROADMAP_PERSON_CAUSE_INFLOW_TOTAL` stays as it is, with its alert rule and its
  promtool fixture `tests/fixtures/prometheus_rules/roadmap_person_cause_tests.yaml`.

The change carries no spec delta and sets `skip_specs: true`: it removes two names that no
requirement of `openspec/specs/` describes. The requirement
"Every metric is a declared instrument sent through emit" of `openspec/specs/metric-instruments/spec.md`
speaks of the instruments that a module sends, and its scenario about `docs/TELEMETRY.md` says the
table lists the entries of `INSTRUMENTS`; neither names the two removed metrics, so no requirement
and no scenario becomes false.

The change fits one pull request.

## Capabilities

None. No requirement of `openspec/specs/` describes the two removed metric names, and no behavior
that a consumer observes changes: the two metrics had no series before the change and have none
after it.

## Impact

- `src/devops_cli/telemetry/instruments.py`: two instrument declarations, two `INSTRUMENTS` entries
  and two `__all__` entries removed.
- `docs/TELEMETRY.md`: regenerated metric table, two rows fewer.
- Nothing else reads the two names in `src/`, `tests/`, `k8s/` or `docs/`: `git grep` over the whole
  tree prints only the lines named above.

## Feasibility

**Premise verdict:** holds

The premise holds against the checkout at commit `71a560fc9` of `origin/main`:

- `PYTHONPATH=src python3 -c "from devops_cli.telemetry.instruments import INSTRUMENTS; print(len(INSTRUMENTS))"`
  prints `166`, and the tuple holds `devops_cli_roadmap_person_cause_outflow_total` and
  `devops_cli_roadmap_person_cause_age_seconds` beside the working inflow counter.
- `git grep -n -e ROADMAP_PERSON_CAUSE_OUTFLOW_TOTAL -e ROADMAP_PERSON_CAUSE_AGE -e devops_cli_roadmap_person_cause_outflow_total -e devops_cli_roadmap_person_cause_age_seconds -- src/`
  prints 8 lines, all of `src/devops_cli/telemetry/instruments.py`: two declarations, two `INSTRUMENTS`
  entries and two `__all__` entries for each name, and no call of `emit()` or `prime_counter()`.
- `git grep -n -e person_cause_outflow -e person_cause_age -- k8s/ src/devops_cli/grafana/` prints no
  line, so no dashboard panel and no alert rule of `k8s/` reads either metric.
- `git grep -n ROADMAP_PERSON_CAUSE_INFLOW_TOTAL -- src/` names
  `src/devops_cli/roadmap/watch_row.py` and `src/devops_cli/roadmap/steps/premise.py`, which record
  the inflow counter the issue keeps.
- `docs/TELEMETRY.md:255` and `docs/TELEMETRY.md:256` carry the two stale rows, and
  `src/devops_cli/docs/generator.py:1511` builds the table from `INSTRUMENTS` only.

The test that #12149 named, which asserted the words of the two declarations, is gone: #12149 closed
as completed, and the commit `1075bf1b8` of `origin/main` deleted the tests of that item. No other
test names the two metrics.

## Existing Tool Considered

The alternatives check of 2026-12-31 in the issue body records the verdict `none`, and the searches
in its block name `cardamon` and `prometheus/client_python`. Neither removes a dead metric
declaration, and the names appear in the `INSTRUMENTS` tuple and in `__all__`, so `vulture` and
`ruff` report them as used. No open tool covers this deletion, and the issue itself states that no
tool is needed for two names. The change builds no tool: it deletes two declarations and runs
`uv run devops docs generate`.

Internal code the change deletes:

- `ROADMAP_PERSON_CAUSE_OUTFLOW_TOTAL` and its `Instrument(...)` value in
  `src/devops_cli/telemetry/instruments.py`.
- `ROADMAP_PERSON_CAUSE_AGE` and its `Instrument(...)` value in `src/devops_cli/telemetry/instruments.py`.
- Their entries in `INSTRUMENTS` and in `__all__`, and the two rows that they generate in
  `docs/TELEMETRY.md`.

A test that the change leaves out: a scan that asserts that every name of `INSTRUMENTS` appears in a
sender under `src/devops_cli` would find the same fault again when a new declaration has no sender,
but the issue asks for the removal only, and the alternatives check of the item found no tool for the
census. The proof of this change is the document check `uv run devops docs check` and the `git grep`
commands above. A follow-up item can add the census with its allowlist of the names that a sender
builds from a variable.
