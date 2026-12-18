# Design

## Context

See `proposal.md` for the problem. Row 10 (`ruleset_row` in
`src/devops_cli/github/onboard/settings_rows.py:1097-1175`) loops over the rulesets of the baseline
(`main`) and compares each with the live ruleset fetched through
`GET /repos/{repo}/rulesets/{id}`. It computes `desired` from the baseline with the live-rule
merge, compares it with `live` through `held_differences`, and writes `desired` only when a
difference exists (`settings_rows.py:1149-1158`). `devops tf converge` moves the rules in
`CONST_TF_CONVERGE_MOVED_RULES` from `main` to `quality` (`src/devops_cli/tf/converge.py:338-375`)
after checking that `quality` holds each rule with the same parameters, is `active`, has the
conditions of `main`, and has no bypass actor (`converge.py:381-400`).

`CONST_TF_CONVERGE_MOVED_RULES` is `("code_quality", "code_coverage")`;
`uv run python -c "from devops_cli.config.constants import CONST_TF_CONVERGE_MOVED_RULES as m; print(len(m), m)"`
prints `2 ('code_quality', 'code_coverage')`.

In the fake GitHub, `GET /repos/{repo}/rulesets` returns only `id` and `name` of each ruleset and
`GET /repos/{repo}/rulesets/{id}` returns the full ruleset
(`tests/support/github_repository.py:691-697`). Row 10 already receives the listing in `ctx.rulesets`
from `probe_rulesets` (`settings_rows.py:155-165`).

## Goals / Non-Goals

Goals:

- Row 10 plans no change to `main` for a moved rule when `quality` is active, holds the rule for
  the same branches as `main`, and has no bypass actor.
- Row 10 keeps its current behavior for moved rules when `quality` is absent or does not qualify,
  and for rules that are not moved.

Non-Goals:

- Row 10 does not create or modify the ruleset `quality`; `devops tf converge` and the owner keep
  that responsibility (ADR 0041, sections 3 and 4).
- Row 10 does not change how rows 0-9 or 11-16 read rulesets.

## Decisions

### One moved rule list and one quality acceptance check

Row 10 imports `CONST_TF_CONVERGE_MOVED_RULES`, `CONST_TF_CONVERGE_MAIN_RULESET`, and
`CONST_TF_CONVERGE_QUALITY_RULESET` from `devops_cli.config.constants` (the constants that
`converge.py:46-59` imports). To share the acceptance condition, change `_quality_problems` of
`devops_cli.tf.converge` to a public `quality_problems` and import it in `settings_rows.py`.
`quality_problems(quality, main, rules)` returns an empty list only when each rule in `rules` is
held by `quality` with the same parameters, `enforcement == "active"`, `conditions` equal to
`main.get("conditions")`, and empty or absent `bypass_actors` (`converge.py:381-400`). Row 10 calls
it with the baseline `main` ruleset and one moved rule at a time, so a rule qualifies only when
`quality` satisfies each condition for that rule.

### Read quality through the existing ruleset endpoints

Add a small helper in `settings_rows.py` that finds the entry named
`CONST_TF_CONVERGE_QUALITY_RULESET` in `ctx.rulesets`, reads it with `session.rest("GET",
f"/repos/{ctx.repo}/rulesets/{id}")` through `_read_or_none`, and returns `None` when the entry is
absent or the GET answers 404 (`settings_rows.py:473-479`). The shared check treats a missing or
empty `bypass_actors` value as no bypass actor, because it tests truthiness of
`quality.get("bypass_actors")` (`converge.py:398-399`), the same condition converge uses. Read the
ruleset once per row 10 run, before the loop over baseline rulesets, and compute the set of
qualifying moved rule types against the baseline `main` ruleset.

### Drop qualifying moved rules from desired main before the diff and write

After `desired` is computed for the baseline `main` ruleset (after the live merge, required-check
merge and empty-check removal at `settings_rows.py:1131-1142`), filter out each rule whose type is
in the qualifying set when the ruleset name is `CONST_TF_CONVERGE_MAIN_RULESET`. Do this before
`held_differences` and before the `PUT` body is built, so the diff has no rule to add and a write
for another key on `main` does not send the moved rule back to `main`. For every other ruleset and
every non-moved rule, `desired` is unchanged.

