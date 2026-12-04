# Design

## Decisions

- **The refusal is a fact of the project profile**: the profile holds the facts of one repository and records the source of each value (`src/devops_cli/project/profile.py:74`, `CONTEXT.md:297`). The table `pull_request` sits beside `ansible` and `kubernetes`, so a repository that asks for the rule writes one line of `.devops/project.toml`, and a repository that asks for nothing writes no line.
- **The fact is false by default**: the issue asks for the rule only where a repository asks for it, so a repository with no project file accepts the words. The field defaults like the other fields of the profile, and `ProjectProfile` keeps `extra="forbid"` (`src/devops_cli/project/profile.py:74`).
- **The check and the builder take a keyword argument with the default false**: `build_plan_body` has one production caller (`grep -rn "build_plan_body(" src/` printed `src/devops_cli/roadmap/pull_form.py:326` and `src/devops_cli/roadmap/stage/stage_change.py:3563`), so the default keeps the caller that builds a body of a repository that asks for nothing, and the callers that know the fact pass it.
- **`devops pr create` reads the fact of the target repository**: the same command reads the openspec switch of the base branch of the target repository through the store (`repository_uses_openspec(store, ref=base)` at `src/devops_cli/commands/pr.py:1378`), so the fact follows the same rule: the profile of the checkout when `--repo` is absent, and `.devops/project.toml` of the base branch through the store when `--repo` names a repository. A checkout of devops-cli then applies its own rule to no other repository.
- **The stage job and the plan recheck pass the fact of their clone**: the publish phase builds the body in a clone that is at the base (`src/devops_cli/roadmap/stage/stage_job_phases.py:1115`), and `resolve_profile` is the one resolver of the profile (`src/devops_cli/project/profile.py:116`), so both read the fact there and no reader of a plan body judges it with no fact.
- **`plan_item` of the stage module keeps the default**: no module of `src/` calls it (`grep -rn "plan_item(" src/` printed only its definition at `src/devops_cli/roadmap/stage/stage.py:3728`), so the plan body that a job writes is the one that `plan_texts` writes (`src/devops_cli/roadmap/stage/stage_candidate.py:102`).
- **The legacy planner keeps the default**: `_Planner._plan_body` of `src/devops_cli/roadmap/stage/stage.py` also calls `pull_request_body`. The plan 8039-neutral-stage-plan (task 2.4) deletes that planner, so this change passes the fact to no call in it. The stage job reaches `pull_request_body` through `plan_texts` of `stage_candidate.py`.

## Rejected alternatives

- **A list of repository names in the code**: a name list needs a code change for each repository, and the profile records the source of each value (`CONTEXT.md:297`), so the fact lives in the repository that asks for it.
- **Read the release-please config**: it couples the plan form to one release tool, and `devops pr create` reads no release file today (`grep -n "release" src/devops_cli/commands/pr.py` printed nothing).
- **An option of `devops pr create`**: an option is not the repository asking for the rule, and each run of the job would pass it (`create_pr` at `src/devops_cli/commands/pr.py:1452`).
- **Default refuse, with an option to accept**: it keeps the rule in every repository, which the issue asks to end, and the run of another repository would have to pass the option.
- **commitlint**: it reads one config per repository and accepts the mark by default, but it implements no pre-1.0.0 policy and refuses no body (the alternatives block of the issue).
