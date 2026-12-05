# Proposal: #5427

## Why

The ADR rules say when to write a record for a tool (#5427). They do not ask how the project leaves the tool. A record can pick a tool with no seam, no signal to look again and no exit cost, and the next change of scope becomes a rewrite. ADR 0018 shows the good form: it names the replacements of its tool.

## What Changes

- `AdrFrontMatter` gets the optional key `kind`. It accepts only the value `tool`. A record without the key keeps its rules.
- `record_problems` of `src/devops_cli/docs/adr_records.py` reports a record with `kind: tool` that has no level-2 section `## Leaving the Tool`, or that has no paragraph that starts with `Interface:`, `Revisit when:` or `Exit cost:` in it. There is no baseline: no record sets the key today, so the check changes no accepted record, and an accepted record cannot get the key later.
- `docs/adr/README.md` lists `kind` in its front-matter table, states the rule in the section `Leaving the Tool`, and shows the section in the template.
- `ARCHITECTURE.md` gets the item `### 8. Tool Adapters` in section 7. A new item 8 keeps the numbers of items 1 to 7, which other documents cite (section 7.3).

The change has no spec delta (`skip_specs: true`). It changes a rule that the invariant test of the repository checks, a model of the front matter and two documents. No command, option or message changes.

## Capabilities

None.

## Impact

- ADR 0052 and later records that pick a tool set `kind: tool` and add the section.
- No accepted record body changes, so each `body-hash` holds.
- The change fits one pull request.

## Feasibility

- On origin/main 1b28cee99, `AdrFrontMatter` has `extra="forbid"` (`src/devops_cli/roadmap/adr.py`), so `adr_of` raises `ValidationError` for a record that sets `kind`. The new tests fail on this code with `extra_forbidden`.
- No record in `docs/adr/` sets `kind` (`git grep -l "^kind:" -- docs/adr` finds no file).

## Existing Tool Considered

MADR 4 has optional sections but no exit section, and `adr-tools` and `log4brains` add none. The rule is a section of the project template and one check in the existing record test. The change builds one small function in `record_problems` on the markdown-it-py tokens that the body hash already reads. Cost estimate: 0.2 M tokens and 1 hour to build, about 0.05 M tokens for each wrong rule to fix. The change deletes no internal code.
