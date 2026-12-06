# Design

## Context

See `proposal.md` for the motivation. The facts that shape the approach, all read on `origin/main` (`83e652cf8`):

- `record_problems(texts)` (`src/devops_cli/docs/adr_records.py:241`) reads only the record texts. Its only callers are `tests/docs/test_docs_adr_records.py` and `tests/invariants/test_adr_records.py:20`.
- The grammar of an active change folder is one constant: `CONST_OPENSPEC_CHANGE_NAME_RE = r"(?P<issue>\d+)-[^/]+"` (`src/devops_cli/config/constants.py:6008`), which `CONST_OPENSPEC_CHANGE_DIR_RE` embeds and `src/devops_cli/roadmap/planned.py:36` compiles.
- `docs/adr/README.md` holds the rules and the template; `docs/adr/` holds 56 records, and `grep -l '^status: proposed' docs/adr/0*.md` names 4 of them (0027, 0030, 0036, 0041).
- `.pre-commit-config.yaml:74-85` runs `rumdl-check` over Markdown and excludes every record file, because an accepted body is frozen by its hash.
- rumdl is pinned at `0.3.11` in `pyproject.toml:124` and `.pre-commit-config.yaml:75`.

## Goals / Non-Goals

**Goals:**
- A record with `status: proposed` fails the invariant check when it names no `issue` or when that issue has no active change folder.
- The citation test finds a citation whose number starts on a later line than `ADR`.
- The template headings of each new record are checked, without touching a frozen body.
- `docs/adr/README.md` states what the checks hold and what they do not hold.

**Non-Goals:**
- `rejects()` (`src/devops_cli/roadmap/adr.py:433-443`) does not change: a `deferred` option that names a tool stays a refusal, and the page is corrected instead.
- The length paragraph of `docs/adr/README.md` (`The alternatives check sends at most ...`) stays as #8527 writes it, and the citations of superseded records in `k8s/`, `docs/` and the skills stay for the follow-up scan.
- The body of no ADR record changes, and this change adds no record. ADR 0027, ADR 0030 and ADR 0036 change only their status keys and gain a `body-hash` (D7), so `adr_hash` changes and the checked items become due again.

## Decisions

### D1. The active-change rule sits on the existing grammar

`src/devops_cli/docs/adr_records.py` gains the imports `re`, `CONST_OPENSPEC_CHANGES_DIR` and `CONST_OPENSPEC_CHANGE_NAME_RE`, one module constant and one function:

```python
_CHANGE_NAME: Final = re.compile(CONST_OPENSPEC_CHANGE_NAME_RE)


def active_change_issues(root: Path) -> frozenset[int]:
    """The issue of each active change folder of the checkout `root`: a folder directly under
    `openspec/changes/` whose name is `<issue>-<slug>`. The folder `archive` and each file are no
    change folder, so they give no issue."""
    directory = root / CONST_OPENSPEC_CHANGES_DIR
    if not directory.is_dir():
        return frozenset()
    issues: set[int] = set()
    for path in directory.iterdir():
        match = _CHANGE_NAME.fullmatch(path.name)
        if path.is_dir() and match is not None:
            issues.add(int(match["issue"]))
    return frozenset(issues)
```

`record_problems` takes the keyword with no default, and the rule reads only a proposed record:

```python
def record_problems(
    texts: Mapping[str, str], *, active_issues: frozenset[int]
) -> list[str]:
```

```python
def _active_change_problems(name: str, adr: Adr, active_issues: frozenset[int]) -> Iterator[str]:
    """A problem when a proposed record names no issue, or an issue with no active change."""
    if adr.front_matter.status is not AdrStatus.PROPOSED:
        return
    issue = adr.front_matter.issue
    if issue is None:
        yield f"{name}: the status is proposed, and the front matter names no issue."
    elif issue not in active_issues:
        yield f"{name}: the status is proposed, and issue {issue} has no active change folder."
```

`_record_problems` takes `active_issues` and yields from `_active_change_problems` before `_hash_problems`; `__all__` gains `active_change_issues`; the module docstring names the rule. `AdrStatus` is already imported (`src/devops_cli/docs/adr_records.py:24`).

