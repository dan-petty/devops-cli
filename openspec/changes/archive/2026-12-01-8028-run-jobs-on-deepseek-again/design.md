# Design

## Decisions

- Reverse the ConfigMap changes of #7912 and #7988. The sandbox copy takes the config text of the template.

## Rejected alternatives

- A change of the gateway group `claude-sonnet-5-5` to DeepSeek. The name of a group would then hide the model that serves it.
- Keeping `reasoning_effort: high`. No owner decision asks for it on DeepSeek.
