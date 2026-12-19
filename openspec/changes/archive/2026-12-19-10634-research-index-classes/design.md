# Design

## Decisions

### D1: Answer metadata

`error_answer(text, error_class=None)` keeps the class in the answer metadata, as `refused_answer` does (#9212), so no message text has to match a token. A store that is down at run time still gives the answer with the class. Rejected: a new token in `classify_tool_answer_error`, because the answer text is a message for the model and changes with it.

## Rejected alternatives

- A new token in `classify_tool_answer_error`: the text of an answer is for the model, so a token breaks when the text changes.