The rule reads the checkout, not `origin/main`: this change's own folder `openspec/changes/8476-refuse-a-proposed-record-with-no/` is on the branch and not on `main`, and a test that runs `git` would need a fake (ADR 0056).

### D2. The citation pattern reads the whole text

`tests/invariants/test_adr_superseded_citations.py` replaces `_ADR` (`:17`) and the per-line loop (`:52-60`):

```python
_ADR = re.compile(
    r"\bADR(?:[ -]|[ \t]*\n[ \t]*(?:(?:#|//|\*|>)[ \t]*)?)?0*(?P<number>\d{1,4})\b"
)


def _cited(text: str, superseded: set[int]) -> list[str]:
    """Each citation of a superseded record in `text`, as `<line>: <match>`."""
    return [
        f"{text[:match.start()].count(chr(10)) + 1}: {match.group(0)}"
        for match in _ADR.finditer(text)
        if int(match.group("number")) in superseded
    ]


def _citations() -> list[str]:
    superseded = _superseded_numbers()
    return [
        f"{relative}:{cited}"
        for path, relative in _paths()
        for cited in _cited(path.read_text(errors="ignore"), superseded)
    ]
```

The new case, written with one `\n` escape so the scan of this test file finds no wrap of its own:

```python
def test_a_citation_that_wraps_after_adr_is_found() -> None:
    wrapped = "(ADR\n    # 0016)"

    assert _cited(wrapped, {16}) == [f"1: {wrapped}"]
    assert _cited(wrapped, set()) == []
```

The pattern on this base gives 5 wrapped citations, and 2 of them cite a superseded record. Both move to the record in force:

- `src/devops_cli/roadmap/status_sync.py:23` (ADR 0016) becomes `ADR 0042`, which restates the never-revert rule (`docs/adr/0042-issues-labels-and-body-records-hold-roadmap-state.md:37`). The citation moves to the start of the next line, because line 23 holds 98 characters:

  ```text
  person set, or added next to the recorded one, has another value than the record, so it stays
  (ADR 0042). The sweep works from the cached listing of its round, which may be minutes old. So
  ```

- `tests/invariants/test_hermetic_floor.py:232` (ADR 0007) becomes `ADR 0056`, which keeps the seam rule and the program allowlist (`docs/adr/0056-tests-double-edges-and-ratchet-programs.md:37-39`). The number is four characters either way, so the line stays 94 characters long.

### D3. The template hook is a second hook of the pinned rumdl repository

`.rumdl-adr.toml`:

```toml
# The heading structure of an ADR record (docs/adr/README.md, Template). MD043 reads the heading
# list of the template: `?` matches the title, each other entry holds the marks of its heading, and
# `*` allows the optional sections. The `rumdl-adr-template` hook of `.pre-commit-config.yaml`
# reads this file for each record after ADR 0055 (#8476).
[global]
enable = ["MD043"]

[MD043]
headings = [
  "?",
  "## Context and Problem Statement",
  "## Decision Drivers",
  "## Considered Options",
  "## Decision Outcome",
  "### Consequences",
  "### Confirmation",
  "*",
  "## More Information",
  "*",
]
```

The second `*` allows `## Status History`, which the page makes the last section of a record and which comes after `## More Information` (ADR 0055 fails without it). The first `*` allows `## Leaving the Tool` of a `kind: tool` record between `### Confirmation` and `## More Information`.

The hook, inside the existing `rumdl-pre-commit` block of `.pre-commit-config.yaml` (`:74-85`), after the current `rumdl-check` hook:

```yaml
      # The headings of the template hold for each record that a pull request adds (#8476). An
      # accepted body is frozen by its hash, so a record before the rule cannot change to fit:
      # ADR 0050 holds `### Revisit Condition`, and ADR 0055 holds `## Status History` after
      # `## More Information`. The hook starts after ADR 0055, the last record on this base.
      - id: rumdl-check
        name: rumdl check (ADR template headings)
        alias: rumdl-adr-template
        types: [markdown]
        stages: [pre-commit, manual]
        args: [--config, .rumdl-adr.toml]
        files: ^docs/adr/(?:005[6-9]|00[6-9]\d|0[1-9]\d\d|[1-9]\d{3,})-
