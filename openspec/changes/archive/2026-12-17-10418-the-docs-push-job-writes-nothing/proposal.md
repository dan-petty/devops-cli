# Proposal: #10418

## Why

The docs push Job files its findings in its `publish` container, which holds no model key. Filing calls intake, which needs the model. In mode `on`, a push Job with a new finding group would fail at its first create.

## What Changes

- The push Job runs `devops roadmap step docs-audit` without `--confirm`, so it writes nothing.
- The weekly CronWorkflow `roadmap-docs-audit` holds the model key and files the findings.

## Capabilities

- `docs-audit-schedule`: the push Job writes nothing.

## Impact

A finding of a docs push waits for the weekly run. A push Job wrote nothing before this change, and it writes nothing after it.

## Feasibility

`k8s/devops/cronjob-runner.yaml` gives `DEVOPS_CLI_AI_API_KEY` only to the container `agent`. The admission policy of the roadmap Service refuses that key in another container. `_file_via_intake` calls `build_intake_model()`.

## Existing Tool Considered

The change removes one argument. It builds no code.
