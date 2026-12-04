# command-alerts Specification

## Purpose

The Prometheus alerts over `devops_cli_command_total`, the counter of the commands of each devops process by command group, job and status: a workstation, the roadmap Service and its Jobs.

## Requirements

### Requirement: Commands that fail in a loop warn
`k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL declare the rule group `devops-cli-commands` with the warning alert `DevopsCommandFailuresHigh`. The alert SHALL fire when more than 1000 commands of one command group fail in one hour in one job, for 15 minutes. It SHALL count each job and each command group apart, and it SHALL NOT read the ratio of failed commands.

#### Scenario: A command fails 100 times each minute
- **WHEN** `promtool test rules` evaluates a counter of failed commands of one group and one job that grows by 100 each minute from the minute 0 to the minute 90
- **THEN** `DevopsCommandFailuresHigh` fires with the job and the command at the 30th minute, and it does not fire at the 20th minute or at the 155th minute

#### Scenario: A busy hour, or failures of two jobs or of two groups
- **WHEN** `promtool test rules` evaluates 480 failed commands in one hour, or 600 failed commands in each hour of two jobs of one group and of two groups of one job, beside 12000 commands that succeed
- **THEN** `DevopsCommandFailuresHigh` does not fire
