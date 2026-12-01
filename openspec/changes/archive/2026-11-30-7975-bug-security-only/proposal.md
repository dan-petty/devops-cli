# Proposal: #7975

## Why

The owner decided on 2026-11-30 that the plan and implement jobs of the Service take only bug and security items. The stage job took every Ready item, and the implement job had no setting for its filter.

## What Changes

- New setting `roadmap.implement.filter`, with the default `status=ready` and `status=planned`. `--filter` still replaces it for one run.
- The Service config names `type=bug` and `type=security` in the stage and the implement filter.

## Capabilities

- Modified: `roadmap-implement-job/selection`, `roadmap-service-deployment`.

## Impact

- A Ready or Planned item of another type gets no stage Job and no implement Job. Its Status and its plan stay.
- An open plan or delivery pull request of another type stays open. The rows `fix_checks` and `fix_plan` do not read these filters.
- The cluster takes the change when a release holds it and the environment pins that release.

## Feasibility

`roadmap.stage.filter` already takes `type=` entries (`src/devops_cli/roadmap/stage/stage_filter.py`), and `.github/labels.yml` declares `type/bug` and `type/security`. The implement job named its filter as the constant `DEFAULT_IMPLEMENT_FILTERS`, and `_takeable_status` holds the Status rule apart from the filter.

## Existing Tool Considered

The label filter of the stage job. The implement job takes the same form.
