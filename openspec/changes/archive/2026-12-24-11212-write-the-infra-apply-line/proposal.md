# Proposal: #11212

## Why
The phase `publish` of `devops roadmap step infra-apply` writes its result line only to OpenTelemetry. The job metrics read the container log in Loki, so they miss each apply that the Service runs in phases.

## What Changes
- Each phase of `devops roadmap step infra-apply` writes the result lines that it logs to stderr, as `infra-plan` does.
- The test of the selector reads the stderr of the command and not `caplog`.

## Capabilities
- `infra-apply`: `publish` writes the `infra_apply` line to the stderr of the command.

## Impact
The grades count each apply from the release on. No manifest, query, rule or alert changes. The pull request of this change also delivers #11250, which corrects the same fault in the sweep.

## Feasibility
- A test that reads the stderr of the command fails on the base: `publish` puts no result line there.
- `job_lines_to_stderr` already does this work for the phases of `infra-plan` (#10326).

The change fits one pull request.

## Existing Tool Considered
`job_lines_to_stderr` of `src/devops_cli/roadmap/job_result.py` does the work. The change adds no tool and no dependency.