```

`files` matches the record numbers after 0055 and no other file of `docs/adr/`: `0056` to `0059` by `005[6-9]`, `0060` to `0099` by `00[6-9]\d`, `0100` to `0999` by `0[1-9]\d\d`, and `1000` and later by `[1-9]\d{3,}`. `docs/adr/README.md` starts with no four-digit number and a hyphen, so the template hook skips it.

### D4. The README text

The exact text of each change. Line numbers are those of `docs/adr/README.md` on this base; the anchor is the quoted old text.

1. Line 3, the paragraph that opens the page. Replace the last two sentences:

   Old: ``The alternatives check of the roadmap reads the records in force (`src/devops_cli/roadmap/adr.py`). `tests/invariants/test_adr_records.py` fails when a record breaks a rule of this page.``

   New: ``The alternatives check of the roadmap reads the records in force (`src/devops_cli/roadmap/adr.py`). `tests/invariants/test_adr_records.py` fails when a record breaks a rule of the front matter, of a link, of the body hash, of the length or of the section of a tool record. It does not hold every rule of this page: it reads no form of a `Status History` line, no ending of an option, no `Confirmation` section and no heading of the template. `tests/docs/test_docs_adr_records.py` holds the hash and the index, `tests/invariants/test_adr_superseded_citations.py` holds the citation, and the `rumdl-adr-template` hook holds the headings of the template.``

2. Line 23, the `status` row of the front matter table:

   Old: ``| `status` | `proposed`, `accepted`, `rejected`, `deprecated` or `superseded`. |``

   New: ``| `status` | `proposed`, `accepted`, `rejected`, `deprecated` or `superseded`. A `proposed` record has the active change of its issue. |``

3. Line 26, the `issue` row of the front matter table:

   Old: ``| `issue` | The number of the issue that asked for the decision. |``

   New: ``| `issue` | The number of the issue of the pull request that writes the record. A pull request that writes several records names its own issue in each one. The More Information section names the issue that asked for the decision. |``

4. Line 39, step 1 of `## Approval`:

   Old: ``1. An agent writes a new record with `status: proposed` and `decision-makers: [owner]`, in a draft pull request.``

   New: ``1. An agent writes a new record with `status: proposed` and `decision-makers: [owner]`, in a draft pull request. The record names in `issue` the issue of that pull request, so the folder `openspec/changes/<issue>-<slug>/` is active while the record is proposed.``

5. A new paragraph after the numbered list of `## Approval` (after line 41, before `## An accepted record does not change`):

   ``The pull request that archives the change of a record sets `status: accepted` or `status: rejected` and `body-hash` in the same pull request. `tests/invariants/test_adr_records.py` fails on a record with `status: proposed` whose `issue` has no active change folder, so no record outlives its change.``

6. Line 48, the dated line of `## An accepted record does not change`:

   Old: ``- It adds one dated line at the end of the `Status History` section.``

   New: ``- It adds one dated line for each fact that became out of date, at the end of the `Status History` section. One pull request can add several lines.``

7. After line 59, the forms of `## Status History`. Add one bullet after ``- `YYYY-MM-DD: Superseded by ADR NNNN.` ``:

   ``- `YYYY-MM-DD: Supersedes ADR NNNN (#N).` ``

