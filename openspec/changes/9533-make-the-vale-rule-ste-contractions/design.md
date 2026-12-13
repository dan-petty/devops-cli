# Design

## Context

See `proposal.md` - Why. The style `STE` holds four suggestion rules, and `.vale.ini:7-8` applies
it to each `[*.md]` of the clone. `STE.Contractions` is an `existence` rule over one regex token
(`.vale/styles/STE/Contractions.yml:1-6`), and its `s` branch matches the `'s` of each possessive as
well as the `'s` of `it's`. `_run_vale_style` (`src/devops_cli/roadmap/steps/docs_audit.py:372-419`)
runs `vale --output=JSON` on the hand-written pages and makes one `FindingIssueGroup` of category
`STYLE` for each page with an alert. On the 145 hand-written pages of this tree the rule gives 426
alerts, and 423 of them are possessives.

## Goals / Non-Goals

**Goals:**

- A possessive gives no `STE.Contractions` alert.
- Each contraction that the style forbids still gives one: `It's`, `That's`, `Let's`, `There's`,
  `doesn't` and `won't`.
- The capability `docs-ste-style` states the possessive rule, in a scenario that names the command
  which proves it.

**Non-Goals:**

- Change `_run_vale_style`, `.vale.ini`, the other three rules of the style or a test.
- Rewrite the 2 pages that hold a real contraction, or remove their alerts.
- Add a hook, a Makefile target or a workflow that runs Vale.

## Decisions

### Decision 1: Two tokens in place of the `s` branch

The token list of `.vale/styles/STE/Contractions.yml` becomes:

```yaml
tokens:
  - '\b\w+[''](?:t|re|ve|ll|d|m)\b'
  - '\b(?:it|that|there|here|what|who|where|how|he|she|let)[''](?:s)\b'
```

The first token keeps each contraction whose tail is unambiguous: `'t`, `'re`, `'ve`, `'ll`, `'d`
and `'m` follow no possessive. The second names the words that take `'s` as a contraction and never
as a possessive: the pronouns `it`, `that`, `there`, `here`, `what`, `who`, `where`, `how`, `he`,
`she` and `let`. `ignorecase: true` (`:4`) keeps `It's` and `That's` matching, and the apostrophe
class `['']` (`:6`) keeps a typographic apostrophe matching.

The measurement on the 145 hand-written pages of this tree, with `vale --output=line --filter='.Name=="STE.Contractions"'`:

| Rule | Alerts | Possessive | Contraction |
| :--- | ---: | ---: | ---: |
| one token with `s` (`:6` today) | 426 | 423 | 3 |
| two tokens of this decision | 3 | 0 | 3 |

The 3 alerts that stay are the same 3: `won't` at `CONTEXT.md:61` and `It's` twice at
`src/devops_cli/ai/knowledge_base/it_domains/topics/model_governance_routing_and_curation.md:125`.
On the page of the issue, `A rule, then today's behavior. It's done.`, 2 alerts become 1.

### Decision 2: Accept the miss of a noun plus `'s` that means "is"

`the tool's ready` gives no alert after the change, because a regex cannot tell it from `the tool's
name`. The rule level is `suggestion` (`:3`), and a token that matches each `'s` returns the 423
false alerts that this change removes. The miss stays, and no scenario asserts that form.

### Decision 3: The possessive rule goes into the delta, and archive writes the living spec

`CONTEXT.md:20` says that only `openspec archive` writes a living spec, from the deltas of the change
that it archives. The delta therefore holds the whole requirement `Vale checks the ASD-STE100
rules` under `## MODIFIED Requirements`, with its three existing scenarios and the two new ones. A
hand edit of `openspec/specs/docs-ste-style/spec.md` would be overwritten by the archive of this
change.

### Decision 4: `_run_vale_style` stays as it is

The step copies each alert of the Vale JSON into a finding (`:392-405`), so the answer of the engine
is the only filter that the report needs. A filter in the step would be Python code that the issue
excludes, and a filter on the matched text would also hide a true `it's`, because the text of a
possessive and of `it's` end the same way.

## Rejected alternatives

- **Keep the `s` branch and suppress the possessive alerts in `.vale.ini`.** `.vale.ini:4-8`
  holds `StylesPath`, `MinAlertLevel = suggestion` and `[*.md] BasedOnStyles = STE`, and no key of
  it names a token. A page can silence the rule only with the Vale comment
  `<!-- vale STE.Contractions = NO -->`, which hides a real contraction of that page too: Vale
  3.31.0 printed nothing for a page with that line and `It's done.`. The suppression would touch the
  54 pages with an alert, and the step passes no `--filter` either:
  `src/devops_cli/roadmap/steps/docs_audit.py:384` runs `[vale, "--output=JSON", *hand_written]`.
- **Drop the possessive alerts in `_run_vale_style`.** The step builds one finding from each alert
  (`:392-405`), so the filter would be new Python code, which the issue excludes. A filter on the
  matched text also hides a true `it's`: `today's` and `it's` both end in `'s`, and only the word
  before the apostrophe tells them apart.
- **Delete the `STE.Contractions` rule.** `openspec/specs/docs-ste-style/spec.md:9` requires the
  rule as one of the four of the style, so a deleted rule breaks that requirement. It also hides the
  3 real contractions.
- **Match each noun plus `'s` that means "is".** The rule is `extends: existence` over regex `tokens`
  (`.vale/styles/STE/Contractions.yml:1-6`), and a regex cannot tell `the tool's ready` from `the
  tool's name`. A `script` rule would need code in the style, which the issue excludes.
- **Add a `tests` case to the rule for `vale test`.** Vale 3.31.0 supports one (`vale test --help`:
  "Cases live in a rule's `tests` list or in a `.test.yml` file"), but no hook, Makefile target or
  workflow of this repository runs Vale (`grep -rn vale .pre-commit-config.yaml Makefile
  .github/workflows/` prints nothing), so the case would run only by hand, as the command of this
  change does. The issue also limits the change to the token list.

## Risks / Trade-offs

- **A noun plus `'s` that means "is" gives no alert**, such as `the tool's ready`. The level is
  `suggestion`, and the 423 false alerts of the `s` branch cost more than this miss.
- **A contraction that the pronoun list omits gives no alert**, such as `why's` or `everybody's`.
  Both are rare in the prose of this repository, and `everybody's` is also a possessive.
- **The 3 real contractions keep their alerts.** The change does not rewrite `CONTEXT.md:61` or
  `model_governance_routing_and_curation.md:125`, because the issue asks for the rule and not for
  those pages.

## Migration Plan

None. The change edits one rule of the style and adds no data, configuration or interface that a
later change must migrate.

## Open Questions

None.
