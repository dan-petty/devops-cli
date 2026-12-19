# Design

## Decisions
- Add `no_facts` to the codes that the mode `rule` returns once. The cuts file already names it fixable, so the rule and the live path now agree.
- Use a message of its own that names the URL, because the refusal text alone does not tell the model which tool to call.

## Rejected alternatives
- Switch `alternatives.reply_fixable` to the mode `on`. It would also return `no_tool`, `url` and `schema_broken`, which this change does not test.
- Revert the task to DeepSeek. The failure is in the job, so DeepSeek can hit it too.
