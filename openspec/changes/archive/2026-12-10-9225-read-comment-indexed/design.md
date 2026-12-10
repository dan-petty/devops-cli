# Design

## Decisions

- The fit is computed once and given to both the request and the tools, so the note and the tool cannot disagree.
- `comments_indexed` defaults to false on `AlternativesTools`: a caller that gives no fit offers no tool that the request does not name.

## Rejected alternatives

- A `prepare_tools` hook of pydantic-ai: the condition is known before the run.
- Remove `read_comment` for good: a long item with many job comments needs it.
