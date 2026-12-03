# Design

## Decisions

- **One command, the same checks for a person and an agent.** `devops tf converge <root>` refuses a root outside `CONST_TF_CONVERGE_ROOTS`, a checkout whose origin is not dan-petty/infra, a branch other than `main`, a HEAD other than `origin/main`, and a tree that holds a change or an untracked file. A second rule for a person would add a branch and no safety.
- **The agent permission is the structure of the command, not a setting.** The apply is one function, `apply_checked_plan`, which takes a `CheckedPlan`. Only `check_plan` makes one, after the plan file of this run passed `require_allowed_counts`. No other path reaches `tofu apply`. `devops tf apply` keeps `require_agent_access`, so `tf.stacks[].agent_access` stays the control of every other apply.
- **Counts come from `tofu show -json`.** The command counts `resource_changes`: `importing` is an import, `create` is an add, `delete` is a destroy, `update` is a change, and a replace counts as an add and a destroy. The text line `Plan: N to import ...` has no address, so it cannot name an allowed change. An unreadable plan stops the run.
- **The allowlist holds an address, not a count.** `CONST_TF_CONVERGE_ALLOWED_CHANGES` names the ruleset `main` of `danielpetty.com` (the empty required-checks rule, dan-petty/infra#382). A change of any other resource stops the run, also when the total is 1.
- **The move creates `quality` before it edits `main`, and saves the old `main` first.** Each rule is enforced at every moment. A rerun skips a repository whose `main` holds neither rule. An existing `quality` that lacks a moved rule, or holds it with other parameters, stops the run before a write, because the move would lose the stricter rule. After the `PUT` the command reads `main` again and stops if a moved rule is still there.
- **The REST calls use the GitHub session of the process.** `session.paginate` and `session.rest` are the client of `devops gh`. The route guard of `devops gh api` sits in the `gh api` command, so the generic guard needs no exception.
- **The state settings come from the environment of the person, with no edit.** `GITHUB_TOKEN` is the token of the session. `KUBE_CONFIG_PATH` is the variable or `~/.kube/config`, and `KUBE_CTX` is the variable or the current context. A value with `<` or `...` counts as unset. The command reads the namespace `tofu-state` with that context before it writes.
- **`--dry-run` makes no request.** The project rule (#412) forbids a read too. The dry run runs the local git checks and prints the requests of a run.
- **The plan file lives in a temporary folder outside the checkout**, so the tree stays clean and a plan of an older run cannot reach the apply.

## Rejected alternatives

- **Set `agent_access: apply` for the root.** It opens `devops tf apply` for any plan and any caller of that stack, with no counts check.
- **Let an agent use `devops gh api` for the move.** It opens the ruleset route for every agent and every repository.
- **Parse the line `Plan: N to import, A to add, C to change, D to destroy.`** It holds no address, so a change of another resource would pass when the count matches. The text also changes between versions of OpenTofu.
- **Delete the empty rule of `danielpetty.com` in the move.** The plan already removes it, and the rule enforces nothing. A second write to that repository would add a request and no safety.
- **Read the merger of the last commit of `origin/main`.** GitHub gives the merger only through an API read per commit, and ADR 0041 records that agents merge some pull requests. ADR 0046 names the assumption (a person merges dan-petty/infra) and tells a reader to review it if that changes.
- **A new library for the REST calls.** The session of `devops gh` covers it.