The baseline `conditions` of the `main` ruleset are the comparison base for `quality_problems`
because they define the branch set that row 10 writes to `main`. When live `main` holds the same
conditions, as converge leaves it, this equals the live check in `converge.py:432`.

### Offline tests in the row 10 test module

Add offline tests to `tests/github/onboard/test_onboard_rows.py` using the `onboard_github`
harness. Seed the fake with:

- `onboard_github.state.code_quality = {"state": "configured"}` so `_available_rulesets`
  (`settings_rows.py:1069-1094`) keeps `code_quality` in the baseline.
- A template baseline ruleset `main` that holds the moved rule, via
  `serve_template(onboard_github.processes, extra={"rulesets": [...]})`.
- A live `main` ruleset without the moved rule (the default `RULESET` at
  `tests/support/github_repository.py:91-108` already lacks both moved rules) and a live `quality`
  ruleset appended to `onboard_github.state.rulesets` with `enforcement: "active"`,
  `bypass_actors: []`, `conditions` equal to `main`, and the moved rule.

Use `_run(harness, only=frozenset({10}))` for plans and `_run(harness, confirm=True,
only=frozenset({10}))` for confirmed runs; assert `_row(report, 10).state`, `.changes`, and
`harness.writes()`. The default `quality` case expects state `PRESENT`, empty `changes`, and no
write. The unqualified cases expect `PENDING` with a change line naming `rules.code_quality` on
`main`, and a confirmed run sends `PUT /repos/example-org/app/rulesets/7`.

## Rejected alternatives

- **Keep reading only `main` and allow the converge move to repeat.** The loop at
  `settings_rows.py:1118-1143` builds `desired` from the baseline `main` and writes the moved rule
  back; `converge.py:338-375` moves it again on the next run. This is the reported defect and the
  reason for #10467.
- **Treat any `quality` ruleset that holds the rule as sufficient.** `converge.py:388-400`
  requires `enforcement == "active"`, `conditions` equal to `main`, and no bypass actor; an
  inactive ruleset, a different branch set or a bypass actor does not enforce the rule, so row 10
  would suppress the add on `main` without protection on the branch.
- **Duplicate the moved rule list and the quality check in row 10.** The list has one owner in
  `src/devops_cli/config/constants.py:2959` (`CONST_TF_CONVERGE_MOVED_RULES`); a second copy can
  drift from `converge.py:338-358` and `:381-400`, the same reason `CONTRIBUTING.md` gives for one
  module-level owner for a table.
- **Cover only `code_quality`.** The constant holds two rules, and the command output above shows
  `2 ('code_quality', 'code_coverage')`; `code_coverage` in a baseline ruleset has the same path
  when `quality` holds it.
- **Read `quality` with a new endpoint or store it in the baseline file.** The GitHub API exposes
  the existing ruleset listing and GET endpoints, which `probe_rulesets` and row 10 already use
  (`settings_rows.py:155-165`, `:1121-1122`); the baseline template has no `quality` ruleset and
  no answer for it (`grep -rn "code_coverage" tests/support/github_repository.py` finds no
  template answer or ruleset definition).

## Risks / Trade-offs

- **A token without read access to `quality` gets a 404 or a reply without `bypass_actors`.** Row
  10 treats the rule as not present in `quality` and keeps planning it on `main`, which preserves
  today's behavior. Mitigation: the existing row 0 permission check and the `not readable`
  diagnostic for a ruleset reply without `bypass_actors` (`settings_rows.py:114-116`) name the
  required access; no write is lost because the desired `main` keeps the rule.
- **Live `main` still holds a moved rule while qualifying `quality` holds it.** Filtering it from
  `desired` plans its removal from `main`, which matches the converge end state and keeps the rule
  enforced by `quality`; the test fixture asserts no write once converge has removed it from
  `main`.

## Open Questions

None. The comparison base for branch conditions is decided as the baseline `main` ruleset
conditions; the coverage scenario uses a baseline `main` ruleset that holds `code_coverage` because
the repository has no template answer named `code_coverage` (verified by the grep above).
