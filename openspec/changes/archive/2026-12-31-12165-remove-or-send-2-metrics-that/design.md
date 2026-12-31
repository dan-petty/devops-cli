# Design

## Context

`src/devops_cli/telemetry/instruments.py` declares 166 instruments in the `INSTRUMENTS` tuple
(`PYTHONPATH=src python3 -c "from devops_cli.telemetry.instruments import INSTRUMENTS; print(len(INSTRUMENTS))"`
prints `166` at commit `71a560fc9`). Two of them, `ROADMAP_PERSON_CAUSE_OUTFLOW_TOTAL` and
`ROADMAP_PERSON_CAUSE_AGE`, have no sender: every call of `emit()` names another constant.
`docs/TELEMETRY.md` is generated from the tuple by `generate_telemetry_docs()` of
`src/devops_cli/docs/generator.py:1511`, so the page lists the two names and a query for either
returns no data.

The inflow counter `ROADMAP_PERSON_CAUSE_INFLOW_TOTAL` is recorded by
`src/devops_cli/roadmap/watch_row.py:977` and by `src/devops_cli/roadmap/steps/premise.py`, primed by
`prime_counter` at `src/devops_cli/roadmap/watch_row.py:2032`, and read by the rule at
`k8s/devops/monitoring/prometheus-rules-values.yaml:877`. It stays.

## Decisions

### Delete the two declarations instead of sending them

A metric is worth sending when a reader needs it: a dashboard panel, an alert rule or a recorded
question. `git grep -n -e person_cause_outflow -e person_cause_age -- k8s/ src/devops_cli/grafana/`
prints no line: no panel and no rule names either metric, and the issue records the same finding. A
sender with no reader is work with a cost of its series budget and no user; the description of the
outflow counter says one repository adds at most 6 series, and the gauge says the same.

So the change deletes the two constants, their entries in `INSTRUMENTS` and in `__all__`, and
regenerates `docs/TELEMETRY.md` with `uv run devops docs generate`. The table of the page keeps one
row for each of the 164 remaining entries.

### Keep the readability of the metric table

The deletion is in `src/devops_cli/telemetry/instruments.py` only, and no sentence of
`docs/TELEMETRY.md` outside the generated table mentions either name:
`git grep -n -e person_cause_outflow -e person_cause_age -- docs/` prints only the two table rows.
So `devops docs generate` is the whole documentation work, and `uv run devops docs check` proves it.

## Rejected alternatives

- **Send the outflow counter.** Rejected: no dashboard panel and no alert rule reads
  `devops_cli_roadmap_person_cause_outflow_total` (`git grep -n -e person_cause_outflow -e person_cause_age -- k8s/ src/devops_cli/grafana/`
  prints no line), so the counter would still have no reader, and the issue's scope keeps only the
  inflow counter and its alert.
- **Send the age gauge.** Rejected for the same reason, and it needs the time of the cause in the job
  record of the item, which the record does not hold: `has_person_cause` at
  `src/devops_cli/roadmap/phase.py:290` derives the cause from flags and a cause value
  (`ImplementRecordKey.STOPPED`, `StageRecordKey.NEEDS_SPLIT`, `StageRecordKey.NEEDS_FIX`,
  `PremiseRecordKey.CAUSE`, and the refine and owner-question keys) with no timestamp, so a sender
  would first add a field to the record of every cause and write it at each place that sets one.
- **Keep the declarations and the table rows.** Rejected: the acceptance criterion of the issue is
  that each metric of `docs/TELEMETRY.md` is one that code of `src/devops_cli` records, and a query
  for either name returns no data.
- **Add a guard that scans the source tree for declared instruments with no sender.** The change
  adds the guard as `test_each_declared_instrument_is_named_by_a_sender` in
  `tests/telemetry/test_telemetry_instruments.py`, because the `Fail-to-Pass Check` requires a
  changed test that fails on the base. The scan reads each identifier of the source modules outside
  `src/devops_cli/telemetry/instruments.py`, so a sender that builds a name from a variable keeps
  no allowlist.

## Open questions

None.
