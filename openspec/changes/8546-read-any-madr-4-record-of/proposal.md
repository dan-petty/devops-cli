# Proposal: #8546

## Why

`read_adrs` (`src/devops_cli/roadmap/adr.py:238`) reads the front matter of each record of `docs/adr/` with the strict `AdrFrontMatter` model (`adr.py:114`): `extra="forbid"`, a closed `AdrStatus` (`adr.py:104`), a tuple for `decision-makers` and a full ISO date. A MADR 4 record of another repository writes `decision-makers: Ann, Bob` as free text, holds keys such as `tags`, `parent` or `nav_order`, and writes `status: Accepted`, `status: draft`, `status: superseded by ADR-0005` and `date: 2025-01`. The read raises `ValidationError`, and the alternatives check of that repository fails at its first item (`src/devops_cli/roadmap/alternatives.py:1902`). No managed repository has `docs/adr/` today, so the fault waits for the first repository that adds MADR 4 records, and the alternatives check reads none of them. #8546.

## What Changes

- `read_adrs` reads the front matter of a record leniently, in `src/devops_cli/roadmap/adr.py`. The lenient read drops a key that `AdrFrontMatter` does not define, takes `decision-makers` as a text or a list, matches a status value without case, reads `superseded by ADR-NNNN` as `AdrStatus.SUPERSEDED`, reads a status value that `AdrStatus` does not hold as `AdrStatus.PROPOSED`, and keeps a record whose `date` is not a full ISO date with no date.
- `read_adrs` leaves out a record whose front matter is still not valid after that read, and logs one warning that names the file. The alternatives check of the repository goes on with its other records.
- `AdrFrontMatter`, `adr_of` and the readers of this repository keep the strict read: the invariant test of `docs/adr/`, `devops docs generate`, refine and the ADR path history. The forms above stay invalid in `docs/adr/` of this repository.
- The change alters what the alternatives check reads of another repository's records, and it alters what it does with a record that is not valid. It carries a spec delta. No command, no option, no setting and no `src/devops_cli/lang/` message changes, so no `devops docs generate` runs.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-alternatives/adr`: MODIFIES "The check reads the ADRs of the repository", so a front matter that is not valid leaves its record out with a warning instead of stopping the run. ADDS "The reader ignores a front matter key that it does not define", "The reader takes decision-makers as text or a list", "The reader normalizes the status of a record", "The reader takes a date of month precision" and "The reader leaves out a record whose front matter is not valid".
- `adr-records`: ADDS "The strict front matter refuses the forms of another repository", so `AdrFrontMatter` and `adr_of` keep refusing the seven MADR 4 forms in `docs/adr/` of this repository, and the invariant test reports each record that holds one.

## Impact

- Code: `src/devops_cli/roadmap/adr.py` only. The lenient read is a private helper; `adr_of` stays the strict read, and `__all__` gains no name.
- Documents: `docs/roadmap/alternatives.md:19` says that a front matter that is not valid stops the run. The module docstring of `src/devops_cli/roadmap/adr.py:11` says the same.
- Tests: `tests/roadmap/test_roadmap_adr.py`. `tests/invariants/test_adr_records.py` runs unchanged as the guard of this repository's records.
- No dependency, no setting and no new file.
- Overlap: open PR 8740 and open PR 8772 edit `docs/roadmap/alternatives.md`. Open PR 8825 edits `tests/invariants/test_adr_records.py`, `src/devops_cli/docs/adr_records.py` and `openspec/specs/adr-records/spec.md`. The pull request that merges second rebases. This change edits none of the files of 8825 and only ADDS a requirement to `adr-records`.
- Behavior for this repository: the alternatives check of this repository now leaves a record of `docs/adr/` that the strict model refuses out of the request, with a warning, instead of stopping the run. The invariant test is the guard that such a record never reaches the default branch.

## Feasibility

The premise holds on `origin/main` at 9d7425592. The issue quotes the line numbers of 26990555a, and the lines below are of 9d7425592.

- A probe of the plan run calls `adr_of("docs/adr/0001-x.md", ...)` with each of the seven forms and prints `RAISES` for each one: `decision-makers: Ann, Bob`, `tags: [a]` beside `status: accepted`, `status: Accepted`, `date: 2025-01`, `status: superseded by ADR-0005`, `parent: ADR-0001` with `nav_order: 3`, and `status: draft`. Each raises `ValidationError` that names the file. The count of the set that the issue names is 7.
- `read_adrs` calls `adr_of` with no `try` (`src/devops_cli/roadmap/adr.py:247-252`), and `alternatives_plan` calls `read_adrs` with no `try` (`src/devops_cli/roadmap/alternatives.py:1902`). A `ValidationError` of one record stops the run of that repository.
- `Adr.in_force` (`src/devops_cli/roadmap/adr.py:148-152`) reads `status in {None, AdrStatus.ACCEPTED}`, so a status of `None` is in force. That is why an unrecognized status value cannot become `None` (see the design).
- `yaml.safe_load` reads `date: 2025-01` as the text `2025-01`, `date: 2025-01-15` as a `datetime.date`, and `superseded-by: [0012]` as the integer 10. `AdrNumber` (`adr.py:101`) refuses the integer, so that record is one that the lenient read still leaves out, with a warning.
- The guard of this repository is `tests/invariants/test_adr_records.py`, which reports each problem that `record_problems` gives (`src/devops_cli/docs/adr_records.py:241-259`). It reads every record through `adr_of` (`adr_records.py:248`) and turns the `ValidationError` into a problem line, so the strict model is the one guard that refuses the seven forms in `docs/adr/`.
- `src/devops_cli/ai/rag/indexer.py:683` already skips a record whose front matter is not valid, at DEBUG. The alternatives check needs the same skip with a warning.
- Unverified: the set of managed repositories that hold `docs/adr/`. The repository names of the roadmap service are in the live cluster ConfigMap, and the copy in this checkout holds the placeholders `owner/repo` (`k8s/devops/configmap.yaml:171`). The plan run has no route to GitHub and no cluster, so the count of that set is unverified. The issue names homelab, infra, github-workflows and devtools as holding none. The change does not depend on the count: it makes a record that the strict model refuses skip with a warning, whatever the repository.

## Existing Tool Considered

python-frontmatter (https://github.com/eyeseast/python-frontmatter), MIT, maintained. The alternatives check of #8546 gives the verdict `partly`: it splits the YAML front matter from the record body and keeps the unknown keys, but it normalizes no MADR status value, reads no month-only date and skips no bad record. It also does not validate the front matter: it returns the mapping, so the status forms and the skip stay our work. A new dependency would cover the split that `mdit_py_plugins.front_matter` and `yaml.safe_load` already make (`src/devops_cli/roadmap/adr.py:176-188`), so it buys no coverage.

The change builds the normalization and the skip itself: about 60 lines in `src/devops_cli/roadmap/adr.py` and about 150 lines of tests. That costs about 4,000 tokens and about 1 hour to write, and about 300 tokens for each later change of a status form or of a MADR key. A MADR-aware parser from scratch would cost about 2,000 tokens more and about 2 hours, for the same 7 forms.

The change deletes the second copy of the record parse: `adr_of` and the lenient read share one helper, so the title, the number and the options are read once. It also replaces `test_a_front_matter_that_is_not_valid_stops_the_read_of_the_adrs` (`tests/roadmap/test_roadmap_adr.py:233-239`), which asserts the stop that this change removes.