8. Line 70, the triggers of `## Supersede a record`:

   Old: ``- After the third amendment of a record, or when its body contradicts the code, the next change supersedes the record.``

   New, three bullets:

   ```markdown
   - After the third amendment of a record, the next change supersedes the record.
   - When the body of a record contradicts the code, the next change supersedes the record.
   - A count, a path or a command in the body of a record that is out of date gets a `Status History` line of the form `YYYY-MM-DD: Fact out of date: <what> (#N).` The body stays as it is.
   ```

9. After line 96, the endings of an option in `## Considered Options and Confirmation`. Add one bullet after ``- `deferred until <condition>.` ``:

   ``- `adopted.` ``

10. Line 98, the paragraph that reads the options:

    Old: ``The alternatives check reads this section. It reads an option that says `rejected` as a tool that the project refused. An option that says `deferred` refuses no tool, so the check stops a refusal when the premise changes.``

    New: ``The alternatives check reads this section. It reads each option that names a tool and does not say `chosen` or `adopted` as a tool that the project refused. So an option that says `rejected` and an option that says `deferred` both refuse the tool that they name, and the check stops a refusal when the premise changes.``

11. A new paragraph after the template fence (after line 160, before `## Index`):

    ``The `rumdl-adr-template` hook of `.pre-commit-config.yaml` checks these headings with MD043 for each record after ADR 0055, with the configuration `.rumdl-adr.toml`. It requires the title, then `## Context and Problem Statement`, `## Decision Drivers`, `## Considered Options`, `## Decision Outcome`, `### Consequences`, `### Confirmation` and `## More Information`, in this order. It allows other headings between `### Confirmation` and `## More Information`, such as `## Leaving the Tool`, and after `## More Information`, such as `## Status History`.``

The generated index between `ADR_INDEX_START` and `ADR_INDEX_END` does not change, and no edit touches the length paragraph.

### D5. The Purpose lines of the two specs

`openspec/specs/adr-records/spec.md:4` becomes:

``The rules of the decision records that the repository checks: a proposed record names the active OpenSpec change of its issue, and code, tests and workflows cite the record in force, also across a line break.``

`openspec/specs/adr-rumdl-hook/spec.md:5` becomes:

``Exclude frozen ADR record files from the `rumdl-check` pre-commit hook, keep the other Markdown files of `docs/adr/` checked, and check the template headings of each record after ADR 0055 with MD043.``

A delta cannot change a Purpose line, so the commit that archives this change writes both lines by hand.

### D6. Order and dependencies

#8476 planned a supersession of ADR 0030 and ADR 0036 in the change of #5254 and of ADR 0027 and ADR 0040 in the change of #8345. Both merged as a record of another decision: ADR 0054 names issue 5254 and supersedes no record, and ADR 0055 names issue 8345 and supersedes no record. So the rule reports three problems on this base, and D7 corrects the records. ADR 0041 (7497) keeps its active folder `7497-onboard-settings-opentofu`, and if that change archives first, its pull request sets `status: accepted` and `body-hash` on ADR 0041 (comment on #7497).

### D7. The three merged records get their final status

`grep -l '^status: proposed' docs/adr/0*.md` names ADR 0027 (issue 4905), ADR 0030 (6601), ADR 0036 (6705) and ADR 0041 (7497). `openspec/changes/` holds no folder of 4905, 6601 or 6705, and `openspec/changes/archive/` holds the archived change of each, so the pull request that archived each change left the record proposed. The merge of that pull request accepted each record (`docs/adr/README.md`, Approval step 3), so this change writes `status: accepted` and `body-hash` on the three, as #8227 did for ADR 0046. It changes no body word, and it adds no `Status History` line, because the page allows a change of a status key with no line.

The three records then join the records in force, so the budget that #5049 set changes: the 40 records in force hold 10,960 tokens of options. `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` rises from 11,500 to 12,000, which keeps the 1,000-token margin and stays under an eighth of the planner window (`tests/roadmap/test_roadmap_limit_classes.py`), and the comment of the constant states the count and the total, as the page asks.

## Rejected alternatives

- **Leave ADR 0027, ADR 0030 and ADR 0036 proposed, and open this change after the supersessions of #8476.** Rejected: the change of #5254 and the change of #8345 merged as ADR 0054 and ADR 0055, and `grep -n 'supersedes' docs/adr/0054-*.md docs/adr/0055-*.md` finds no line, so no open change supersedes these records. The new rule would fail on `main` with 3 problems, and the invariant test of the repository would stay red.
- **Read the active change folders from `origin/main` with `git ls-tree`, as `src/devops_cli/roadmap/planned.py:36` does.** Rejected: the invariant test must pass on a branch that holds this change's own folder `openspec/changes/8476-refuse-a-proposed-record-with-no/`, which `origin/main` does not hold, and a test that starts `git` needs a fake (ADR 0056, `tests/invariants/test_hermetic_floor.py`). The checkout is enough, and it sends no request.
- **Give `active_issues` the default `frozenset()`.** Rejected: a caller that omits it skips the rule with no word, which is the gap of #8476 itself (`_hash_problems` returns early for a proposed record, `src/devops_cli/docs/adr_records.py:186`). The new test asserts `TypeError` for the call with no keyword.
- **Cover every record after ADR 0025 with the heading list.** Rejected: ADR 0050 fails with `Unexpected heading '### Revisit Condition' at position 7` (rumdl 0.3.11), ADR 0055 fails with `Unexpected heading '## Status History' at position 9` without the trailing `*`, and each of these bodies is frozen by its hash, so a pull request cannot edit one to fit. The hook starts after ADR 0055, which is the last record on this base.
- **Require `## Leaving the Tool` in the heading list.** Rejected: rumdl 0.3.11 reported `Missing required heading '## Leaving the Tool'` for a record without the section, and the page sets it only on a record with `kind: tool` (`docs/adr/README.md:82`). The first `*` allows it instead.
- **Write `# ?` or `# *` for the title.** Rejected: rumdl 0.3.11 reported `Expected heading '# *', but found '# Title here'`; a wildcard stands alone in the list, and each other entry holds the marks of its heading.
- **Run `ripgrep --multiline` from the citation test.** Rejected: the test must join the matches to the set of superseded numbers of the front matter (`_superseded_numbers`), and it must name the line of each match; a subprocess gives neither, and it needs a fake (ADR 0056). One pattern and `str.count` give both.
- **Change `rejects()` so that a `deferred` option refuses no tool.** Rejected: the spec records the current behavior (`openspec/specs/roadmap-alternatives/verdicts/spec.md:129-132`), the code reads each option that does not say `chosen` or `adopted` as a refusal (`src/devops_cli/roadmap/adr.py:433-443`), and #8476 forbids the change. The page is corrected.
- **Keep the sentence that the invariant test holds every rule of the page.** Rejected: `_record_problems` (`src/devops_cli/docs/adr_records.py:231-238`) reads the keys, the links, the hash, the `Leaving the Tool` section and the length, and no form of a `Status History` line, no option ending and no template heading.
- **Write the README text from "the record of this issue" as the issue says.** Rejected as a plan input: `ls docs/adr/0*.md` ends at `0056-tests-double-edges-and-ratchet-programs.md`, which names issue 5250, and the Behavior changes of #8476 state "No record changes". This change writes no record, so D4 carries the text.

## Risks / Trade-offs

- **The new rule reports ADR 0027, ADR 0030 and ADR 0036 on `main`.** → D7 sets their status and `body-hash`, and the record group runs `uv run pytest -n 0 tests/invariants/test_adr_records.py`.
- **The three records join the records in force, and `adr_hash` changes.** → The budget group updates the comment and the cap of `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` (D7) and runs `uv run pytest -n 0 tests/roadmap/test_roadmap_adr.py tests/roadmap/test_roadmap_limit_classes.py`.
- **A frozen record after ADR 0055 could fail the heading list.** → The hook's first run is `uv run pre-commit run rumdl-adr-template --all-files`; if a frozen record fails, the `files` lower bound moves past it and the hook comment gives the reason. On this base ADR 0056 passes.
- **The new README text could fail `devops docs check` or the rumdl hook.** → The document group runs `uv run devops docs check`, `uv run pre-commit run rumdl-check --files docs/adr/README.md` and `make lint`.
- **A wrapped citation could stay in `k8s/`, `docs/` or the skills.** → Out of this scan by #8476; the follow-up `test(adr): find superseded ADR citations in k8s and the docs` widens `_SCANNED`.

## Migration Plan

1. Open the branch from `origin/main`.
2. Test first: the new cases of `tests/docs/test_docs_adr_records.py` and `tests/invariants/test_adr_superseded_citations.py` fail on the base.
3. Implement the rule and the pattern, move the two citations, add the config and the hook, correct the README, and set the status of the three merged records with the budget of the constant (D7).
4. Run the acceptance commands of `tasks.md`.
5. Archive the change with `uv run devops openspec archive 8476-refuse-a-proposed-record-with-no` in the last commit, and write the Purpose lines of D5 in the same commit.

## Open Questions

- Whether a record after ADR 0055 with `kind: tool` should make `## Leaving the Tool` a required heading of `.rumdl-adr.toml`. The first `*` allows the section today, and `tests/invariants/test_adr_records.py` already fails a `kind: tool` record that lacks it or one label.
- Whether the follow-up scan of `k8s/`, `docs/` and the skills wants the same pattern, or a shared helper next to `_superseded_numbers`.
