## ADDED Requirements

### Requirement: Outcome fit uses the three-day held grade gate
`run_weekly_outcome_fit` MUST take the held grade of each job from `evaluate_held_grade` over `JobOutcomeData.daily_snapshots` in place of the one-window `is_job_held` gate, proposing no cap or cut change at 2 consecutive held daily checks and tuning only at 3 or more consecutive held daily checks with ratio >= 0.80.

#### Scenario: Two held daily checks stay untuned and three held daily checks tune
- **WHEN** `run_weekly_outcome_fit` runs on 2 consecutive held daily snapshots and then on 3 consecutive held daily snapshots with ratio >= 0.80
- **THEN** 2 daily checks propose no cap change and open no pull request, and 3 daily checks tune the cap and open one draft pull request

### Requirement: Weekly outcome-fit step command
`devops roadmap step outcome-fit` (`@dry_run_class("request-plan")`) SHALL print one JSON report line and open no pull request without `--confirm`, SHALL pass a `PullWriter` with `--confirm`, and SHALL send zero network requests with `--dry-run`.

#### Scenario: Step modes behave as specified
- **WHEN** `devops roadmap step outcome-fit` runs in plan, `--confirm`, and `--dry-run` modes under `tests/roadmap/test_roadmap_outcome_fit.py`
- **THEN** all mode checks pass with exit 0

### Requirement: Weekly outcome-fit CronWorkflow manifests
`k8s/devops/` SHALL include `cronworkflow-outcome-fit.yaml` (`30 6 * * 1`, `Forbid`), `workflowtemplate-outcome-fit.yaml` (mutex `outcome-fit`, `--skip-if-paused`), and `networkpolicy-outcome-fit.yaml` (Loki TCP 3100), listed in `k8s/devops/kustomization.yaml`, `docs/CLUSTER.md`, and `docs/ROADMAP_WORKFLOW.md`.

#### Scenario: Manifest and doc checks pass
- **WHEN** `tests/commands/k8s/test_k8s_devops_stack.py`, `tests/docs/`, `kubeconform`, `kube-linter`, and `argo-lint` run
- **THEN** all exit 0
