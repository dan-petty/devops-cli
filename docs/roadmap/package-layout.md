# The roadmap package layout

`src/devops_cli/roadmap/` groups the modules of each job in a subpackage, so that the folder shows which modules belong to one job. A module that serves more than one job stays at the top level of the package.

The package module `src/devops_cli/roadmap/__init__.py` holds a docstring and re-exports no name. A caller imports the module that it needs by its path, such as `from devops_cli.roadmap.stores import store as roadmap_store` or `from devops_cli.roadmap.stage.stage_change import StageProposal`. A subpackage `__init__.py` holds a docstring only.

| Subpackage | Role | Modules | Tests |
| :--- | :--- | :--- | :--- |
| `intake/` | The intake job: it places each candidate (`devops roadmap intake`). | `intake`, `intake_model`, `intake_requests` | `tests/roadmap/intake/` |
| `refine/` | The refine job: it writes the design, tasks and criteria of an item (`devops roadmap refine`). | `refine`, `refine_investigation`, `refine_judge` | `tests/roadmap/refine/` |
| `stage/` | The stage job: it plans an item as an OpenSpec change on a branch and checks the plan (`devops roadmap stage`). | `stage`, `stage_change`, `stage_criteria`, `stage_eval_cases`, `stage_eval_gates`, `stage_eval_render`, `stage_eval_run`, `stage_eval_score`, `stage_eval_usage`, `stage_filter`, `stage_form`, `stage_github`, `stage_move`, `stage_moved`, `stage_overlap`, `stage_paths`, `stage_probe`, `stage_references`, `stage_rejected`, `stage_request`, `stage_run_allowlist`, `stage_specs`, `stage_split`, `stage_toolbox`, `stage_tools`, `stage_validate`, `stage_verify`, `stage_verify_eval` | `tests/roadmap/stage/` |
| `implement/` | The implement job: it runs one agent on the change of a Staged or Planned item, to a draft pull request with the final title and body (`devops roadmap implement`). | `consecutive_failures`, `implement`, `implement_deadline`, `implement_outside`, `implement_parallel`, `implement_phases`, `implement_pull`, `implement_report`, `implement_size`, `implement_submit`, `record_clear` | `tests/roadmap/implement/` |
| `phases/` | The phases of a step that runs an agent: the run folder, the clone of `prepare`, the patch of the agent phase and its publish, one commit of the bot for each patch (ADR 0030), the rebase onto main that the agent phases of implement and fix-checks settle as a developer does (#6639), and the one agent run of implement and fix-checks (#8040). | `agent`, `checkout`, `files`, `guard`, `names`, `patch`, `publish`, `rebase` | `tests/roadmap/phases/` |
| `steps/` | The steps of the jobs, one module for each step and one command `devops roadmap step <name>` ([the roadmap jobs](jobs.md#the-contract-of-a-step)). | `comment`, `fix_checks`, `fix_checks_phases`, `fix_conflict`, `fix_conflict_phases`, `infra_apply`, `infra_plan`, `open`, `pages_health`, `ready`, `review`, `review_facts`, `review_judge`, `watch` | `tests/roadmap/steps/` |
| `stores/` | The store interface and its GitHub adapter. A caller opens a store with `get_roadmap_store`. | `github_store`, `store` | `tests/roadmap/stores/` |

Shared top-level modules include `verification_command` (verification command grammar and negative-search parser). The tests of `tests/roadmap/` mirror this layout. A test module of a job or of the stores sits in the directory of its subpackage, with its `__snapshots__` file beside it. A test of a module at the top level of the package stays in `tests/roadmap/`. No check holds the layout since #8041.

The jobs themselves are in [the roadmap workflow](../ROADMAP_WORKFLOW.md).
