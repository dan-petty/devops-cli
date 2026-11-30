# Design

## Decisions

- Split the text, not the document: the model reads the same JSON, so no prompt and no eval score changes.
- Put the break before the key `previous`, or before the closing brace of a first request, so the first part is the same in each plan run of an item.
- Send the break only to a model that takes it, so the other models keep their request.

## Rejected alternatives

- A second cache injection point in the gateway config: it needs two user messages and a change in the environment repository.
- The request in the instructions: text of an issue is data and not an instruction.
- The Anthropic API of the gateway in place of the chat API: a larger change of each Claude call.
