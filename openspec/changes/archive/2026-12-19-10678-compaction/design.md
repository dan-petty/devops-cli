# Design

## Decisions
- The capability is added in `investigate`, so each caller that passes a window gets it.
- The threshold is 60% of the window and the target is 40%. Both are below the 75% share of `tool_stop`, which stays the last guard.
- `tokens_of` takes the lower of the reported input and the text of the messages in a compacted run, because the reported input still counts the removed messages.

## Rejected alternatives
- A threshold of 75% or more: `tool_stop` would take the tools first.
- A custom summarizer: the harness covers the need.
