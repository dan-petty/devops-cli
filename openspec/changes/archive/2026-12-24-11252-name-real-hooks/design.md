# Design

## Decisions
- **One read for the request and the check.** `refine_one_item` calls `_hook_stages` one time, before the first model call. It gives the result to `_proposal_request` and to `_job_failure`, so the model and the check cannot have different hooks.
- **An object for each hook.** Each entry has `id` and `stages`, the words of the config. `stages` is empty when `precommit_hook_stages` gives `None`, because the config names no stage and the check then takes each stage.
- **The investigation gets the list too.** Its request is the request of the proposal step without `context`, and its instructions hold the same reply text.
- **A new hook stays possible.** The prompt tells the model to name the id of a hook that the change adds in a code span of the `requirement`. The check has this rule from #9580.
- **`CONST_ROADMAP_REFINE_RULES_SINCE` stays.** The constant moves when a rule that sets a next step changes, and no such rule changes here. A later date gives each waiting and each failed item a new round. On 2026-12-24 one open item of 8 repositories was `failed` for this check, and `devops roadmap refine --item <n> --confirm` gives one item a new round.

## Rejected alternatives
- **Use the hook text of the implement prompt of #7759 again.** Rejected: 44767c1eb (#8071) deleted `implement_hooks.py`, and its `hook_ids` gave no stages.
- **Give complete commands and not the stages.** Rejected: #11252 asks for the stages of each hook, and a command must also have the `uv run` of a uv project.
- **Give the hooks as short text, such as `kubeconform (manual)`.** Rejected: it saves about 760 tokens for 45 hooks, but the model must then parse the text.
- **Send one more key that says if the repository is a uv project.** Rejected: a command with no `uv run` also runs in devops-cli. `/usr/local/bin/pre-commit run kubeconform --hook-stage manual --all-files` passed in the devcontainer, and `runner_tools.py` lists `pre-commit` as a tool of the runner image.
- **Add the hooks to the text of the failure.** Rejected: the model gets that text only after it used a try.
