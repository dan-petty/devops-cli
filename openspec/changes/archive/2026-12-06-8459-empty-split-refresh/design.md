# Design

## Decisions
- Use a Pydantic `model_validator(mode="after")` on `RefinementProposal` so invalid empty or 1-part splits fail schema validation and trigger the existing `chat_structured` retry loop without failing a round as a form check.
- Require the agent applying a split to run `devops roadmap refine --item <n> --confirm` first rather than watching cited paths or using fixed timers.

## Rejected alternatives
- Add a new `JobCheck` form check (turns a malformed split reply into a failed round rather than retrying in the structured call).
- Watch cited paths on split waits (triggers daily refine runs whenever active files change).
