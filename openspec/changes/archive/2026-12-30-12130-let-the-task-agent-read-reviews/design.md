# Design

## Decisions

- **One more part in `read_pull_request`, no new tool.** The agent gets the reviews with the call that it makes now, and the paging names the call of the part.
- **A review with no text is left out.** GitHub makes one for each comment on a line, and the part "Review comments" shows that comment.
- **`since` and `until` are parsed as dates and `label` goes into quotes.** The model writes these values. A parsed date and a label with no quote can name no other qualifier, so a search stays in its repository.
- **A date with the state `open` is an error.** An open item has no close date. An answer that ignores the value would mislead the agent.

## Rejected alternatives

- **Copy the reviews into each task item.** An agent must do this each week, and the item becomes too long.
- **A free search text with qualifiers.** The model could then read another repository.

## Risks

- One search gives at most 30 items, and one week of merged Service pull requests filled it on 2026-12-30. The answer gives the count, and the tool text tells the agent to search shorter periods when an answer is full.
