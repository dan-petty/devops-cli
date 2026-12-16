# Design

## Context

See `proposal.md` - Why. The style `STE` holds four suggestion rules, and `.vale.ini:7-8` applies it
to each `[*.md]` file of the clone. The docs-audit step runs `vale --output=JSON` in the clone
(`src/devops_cli/roadmap/steps/docs_audit.py:464-469`), so it reads the same `.vale.ini` and the
same rules as a person who runs `vale docs/VISION.md`. The rules are the one place where the three
defects can be fixed.

## Goals / Non-Goals

**Goals:**

- A hyphenated compound counts as one word in `STE.SentenceLength`.
- A bold run-in heading is no part of the sentence that follows it.
- `STE.PassiveVoice` skips the Item states `Staged`, `Planned` and `Blocked`, and keeps the alert
  for the same word in lower case.
- Each defect has a fixture that fails on the base rules and passes after the change, and a control
  fixture that keeps the true alert.

**Non-Goals:**

- Change `_run_vale_style`, the other rules, `STE.ParagraphLength` or a page.
- Skip every capitalised participle, or every status name of another tool.
- Add a hook, a workflow step or a pytest test that runs Vale.

## Decisions

### Decision 1: A hyphen stays inside a word

The token of `.vale/styles/STE/SentenceLength.yml` becomes:

```yaml
token: '\b\w+(?:-\w+)*\b'
```

The old token `\b\w+\b` ends a word at each hyphen. The new token takes a word and each hyphenated
part after it as one match. The sentence at `docs/VISION.md:11` has 28 matches of the old token and
25 of the new one. A sentence of 26 words with hyphenated compounds still gives one alert, and its
message names 26 words. A compound with a number, such as `Pre-1.0`, stays 2 words, because a period
is no part of the token. The issue asks for the hyphen only.

### Decision 2: `TokenIgnores` skips the run-in heading

`.vale.ini` gets one key in the `[*.md]` section:

```ini
TokenIgnores = (?m)(?<=^[ \t>]*(?:(?:[-*+]|\d+[.)])[ \t]+)?)(\*\*[^*\n]+(?:\*\*:|:\*\*))
```

The first group is the heading: a bold run that ends with a colon, in either place (`**Heading**:`
or `**Heading:**`). The lookbehind says that only a line start, the `>` marks of a quotation, a list marker
or a list number may come before it. Vale wraps the first group in an inline code span, and it skips code
spans, so the sentence starts after the heading.

The key sits in `.vale.ini` and not in a rule, because the sentence that a rule reads has no bold
mark: a debug rule printed `Pre-1.0 Alpha & Post-1.0 SemVer: Until at least release *****,
********** is active software.`, with the bold marks removed. `TokenIgnores` works on the raw text.
The docs-audit step needs no change: it runs Vale in the clone, which reads `.vale.ini`.

The cost is that no rule checks the heading text: 3 alerts of the 146 hand-written pages (see
`proposal.md`, Impact). The heading is a label, and STE rules apply to a sentence.

### Decision 3: An `exceptions` list for the Item states

`.vale/styles/STE/PassiveVoice.yml` gets:

```yaml
exceptions:
  - Staged
  - Planned
  - Blocked
```

The three names are the Item states that end in `ed` (`CONTEXT.md:51`, `:121` and `:125`). Vale
tests an exception against the text of the match, and the test is case-sensitive although the rule
sets `ignorecase: true`: on Vale 3.31.0, "must be Staged" prints nothing, and "must be staged by
hand" prints one alert. So the list skips the state name and keeps the true passive.

### Decision 4: The fixtures are Vale cases, run with `vale test .vale`

Two files hold the cases: `.vale/styles/STE/SentenceLength.test.yml` and
`.vale/styles/STE/PassiveVoice.test.yml`. A case with a `rule` key runs that rule alone, which is the
form for the hyphen token and for the exceptions list. A case with no `rule` key is a project case
that runs the whole style with `.vale.ini`, which is the form for `TokenIgnores`. The cases quote
the sentences of the issue, and each defect has a case that fails on the base rules. The control
cases keep the true alert: a 26-word sentence with hyphenated compounds, a sentence of 26 words
after a run-in heading, a bold phrase inside a sentence, and a lower-case passive.

The proof of the change is the command `vale test .vale`: it exits 0 after the change, and it
exits 1 on the base rules. No hook and no CI job runs it. The CONTRIBUTING.md line names it, so a
person runs it after a change to a rule or to `.vale.ini`.

