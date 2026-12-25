# Design

## Context

See proposal.md — Why. `_describe` reads one section of `proposal.md` and gives its text to `_body` (`src/devops_cli/roadmap/implement/implement_phases.py:758-759`). `_body` checks the length and the closing keywords of one text and falls back to the issue title with no log line (`:715-729`).

## Goals / Non-Goals

- Goal: the delivery body holds the `## What Changes` text before the `## Why` text of the proposal, then `Closes #<issue>` and `Change:`.
- Goal: an over-limit body keeps whole list points or whole sentences of both sections within `BODY_MAX_CHARS`.
- Goal: each fallback to the issue title writes one WARNING record that names the section and the reason.
- Non-goal: change the body that `open_row.delivery_why` or `devops pr describe` builds. The issue names `_body` in the implement job; those paths have their own tests (`tests/roadmap/test_roadmap_open_row.py:270`).
- Non-goal: change `build_body` in `src/devops_cli/roadmap/pull_form.py`. Its contract stays the text, the `Closes` line, the `Change:` line and the attribution lines.

## Decisions

### 1. Extract both sections in `_describe` and pass their texts to `_body`

`_describe` already reads `proposal.md` (`src/devops_cli/roadmap/implement/implement_phases.py:735`). It SHALL read `section_text(proposal, _WHAT_CHANGES_HEADINGS)` and `section_text(proposal, _WHY_HEADINGS)`, drop the heading line with `.partition("\n")[2]`, and pass both texts to `_body(item, change, what_changes, why)`. `_WHAT_CHANGES_HEADINGS` already exists at `:154`. `section_text` at `src/devops_cli/roadmap/step_files.py:161` ends a section at the next heading of its level or a higher one, so a section holds its whole text.

**Rejected**: extract both sections inside `_body` from the proposal text. `_body` holds the body form and its tests call it with section texts; passing the whole proposal would mix file text parsing with body form and duplicate the extraction. **Rejected**: keep the `## Why` only and put the title before it. The issue states that the body repeats the title and tells neither what nor why; the `## What Changes` text is the statement of what the change does.

### 2. Split each section into whole units with the Markdown parser

`_body` SHALL mask secrets in each section and SHALL split the masked text into whole units, each on one line. markdown-it-py, which the repository already uses, gives the blocks. Each top-level list point is one unit with its continuation lines. Each sentence of a paragraph is one unit: the split follows `.`, `?` or `!` and whitespace, and not inside a code span. Each other block is one unit. The units of one section are joined by a newline, and the two sections are joined by a blank line.

A code block becomes one code span. A fence in the text of a proposal can stay open, or its last units can go. The parser of GitHub then takes the line `Closes #<issue>` as code, and the merge closes no issue.

`sanitize_text` rewrites the handles, the links and the tags of the joined text and not of each unit. A stray backtick of one sentence can pair with the code span that the rewrite adds to another sentence, and the handle is then text that calls a person.

**Rejected**: apply `safe_text` to the whole section before the split. `safe_text` joins every whitespace run to one space, so the list points and the sentences lose their boundaries. **Rejected**: cut the joined text at `BODY_MAX_CHARS`. The issue forbids a cut in a sentence. **Rejected**: a list of line prefixes such as `- ` in place of the parser. It took a fenced block for prose.

### 3. Drop whole trailing units while each section keeps one whole unit

Start with every unit of `## What Changes` then every unit of `## Why`. Measure the joined text. While the length is over `BODY_MAX_CHARS`, drop the last unit of `## Why` when it holds more than one unit, else drop the last unit of `## What Changes` when it holds more than one unit. When each section holds one unit and the text is still over the limit, use `## What Changes` alone, again with whole units, and then `## Why` alone. When no first unit fits, fall back to the issue title with a WARNING record (decision 4). `BODY_MAX_CHARS` is 1000 (`src/devops_cli/config/constants.py:4323`) and measures the body text above `Closes`, as `_body` measures it today (`src/devops_cli/roadmap/implement/implement_phases.py:719`).

**Rejected**: drop trailing units from the combined text with no floor of one unit per section. A long `## Why` could remove the `## What Changes` text, and the issue requires a shorter form of each. **Rejected**: use the issue title when a shorter form of the sections fits. The issue forbids that replacement. **Rejected**: stop the item when one unit of each section does not fit. A measurement over the 1,260 archived proposals of December 2026 found 6 that such a stop would end, each with a finished change, and the base delivers them. **Rejected**: shorten a sentence or a list point to fit. That breaks the whole-unit rule.

### 4. Write one WARNING record for each title fallback

`_body` SHALL fall back to the issue title when a section is missing or empty, when a section holds a closing keyword, or when `build_body` refuses the section text. For each fallback it SHALL write one record at WARNING with `logging.getLogger(__name__)`, naming the section and the reason: the missing section name, the closing keyword, or the refusal. The message strings live in `MESSAGES.roadmap` in `src/devops_cli/lang/en/messages.py`. WARNING is the level for a degraded state that the program continues in (`CONTRIBUTING.md`, section 1, "Log Levels and Log Records"). A title of the issue that is empty, too long or holds a closing keyword still stops the item with the class `refused_reply` and writes no pull request body.

**Rejected**: log at INFO or ERROR. INFO is for an event or a result line, and ERROR is for a fault that a person or an agent must act on; the delivery continues with the title. **Rejected**: no log record. The issue asks for the reason of each fallback in a log line.

## Risks / Trade-offs

- [The sentence splitter can split an abbreviation such as `e.g.`] → The split needs punctuation and whitespace, and the tests use plain sentences. The split never removes characters from a unit, so no sentence is cut.
- [A first unit of `## What Changes` longer than `BODY_MAX_CHARS` gives a body with the `## Why` text alone] → The body tells the reason and not the change. 14 of 3,353 archived proposals have such a unit. The person who merges can correct the body.
- [A WARNING record in a run with a title fallback repeats the reason that the stop comment may also hold] → For a fallback the run does not stop; the record is the only line that names the cause in the Job log.

## Open Questions

None. Every decision above has a proof in the source tree or in the issue.
