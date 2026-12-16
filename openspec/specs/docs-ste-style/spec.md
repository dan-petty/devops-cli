# docs-ste-style Specification

## Purpose
The Vale style that checks the hand-written prose against the four ASD-STE100 rules of AGENTS.md rule 9.

## Requirements

### Requirement: Vale checks the ASD-STE100 rules
The repository SHALL hold `.vale.ini` and the style `STE` with four suggestion rules: `SentenceLength` for a sentence over 25 words, `ParagraphLength` for a paragraph over 6 sentences, `PassiveVoice` for a form of "be" and a past participle, and `Contractions`, which SHALL report a contraction and SHALL NOT report a possessive. Vale SHALL check each Markdown file with the style and SHALL skip code blocks and code spans.

#### Scenario: A sentence over the limit
- **WHEN** a Markdown file holds a sentence of 26 words
- **THEN** Vale reports one `STE.SentenceLength` alert, and no alert for 25 words

#### Scenario: A contraction
- **WHEN** a Markdown file holds `doesn't`
- **THEN** Vale reports one `STE.Contractions` alert, and no alert for `do not`

#### Scenario: A possessive
- **WHEN** `vale --output=line --filter='.Name=="STE.Contractions"' sample.md` runs at the repository root on a page that holds `today's`
- **THEN** the command prints no `STE.Contractions` alert for `today's`

#### Scenario: The contraction forms of the rule
- **WHEN** `vale --output=line --filter='.Name=="STE.Contractions"' sample.md` runs at the repository root on a page that holds `It's done.`, `That's it.`, `Let's go.`, `There's one.`, `It doesn't work.` and `It won't work.`
- **THEN** the command prints one `STE.Contractions` alert for each of the six contractions

#### Scenario: Code
- **WHEN** a code span or a code block holds a contraction
- **THEN** Vale reports no alert

### Requirement: The testing page passes
`vale docs/TESTING.md` SHALL return 0 errors and 0 warnings, with the findings at the suggestion level.

#### Scenario: The page
- **WHEN** the test runs Vale on `docs/TESTING.md`
- **THEN** the exit code is 0 and the output holds `0 errors`

### Requirement: SentenceLength counts a hyphenated compound as one word
`STE.SentenceLength` SHALL count a hyphenated compound, such as `token-intensive`, as one word.

#### Scenario: A hyphenated compound
- **WHEN** `vale test .vale` runs at the repository root with the case of a sentence of 25 words in which `token-intensive`, `sub-agent` and `open-weight` count once each
- **THEN** the case passes, and no `STE.SentenceLength` alert names that sentence

#### Scenario: A sentence over the limit with compounds
- **WHEN** `vale test .vale` runs at the repository root with the case of a sentence of 26 words in which hyphenated compounds count once each
- **THEN** the case passes with one `STE.SentenceLength` alert for 26 words

### Requirement: Vale skips a bold run-in heading
Vale SHALL skip a bold run-in heading, written `**Heading**:` or `**Heading:**` at the start of a line, a list item or a quotation. The heading SHALL NOT be part of the sentence that follows it. A bold phrase inside a sentence SHALL still count.

#### Scenario: A run-in heading
- **WHEN** `vale test .vale` runs at the repository root with the cases of a bold run-in heading of 12 words, a colon and a sentence of 15 words, in a paragraph, a list item, a numbered item and a quotation
- **THEN** each case passes with no `STE.SentenceLength` alert

#### Scenario: A sentence over the limit after a run-in heading
- **WHEN** `vale test .vale` runs at the repository root with the case of a bold run-in heading and a sentence of 26 words
- **THEN** the case passes with one `STE.SentenceLength` alert for 26 words

#### Scenario: A bold phrase inside a sentence
- **WHEN** `vale test .vale` runs at the repository root with the case of a bold phrase and a colon inside a sentence of 26 words
- **THEN** the case passes with one `STE.SentenceLength` alert for 26 words

### Requirement: PassiveVoice skips the Item states
`STE.PassiveVoice` SHALL NOT report the Item states `Staged`, `Planned` and `Blocked` with a capital letter, and SHALL report the same words in lower case.

#### Scenario: An Item state
- **WHEN** `vale test .vale` runs at the repository root with the cases "The Item must be Staged or Planned" and "The Item is Blocked"
- **THEN** each case passes with no `STE.PassiveVoice` alert

#### Scenario: A passive verb in lower case
- **WHEN** `vale test .vale` runs at the repository root with the cases "The branch must be staged by the agent" and "The report was written by the agent"
- **THEN** each case passes with one `STE.PassiveVoice` alert

### Requirement: The rules carry fixtures
The style `STE` SHALL hold the files `SentenceLength.test.yml` and `PassiveVoice.test.yml` in `.vale/styles/STE/`. Each file SHALL hold a case that fails on the rules without the matching fix and a control case that keeps the true alert. `vale test .vale` SHALL exit 0 at the repository root.

#### Scenario: The fixtures pass
- **WHEN** `vale test .vale` runs at the repository root
- **THEN** the exit code is 0 and the output holds `0 failed`
