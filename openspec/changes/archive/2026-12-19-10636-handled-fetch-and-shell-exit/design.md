# Design

## Decisions

### D1: Answer metadata

The classes are in the answer metadata, as for #10634. The alert keeps the series: only the numerator selectors exclude the three classes, so the call count stays whole. The classes stay visible in the counter for a dashboard. Rejected: a severity label (owned by #10631).

## Rejected alternatives

- A new token in `classify_tool_answer_error`: the text of an answer is for the model, so a token breaks when the text changes.
