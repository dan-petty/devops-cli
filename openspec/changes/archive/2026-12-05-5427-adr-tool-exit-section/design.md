# Design

## Decisions

- **The key is `kind`, with the one value `tool`.** The model defines the front matter, so a field lets `adr_of` parse the key and the check reads one value. `Literal["tool"]` refuses every other value with the existing `ValidationError`.
- **The check lives in `record_problems`.** One function serves the invariant test and the docs check. The check reads the tokens of `body_tokens`, so a section in `Status History` does not count.
- **The section form is a level-2 heading and three labeled paragraphs.** The check needs a named heading and a stable label for each fact. A label counts only inside the section.
- **The adapter sentence is item 8 of section 7 of `ARCHITECTURE.md`.** Items 1 to 7 keep their numbers.

## Rejected alternatives

- **Match words in the title or body to find a tool record.** Prose does not say that a record picks a tool, so the check would fire on records that pick none.
- **Require the section in each new record.** A record that picks no tool has no exit cost, so the section would hold filler.
- **A baseline record number or a comparison with `main`.** Each is a constant to bump or a second tree to read, and no record sets the key today (`git grep -l "^kind:" -- docs/adr` finds no file).
- **Three sub-headings.** They lengthen each record, and the check would need three heading matches.
- **A new item 4 in `ARCHITECTURE.md`.** Items 4 to 7 would get new numbers, and `ARCHITECTURE.md` cites section 7.3.
