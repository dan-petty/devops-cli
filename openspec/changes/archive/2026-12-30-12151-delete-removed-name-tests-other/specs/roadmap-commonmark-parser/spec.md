# Spec Delta

## ADDED Requirements

### Requirement: Each plain roadmap reader shares the cached parser
Every roadmap reader that parses plain CommonMark MUST use `commonmark_parser()` and MUST NOT build its own `MarkdownIt("commonmark")`.

#### Scenario: Readers after the first parse
- **WHEN** A test clears the cache of `commonmark_parser` and calls several plain readers one after the other, such as the readers of the refine job
- **THEN** The first reader builds the parser, and no later reader builds one

## REMOVED Requirements

### Requirement: Plain roadmap readers use the cached factory
**Reason**: The scenario searched the source for one text of a constructor call. Another form of the call passes that check.
**Migration**: Replaced by "Each plain roadmap reader shares the cached parser".
