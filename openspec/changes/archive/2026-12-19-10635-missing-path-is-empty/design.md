# Design

## Decisions

### D1: Answer metadata

The answer keeps its text "The commit holds no ..." so the model reads the same words. Only the outcome changes. A path outside the repository, a binary file and a file that is too large stay errors.

## Rejected alternatives

- A new token in `classify_tool_answer_error`: the text of an answer is for the model, so a token breaks when the text changes.
