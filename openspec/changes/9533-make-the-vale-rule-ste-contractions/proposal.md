# Proposal

## Why

The Vale rule `STE.Contractions` reports each possessive as a contraction (#9533). On the 145
hand-written pages of the repository it gives 426 alerts, and 423 of them are possessives such as
`today's`, `session's` and `person's`; only 3 are contractions. The cause is the `s` branch of the
one token at `.vale/styles/STE/Contractions.yml:6`. The docs-audit step reports each alert as a
style finding (`src/devops_cli/roadmap/steps/docs_audit.py:372-419`), so 423 false findings reach
each audit of the clone, and the change of #8889 turns these groups into issues when the mode is
`on`.

## What Changes

- `.vale/styles/STE/Contractions.yml:6` holds two tokens in place of one. The first keeps `'t`,
  `'re`, `'ve`, `'ll`, `'d` and `'m` after any word, and it drops `'s`. The second matches `'s` only
  after `it`, `that`, `there`, `here`, `what`, `who`, `where`, `how`, `he`, `she` or `let`. A
  possessive then gives no alert, and each contraction still gives one.
- The capability `docs-ste-style` changes in a MODIFIED requirement: the `Contractions` rule SHALL
  report a contraction and SHALL NOT report a possessive. Two scenarios state that `today's` gives
  no alert and that `It's`, `That's`, `Let's`, `There's`, `doesn't` and `won't` each give one. The
  change carries a spec delta because the alerts of the style check are what a reader of the
  docs-audit report sees: the rule file is the check, and its findings change. No Python code, no
  `.vale.ini` edit and no test change with it.
- The change fixes no other rule and rewrites no page. The 3 real contractions stay in the tree and
  keep their alerts.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `docs-ste-style`: the requirement `Vale checks the ASD-STE100 rules` states that `Contractions`
  reports a contraction and no possessive, and it gains two scenarios, one for a possessive and one
  for the six contraction forms that still give an alert.

## Impact

- `.vale/styles/STE/Contractions.yml` only: one token becomes two.
- No path under `src/`, no test, no dependency, no manifest and no workflow.
- The `STE.Contractions` alerts of the hand-written pages drop from 426 to 3.

## Feasibility

- The premise holds on Vale 3.31.0 (`vale --version`). A temporary page at `/tmp/ste-sample.md` with
  the line `A rule, then today's behavior. It's done.` gives 2 alerts from
  `vale --output=line --filter='.Name=="STE.Contractions"' /tmp/ste-sample.md` run at the repository
  root: one for `today's` and one for `It's`.
- The rule is the one line of the issue. `.vale/styles/STE/Contractions.yml:6` holds
  `\b\w+[''](?:t|re|ve|ll|d|m|s)\b`, and `.vale.ini:7-8` applies the style `STE` to each `[*.md]`. The
  file has not changed since #5796: `git log --oneline -- .vale/styles/STE/Contractions.yml` lists
  one commit, `79920b15d feat(docs): Check the ASD-STE100 rules with Vale (#5796)`.
- The census of the rule on the hand-written pages of this tree, from `hand_written_documents`
  (`src/devops_cli/docs/inventory.py:62-80`) and
  `vale --output=line --filter='.Name=="STE.Contractions"'` over the 145 pages it names: 426 alerts
  in 54 pages. By the matched word, 423 are possessives (`session's` 20, `person's` 15, `item's` 13,
  `run's` 13, `cli's` 12) and 3 are contractions: `won't` at `CONTEXT.md:61` and `It's` twice at
  `src/devops_cli/ai/knowledge_base/it_domains/topics/model_governance_routing_and_curation.md:125`.
  The issue measured 425 alerts and 422 possessives at the audited commit cdaa35f6e, so the tree of
  this plan holds one alert more.
- The same command with the two tokens of `design.md` in a copy of the style, over the same 145
  pages, prints 3 alerts: `won't` at `CONTEXT.md:61` and `It's` twice at
  `model_governance_routing_and_curation.md:125`. It prints no possessive.
- The possessive of the live check of the issue is in this tree: `.agents/skills/ask-jev/SKILL.md:18`
  holds `today's`, and the page holds no contraction, so the command prints nothing for it after the
  change.
- No gate of the repository runs Vale: `grep -rn vale .pre-commit-config.yaml Makefile
  .github/workflows/` prints nothing. The proof of the change is therefore the command, and the
  tasks name it.
- The issue cites `docs_audit.py:307-359` for `_run_vale_style`; the function sits at `:372-419` in
  this tree.
- The change fits one pull request.

## Existing Tool Considered

Vale (https://github.com/vale-cli/vale, MIT, maintained) is the tool, and the alternatives block of
the issue records the verdict `in-use` for the repository: Vale covers a regex token rule for a
Markdown style, the rule-name filter of an alert, and a YAML rule edit with no Python change. The
change keeps the tool and changes two tokens of its rule. No code is built, so the change costs no
tokens and no time to build, keep and fix a tool of its own.

Internal code that the change deletes: none.
