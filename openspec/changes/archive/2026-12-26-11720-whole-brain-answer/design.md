# Design

## Decisions
- `max_output_chars` in `src/devops_cli/ai/mcp/server.py` is a context variable with the default 4,000. `BrainEndpointMiddleware` sets it for the time of one call. No argument, header or setting changes it, so a call of a job role cannot get the larger bound.
- The number is `10 * 8 * 16_384`. A search gives at most 10 ranked records. The body of an entry has at most 16,384 bytes. The body is a JSON string in a JSON string, where a control character takes 7 characters and each other byte takes fewer. The 8th character for each byte is for the title, the snippet and the links. A test builds that answer from the limits in the code and reads it through the endpoint.
- A page of 200 rows with each field of `brain list` and the longest title has about 354,000 characters, and the JSON of a digest of 8,000 characters about 19,000. A passage of the docs has at most 8,192 tokens, which is about 33,000 characters.
- The client raises `BrainEndpointError` for a cut answer. The endpoint did answer, so the breaker stays closed, and neither the last search nor the last digest replaces the answer.
- An answer that is no JSON is the same error with its own cause. The endpoint makes such an answer from an object that is too long with no records left, and from a command that writes a warning beside its JSON.

## Rejected alternatives
- No bound for the brain role. A fault in a command could then fill the memory of the pod.
- An argument that asks for a larger answer. A model that calls a job role could then ask for it.
- A higher contract. An older client reads the whole answer without a change, and a new client needs the error for the answers of an older endpoint, which speaks contract 1.

## Limits
- The stdio brain tools start the client commands, so they bound the whole answer to 4,000 characters for the model. Their answer names the number of the dropped records.
- A page of `brain list` that would hold the body of each of 200 entries can be larger than the bound. The rows hold no body today.
