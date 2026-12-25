# Design

## Decisions

- Fix the cause in the two prompt files. `load_task_prompt` returns the stripped text of `src/devops_cli/ai/tasks/roadmap_implement.md` and `src/devops_cli/ai/tasks/roadmap_stage_coder.md` (`src/devops_cli/ai/task_loader.py:16-25`). The implement agent reads `roadmap_implement.md` (`src/devops_cli/roadmap/phases/agent.py:522`) and the stage agent reads `roadmap_stage_coder.md` (`src/devops_cli/roadmap/stage/stage_job_phases.py:173`).
- Keep both prompts neutral. The new rules name no devops-cli command, path or module and no internal host name. The stage prompt names only the checkout, the package index and the model gateway as resources that the implement agent can reach.
- Reuse the existing stop of the publish step for an empty task box. `_judge_implement_change` refuses a draft with an unticked box (`src/devops_cli/roadmap/implement/implement_pull.py:204-205`). The implement prompt therefore tells the agent to leave the box empty and not archive the change, and to name the command and its error in its last message.
- Extend the existing post-merge rule. `roadmap_stage_coder.md:33` and `openspec/config.yaml` already put a command-checked post-merge step in a `Pending an agent:` bullet. The stage prompt applies the same bullet to a read that can run after the merge without the cluster, a metric store or a provider account.
- Put the regression tests in the existing prompt test files. `tests/roadmap/phases/test_roadmap_implement_prompt.py` pins the implement prompt rules, and `tests/roadmap/stage/test_roadmap_stage_agent_workspace.py` pins the stage prompt rules and its snapshot. The snapshot asserts the whole stage prompt, so it moves in the same change.

## Rejected alternatives

- Add a text check in `publish` that refuses a plan task which needs a live read. Evidence: `openspec/specs/roadmap-stage/phases/spec.md:261` states that `openspec validate <change> --strict` is the one check of the plan form and that no other plan-shape check exists. A fixed word list would also miss a task whose wording differs.
- Add a product-code check that compares values in the final message with command output. Evidence: the run log holds no command text (issue #11561), and the value is free text in a pull request comment with no schema. The alternatives check of #11561 finds no tool for this check.
- Change the runner network policy so the pod reaches the profile store. Evidence: `k8s/devops/runner-sizes/base/cronjob-runner.yaml:5-6` states that the runner egress is the sandbox perimeter. A route to one cluster service changes the sandbox and does not cover a metric store or a provider account.

## Open questions

None.
