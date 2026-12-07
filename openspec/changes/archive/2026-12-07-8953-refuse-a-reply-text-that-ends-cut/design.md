# Design

## Decisions

### One type, one place

Each free-text field of the reply is a `ReplyText`, so the check goes in `_reply_text` and covers each field, also the deferred part that #8796 split into three fields.

### The same error type

`PLACEHOLDER_ERROR_TYPE` already drives the return of the reply and the placeholder failure that asks no person. A cut text needs the same handling, so no second type.

### Only the end counts

A text that names the marker in a sentence stays valid. The pattern has `$` after an optional trailing space.

## Rejected alternatives

- A check on the filed body in `_plan_deferrals` only. Rejected: it covers deferred parts, not the section text that refine writes from the same reply.
- A larger refine context budget. Rejected: the marker does not come from the context cut.
