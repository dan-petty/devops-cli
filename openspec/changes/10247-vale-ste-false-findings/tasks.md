# Tasks

## 1. A hyphenated compound counts as one word

Kind: config. Reads: `.vale/styles/STE/SentenceLength.yml`, `docs/VISION.md`.
Changes: `.vale/styles/STE/SentenceLength.test.yml`, `.vale/styles/STE/SentenceLength.yml`.

- [ ] 1.1 Write the fixtures of the token in `.vale/styles/STE/SentenceLength.test.yml`: the sentence
  of `docs/VISION.md:11` gives no `STE.SentenceLength` alert, and a sentence of 26 words with
  hyphenated compounds gives one alert that names 26 words. The case of the sentence fails on the
  base rules.
  - Verification: `$ vale test .vale/styles/STE/SentenceLength.test.yml` prints one failed case
    ("a hyphenated compound counts as one word") on the base rules.
- [ ] 1.2 Change the token at `.vale/styles/STE/SentenceLength.yml:6` to `'\b\w+(?:-\w+)*\b'`.
  - Verification: `$ vale --output=line --filter='.Name=="STE.SentenceLength"' docs/VISION.md`
    prints no line for `docs/VISION.md:11`.

## 2. A bold run-in heading is no part of the sentence

Kind: config. Reads: `.vale.ini`, `docs/VISION.md`.
Changes: `.vale/styles/STE/SentenceLength.test.yml`, `.vale.ini`.

- [ ] 2.1 Add the project cases of the run-in heading to `.vale/styles/STE/SentenceLength.test.yml`:
  the heading of `docs/VISION.md:17`; a heading of 12 words and a sentence of 15 words, in a
  paragraph, a list item, a numbered item, a quotation and the `**Heading:**` form, with no alert;
  a heading and a sentence of 26 words, with an alert for 26 words; and a bold phrase with a colon
  inside a sentence, which still counts. The cases of the headings fail on the base rules.
  - Verification: `$ vale test .vale/styles/STE/SentenceLength.test.yml` prints the failed cases of
    the headings on the base rules.
- [ ] 2.2 Add `TokenIgnores` to the `[*.md]` section of `.vale.ini`, with the pattern of Decision 2
  of `design.md`.
  - Verification: `$ vale --output=line --filter='.Name=="STE.SentenceLength"' docs/VISION.md`
    prints no line for `docs/VISION.md:17`.

## 3. A capitalised Item state is no passive verb

Kind: config. Reads: `.vale/styles/STE/PassiveVoice.yml`, `CONTEXT.md`, `docs/ROADMAP_WORKFLOW.md`.
Changes: `.vale/styles/STE/PassiveVoice.test.yml`, `.vale/styles/STE/PassiveVoice.yml`.

- [ ] 3.1 Write `.vale/styles/STE/PassiveVoice.test.yml`: "The Item must be Staged or Planned" and
  "The Item is Blocked" give no `STE.PassiveVoice` alert, and "The branch must be staged by the
  agent" and "The report was written by the agent" each give one. The cases of the state names fail
  on the base rules.
  - Verification: `$ vale test .vale/styles/STE/PassiveVoice.test.yml` prints the failed cases of
    the state names on the base rules.
- [ ] 3.2 Add the `exceptions` list `Staged`, `Planned` and `Blocked` to
  `.vale/styles/STE/PassiveVoice.yml`.
  - Verification: `$ vale --output=line --filter='.Name=="STE.PassiveVoice"' docs/ROADMAP_WORKFLOW.md`
    prints no line for `docs/ROADMAP_WORKFLOW.md:308`.

## 4. The proof and the documents

Kind: config. Reads: `CONTRIBUTING.md`.
Changes: `CONTRIBUTING.md`.

- [ ] 4.1 Run every fixture, and the census of the style on the hand-written pages.
  - Verification: `$ vale test .vale` exits 0 and prints `0 failed`.
- [ ] 4.2 Name `vale test .vale` in the Vale paragraph of `CONTRIBUTING.md`, with the files of the
  fixtures.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Archive the change as the last commit of the pull request, with
  `uv run devops openspec archive 10247-vale-ste-false-findings`.
- Pending an agent: on the merged default branch, run
  `vale --output=line docs/VISION.md docs/ROADMAP_WORKFLOW.md` and `vale test .vale`, and post in one
  comment on #10247 that the first command prints no line for `docs/VISION.md:11`,
  `docs/VISION.md:17` and `docs/ROADMAP_WORKFLOW.md:308`, and that the second exits 0.
- Pending an agent: after the next plan run of `roadmap-docs-audit`, judge a seeded random sample of
  20 findings of the `style` family against the repository, and post the precision in one comment on
  #10247 and on #5161. The acceptance criterion needs 90% or more.