## Rejected alternatives

- **A case-sensitive token in `PassiveVoice.yml` that skips each capitalised participle.** The 146
  pages hold 7 alerts with a capitalised participle: `is Planned` at `CONTEXT.md:122`, `is Blocked`
  at `CONTEXT.md:150`, `be Staged` at `docs/ROADMAP_WORKFLOW.md:308`, `is Staged` at
  `docs/roadmap/implement.md:28`, `Is Made` at `RELEASE_CYCLE.md:5`, `is VERIFIED` at
  `docs/SELF_IMPROVEMENT.md:296` and `are Synced` at `k8s/README.md:713`. `Is Made` is the heading
  "How the Release Pull Request Is Made", a true passive. A rule that skips each capitalised
  participle hides it. The list of 3 names hides the 4 Item states only.
- **Add `Synced` and `VERIFIED` to the list.** They are status names of Argo CD and of the review
  findings, and no Item state. The issue names the Item states of `CONTEXT.md`. The 2 alerts stay.
- **`IgnoredScopes = code, tt, strong, b` in `.vale.ini`.** Vale then skips each bold run, also
  inside a sentence. On the 146 pages the alerts fall to 2,356 (`STE.SentenceLength` 1,717 and
  `STE.ParagraphLength` 129), against 2,365 (1,724 and 131) for the pattern of Decision 2. The 9
  extra alerts are sentences and paragraphs that count a bold word, and a count must keep them.
- **The pattern of Decision 2 with the list marker in the match.** Vale wraps the whole match in a
  code span, so the marker is gone and the items of a list merge into one paragraph.
  `STE.ParagraphLength` rose from 131 to 207 on the 146 pages. The lookbehind keeps the marker out
  of the match.
- **The same pattern with no line-start lookbehind.** `(\*\*[^*\n]+(?:\*\*:|:\*\*))` gives the same
  2,365 alerts on the 146 pages, but it also drops a bold phrase and a colon inside a sentence from
  its count. The anchor states the run-in heading as the rule defines it, and a control case holds
  the difference.
- **A `script` rule for `SentenceLength`.** A Tengo script that splits sentences and counts words
  repeats the sentence splitter of Vale and needs its own tests and upkeep. The two keys of Vale
  that cover the need cost less.
- **A filter in `_run_vale_style`.** The alert holds the line, the column, the rule and the first
  word of the sentence (`"Match": "Offload"` for `docs/VISION.md:11`), and no sentence text. A
  filter in Python has no data to decide with, and it would add code for what the rule file and the
  config of the tool express.
- **Rewrite the pages: drop the colon of each run-in heading or each hyphen.** It edits the prose of
  many pages to suit a tool (128 `STE.SentenceLength` alerts fall), and a new page brings the defect
  back.
- **A pytest test that runs Vale.** `docs/TESTING.md` sends a check of tool configuration to a
  hook or to a command, and the test tree refuses a test that reads a committed config file (#6075).
  The earlier `tests/docs/test_vale_ste.py` went with that change.
- **A pre-commit hook or a CI step that runs `vale test .vale`.** The devtools commands that the
  job `Static Analysis` copies (`.devcontainer/Dockerfile:70-74`, the stage `devtools-bin`) hold no
  `vale`, and the branch gate mirrors the job `OpenSpec` command for command
  (`k8s/devops/workflowtemplate-branch-gate.yaml:449-454`). A gate for the fixtures needs a change
  of the image stage, the workflow and the gate, which is more than this defect asks for.
- **The `tests` key inside a rule file.** Such a case is isolated: Vale does not read `.vale.ini`
  there, so it cannot test `TokenIgnores` (docs.vale.sh, page `Testing`).

## Risks / Trade-offs

- **No rule checks a bold run-in heading.** 3 alerts of the 146 pages go with it. The heading is a
  label that ends in a colon, and a person can still read it. The change states the count.
- **A hyphenated compound with a number is 2 words.** `Pre-1.0` is 2 matches. The fix for it needs
  a period in the token, which also joins `end.Next`. It stays out of this change.
- **The fixtures run by hand.** No gate runs `vale test .vale`, so a later edit of a rule can break
  a case with no check to say so. CONTRIBUTING.md names the command.

## Migration Plan

None. The change edits two rule files and `.vale.ini`, and adds two fixture files. No data,
configuration or interface needs a migration.

## Open Questions

None.
