# Proposal

## Why

The `style` family of the docs-audit step gives false findings (#10247). Two agents judged a seeded
sample of 20 of its 2,500 findings. Three are false, so the precision is 85.0%, and the gate of
#5161 is 90%. The false findings come from three defects in the Vale style `STE`:

1. `STE.SentenceLength` counts `token-intensive` as 2 words. The token at
   `.vale/styles/STE/SentenceLength.yml:6` is `\b\w+\b`, and `\w` stops at a hyphen. The sentence
   at `docs/VISION.md:11` has 25 words with each compound as one word, and Vale reports 28.
2. Vale joins a bold run-in heading to the sentence that follows it. The line
   `**Pre-1.0 Alpha Velocity & Post-1.0 SemVer Change Management**: Until at least release ...` at
   `docs/VISION.md:17` has no sentence end between the colon and the next word, so the heading counts
   as part of the sentence. Vale reports 26 words, and the sentence has 17.
3. `STE.PassiveVoice` reports "must be Staged" at `docs/ROADMAP_WORKFLOW.md:308`. The token of
   `.vale/styles/STE/PassiveVoice.yml:6` matches "be" and a word that ends in `ed`. `Staged`,
   `Planned` and `Blocked` are Item states that `CONTEXT.md` defines (`:51`, `:121` and `:125`), not
   passive verbs.

The docs-audit step copies each Vale alert into a finding (`src/devops_cli/roadmap/steps/docs_audit.py:471-486`).
So the rules are the one place to fix the three defects, and the step needs no change.

## What Changes

- `.vale/styles/STE/SentenceLength.yml`: the token becomes `\b\w+(?:-\w+)*\b`, so a hyphenated
  compound is one word.
- `.vale.ini`: the `[*.md]` section gets one `TokenIgnores` pattern. It matches a bold run-in
  heading (`**Heading**:` or `**Heading:**`) at the start of a line, a list item, a numbered item or
  a quotation. Vale then skips the heading, and the sentence starts after it.
- `.vale/styles/STE/PassiveVoice.yml`: an `exceptions` list holds `Staged`, `Planned` and
  `Blocked`. The match is case-sensitive, so "must be staged" keeps its alert.
- `.vale/styles/STE/SentenceLength.test.yml` and `.vale/styles/STE/PassiveVoice.test.yml`: the
  fixtures of Vale (`vale test`). Each defect has a case that fails on the base rules and passes
  after the change, and a control case that keeps the true alert.
- `CONTRIBUTING.md` names `vale test .vale`, the command that runs the fixtures.
- The capability `docs-ste-style` gains four requirements: the hyphenated compound, the bold run-in
  heading, the Item states and the fixtures. The change carries a spec delta because the alerts of
  the style are what a reader of the docs-audit report sees.
- The change fixes no other rule and rewrites no page.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `docs-ste-style`: four added requirements. `SentenceLength counts a hyphenated compound as one
  word`, `Vale skips a bold run-in heading` and `PassiveVoice skips the Item states` state the three
  rules. `The rules carry fixtures` states that `vale test .vale` passes.

## Impact

- Files: `.vale.ini`, two rule files and two fixture files of `.vale/styles/STE/`, and
  `CONTRIBUTING.md`. No path under `src/`, no Python test, no dependency, no manifest and no
  workflow.
- On the 146 hand-written pages of this tree, the alerts of the style fall from 2,500 to 2,365.
  `STE.SentenceLength` falls from 1,852 to 1,724, `STE.PassiveVoice` from 514 to 509 and
  `STE.Contractions` from 3 to 1. `STE.ParagraphLength` stays at 131. No page gets more alerts of any rule.
- A bold run-in heading is no longer checked by any of the four rules. This hides 3 alerts of the
  tree: the passive "is refused" in the heading at `docs/repos/onboard.md:104`, and `It's` twice in
  the quoted title at
  `src/devops_cli/ai/knowledge_base/it_domains/topics/model_governance_routing_and_curation.md:125`.
- Two capitalised status names stay as alerts: `are Synced` at `k8s/README.md:713` and `is VERIFIED`
  at `docs/SELF_IMPROVEMENT.md:296`. They are no Item state, and the issue names Item states only.

## Feasibility

- The premise holds on Vale 3.31.0 (`vale --version`). The devtools image that runs the docs-audit
  step pins the same version (`mise.toml` of `dan-petty/devtools` at the tag `v1.14.6`, line 53).
  At the repository root, `vale --output=line docs/VISION.md docs/ROADMAP_WORKFLOW.md` prints
  `docs/VISION.md:11:147:STE.SentenceLength:... (28 words).`,
  `docs/VISION.md:17:7:STE.SentenceLength:... (26 words).` and
  `docs/ROADMAP_WORKFLOW.md:308:82:STE.PassiveVoice:Use the active voice.`. These are the 3 findings
  of the issue.
- The census of the style on the hand-written pages, from `hand_written_documents`
  (`src/devops_cli/docs/inventory.py`) and `vale --output=JSON` over the 146 pages it names, gives
  2,500 alerts: `STE.SentenceLength` 1,852, `STE.PassiveVoice` 514, `STE.ParagraphLength` 131 and
  `STE.Contractions` 3. The issue counts the same 2,500 findings.
- A scratch copy of the style with the three changes of this plan gives 2,365 alerts on the same
  pages. Each change alone: the token gives 1,852 to 1,792 `STE.SentenceLength` alerts, the
  `exceptions` list gives 514 to 510 `STE.PassiveVoice` alerts, and the `TokenIgnores` pattern gives
  a further 68 fewer `STE.SentenceLength`, 1 fewer `STE.PassiveVoice` and 2 fewer `STE.Contractions`
  alerts. The alerts of the three targets of the issue are gone, and `docs/VISION.md:11`,
  `docs/VISION.md:17` and `docs/ROADMAP_WORKFLOW.md:308` print nothing.
- A debug rule (`extends: existence`, `scope: sentence`, a token that matches the whole text) shows
  the sentence that a rule reads: `Pre-1.0 Alpha & Post-1.0 SemVer: Until at least release *****,
  ********** is active software.`. The bold marks are gone and code spans are `*`, so no token of a
  sentence rule can see the heading. `TokenIgnores` works on the raw text, before the conversion.
- The match of `TokenIgnores` is what Vale wraps in an inline code span (docs.vale.sh, key
  `TokenIgnores`: "wrapping each match in the format's inline code delimiter" and "captures the
  entire token in the first grouping"). The first form of the pattern put the list marker in the
  match: it raised `STE.ParagraphLength` from 131 to 207, because the wrapped marker merged the
  items of a list. The pattern of this plan keeps the marker in a lookbehind, which Vale supports
  (docs.vale.sh, guide `Regex`: `regexp2` with lookbehind), and it leaves the 131.
- The case of the `exceptions` match, on Vale 3.31.0 with `ignorecase: true` in the rule: "must be
  Staged" prints nothing, and "must be staged by hand" prints one alert.
- `vale test .vale` runs the fixtures. A case in a `.test.yml` file with no `rule` key is a project
  case: Vale lints it with the `.vale.ini` of the repository, so it reads `TokenIgnores`. A case with
  a `rule` key reads the rule only (docs.vale.sh, page `Testing`). The first run on the base rules
  of a scratch copy printed 2 failed cases for the two example sentences of `docs/VISION.md`.

## Existing Tool Considered

Vale (https://github.com/vale-cli/vale, MIT, maintained) is the tool, and the change keeps it. It
covers each need with its own keys: the `token` of an `occurrence` rule, the `exceptions` of an
`existence` rule, `TokenIgnores` for an inline skip, and `vale test` for fixtures. The change builds
no code, so it costs no tokens and no time to build, keep and fix a tool of its own.

Internal code that the change deletes: none.

The change fits one pull request.
