# Proposal: #8533

## Why

Fifteen accepted ADRs state a fact that a merged change made wrong, and no `Status History` line records it (#8533). `docs/adr/README.md` says that the pull request that makes a fact wrong adds the line. The changes that made these facts wrong did not add it.

## What Changes

- Add one dated `Fact out of date` or `Living detail moved` line at the end of the `Status History` of ADRs 0007, 0009, 0022, 0023, 0024, 0025, 0028, 0032, 0034, 0038, 0039, 0042, 0043, 0047 and 0050. Each line uses the style that its record already uses, with 30 words or fewer after the date.
- ADR 0039 has no `Status History` section, so the change adds the section with its first line.
- #8535 already added the process-suite fact to ADR 0007, so the line of this change names only the `devops ci` rows and the patch rule.

The change has no spec delta (`skip_specs: true`). It changes no body, no front matter, no `body-hash` and no index row.

## Capabilities

None.

## Impact

- The alternatives check reads the title and the options of a record, not its `Status History`. The hash of the decisions does not change, and no checked item becomes due.
- ADR 0046 stays `proposed`: #8227 corrects and accepts it. ADR 0040 gets no line, because #8537 supersedes it.
- The change fits one pull request.

## Feasibility

- `git apply --check` of the lines applies on `origin/main` for 14 records. The line of ADR 0007 is shorter, after #8535.
- `uv run pytest -n 4 tests/invariants/test_adr_records.py tests/roadmap/test_roadmap_adr.py tests/invariants/test_adr_superseded_citations.py` passes with the lines.

## Existing Tool Considered

The `Status History` line forms of `docs/adr/README.md` and the existing invariant tests cover the change. The change builds no code.
