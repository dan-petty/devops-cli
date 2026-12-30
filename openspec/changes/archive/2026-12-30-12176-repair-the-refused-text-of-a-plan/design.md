# Design

## Decisions

- `text_findings` in `stage_plan_checks.py` joins the four checks that need no request. `publish` and the agent phase call it, so the two cannot differ.
- `review_plan` is now two functions. `read_plan` gives the commit and the files of the plan, and `review_plan` gives the defects of the reviewer. Thus a reviewer that fails does not hide the findings of the text.
- `secret_findings` gives the file, the line and the label of a text like a secret, and not the text. `publish` still refuses a secret before each other check.
- One repair holds the findings and the defects. The agent gets no second repair, as before.
- When a repair with a finding stops, `publish` gets the edits of the agent. The plan that the check read cannot pass, and `publish` checks the edits again. The end of the phase is `unverified` when the repair ends with no check of its edits. A repair of defects alone keeps the plan that the check read, as before.
- When the reviewer fails and a finding exists, the log line holds both results, such as `failed (AIClientError), repaired`.

## Rejected alternatives

- Write the missing verdict line in code. Rejected: the verdict is a judgment of the agent, and code cannot make it.
- Accept a plan with no verdict line. Rejected: this loosens a check, and the line stops a plan with a false premise.
- Make the prompt stronger. Rejected: the prompt already asks for the line and says that the job refuses a plan with no line. The run of #12161 left it out.
- Run the check of the cited items too. Rejected: it reads GitHub, and the agent phase holds no GitHub credential.

## Limits

A plan with less than `CONST_ROADMAP_STAGE_PLAN_CHECK_MIN_SECONDS` of the time budget left, and a plan of the engine `kilo`, get no repair, as before.
