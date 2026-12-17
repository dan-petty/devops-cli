# Design

## Decisions

One boolean field, `false` by default, so each table keeps its text.

## Rejected alternatives

- A field for the whole title: a table could give a title that the description contradicts.
- Read the selector to find a filter on the status code: a selector of another source has no such
  label, as the command histogram of Valkey.
