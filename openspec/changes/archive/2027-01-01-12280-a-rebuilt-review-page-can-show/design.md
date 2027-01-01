# Design: #12280

## Context

See `proposal.md` - Why. `_si_config_limit_charts` in `src/devops_cli/roadmap/project_review/page.py:726-809` counts checked settings per subsystem prefix, using `_setting_prefix` (`:719-723`), and builds the chart `chart-si-config-limits`. It takes `all_prefixes` from a sort of the set union of the two counters with one key, the negative total count, and cuts `[:12]` (`:757-760`). The labels and both datasets of the chart follow that list (`:771-783`).

## Goals / Non-Goals

Goals:

- Tied subsystem counts have one order, the ascending order of the names.
- The chart is identical in two processes with a different `PYTHONHASHSEED`.
- A test fails on the base tree.

Non-Goals:

- No change to the other charts of the page, to the drift chart, to `collect_config_limits` or to the counts in the note line.
- No change to the row cap of 12.

## Decisions

- **Use the name as the second element of the sort key.** The key becomes `lambda p: (-(prefix_default[p] + prefix_overridden[p]), p)`. The prefix string is unique for each member of the set union, so the key is a total order and the sort does not read the iteration order of the set. Evidence: the probe of the proposal prints three different label lists for seeds 1, 2 and 3 at `page.py:757-760`, and one tuple element fixes the order, as the alternatives block of the issue requires no library.
- **Keep the counter names as the names of the chart rows.** The chart rows already carry the `roadmap.<subsystem>` prefix (`page.py:719-723`); the tie-break sorts on that same prefix, which is unique. The chart labels do not change their form.

## Rejected alternatives

- **Keep the single-key sort.** Rejected: the probe of the plan run gives `['roadmap.other_d', 'roadmap.big', 'roadmap.review', ...]` under `PYTHONHASHSEED=1` and `['roadmap.other_d', 'roadmap.review', 'roadmap.intake', ...]` under `PYTHONHASHSEED=2` from the same rows, because the iteration order of the set union at `page.py:758` follows the seed.
- **Sort by the order of the input rows.** Rejected: the prefixes come from `set(prefix_default) | set(prefix_overridden)` at `page.py:758`, which holds no input order, so the result of that sort is again the order of the set.
- **Sort the whole list and cut, with a stable sort over the counters.** Rejected: the counters are built from `Counter`, and the sort would still need a key that is total to fix the tie. The name is that key.

## Risks / trade-offs

- A reader of the page sees the row order of a tied group change once, in the release that holds this change. → No mitigation is needed: the order was arbitrary before and is fixed from then on.

## Open Questions

None.
