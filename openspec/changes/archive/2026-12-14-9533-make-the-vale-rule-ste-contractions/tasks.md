# Tasks

## 1. The `'s` token of the rule

Kind: config. Reads: `.vale/styles/STE/Contractions.yml`, `.vale.ini`,
`.agents/skills/ask-jev/SKILL.md`, `CONTEXT.md`,
`src/devops_cli/ai/knowledge_base/it_domains/topics/model_governance_routing_and_curation.md`.
Changes: `.vale/styles/STE/Contractions.yml`.

- [x] 1.1 Replace the token at `.vale/styles/STE/Contractions.yml:6` with the two tokens of Decision
  1 of `design.md`: `- '\b\w+[''](?:t|re|ve|ll|d|m)\b'` and
  `- '\b(?:it|that|there|here|what|who|where|how|he|she|let)[''](?:s)\b'`. Keep the four keys above
  the `tokens:` key (`extends: existence`, the message, `level: suggestion` and `ignorecase: true`)
  and the `tokens:` key itself, so the file holds 7 lines. Do not change `.vale.ini`, the other
  three rules of the style or a page.
  - Verification: `$ vale --output=line --filter='.Name=="STE.Contractions"' .agents/skills/ask-jev/SKILL.md`
    prints no line, because the page holds the possessive `today's` at `:18` and no contraction.
  - Verification: `$ vale --output=line --filter='.Name=="STE.Contractions"' CONTEXT.md src/devops_cli/ai/knowledge_base/it_domains/topics/model_governance_routing_and_curation.md`
    prints exactly 3 lines: `CONTEXT.md:61` for `won't`, and two lines at
    `model_governance_routing_and_curation.md:125` for `It's`.
  - Verification: `$ uv run python -c "from pathlib import Path; from devops_cli.docs.inventory import hand_written_documents as h; print(' '.join(p.as_posix() for p in h(Path.cwd())))" | xargs vale --output=line --filter='.Name=="STE.Contractions"' | wc -l`
    prints `3`, which is the count of `STE.Contractions` alerts on the 145 hand-written pages, and
    it prints `426` before the edit.

## Workflow follow-up

- Archive the change as the last commit of the pull request, with
  `uv run devops openspec archive 9533-make-the-vale-rule-ste-contractions`.
- Pending an agent: on the merged default branch, run
  `uv run python -c "from pathlib import Path; from devops_cli.docs.inventory import hand_written_documents as h; print(' '.join(p.as_posix() for p in h(Path.cwd())))" | xargs vale --output=line --filter='.Name=="STE.Contractions"'`
  and post in one comment on #9533 that it prints 3 alerts, `CONTEXT.md:61` for `won't` and two at
  `src/devops_cli/ai/knowledge_base/it_domains/topics/model_governance_routing_and_curation.md:125`
  for `It's`, and that no alert names a possessive.
