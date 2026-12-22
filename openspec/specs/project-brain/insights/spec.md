# project-brain/insights Specification

## Purpose

Defines the weekly project brain aggregate and improve run, its hard caps, its Prometheus egress rule, the `BrainSpendHigh` alert, and its dashboard panels.

## Requirements

### Requirement: Weekly brain run
The CLI and cluster manifests SHALL provide the `brain-weekly` run (`devops roadmap brain weekly`, `aggregate`, and `improve`) under `roadmap.brain.weekly_mode` with default `plan`, reading signals from the fact catalog, writing durable entries under `roadmap:v1:brain-entries:<owner>/<name>`, enforcing hard ceilings (0.50 USD, 50 enriched entries, 5 area checks, and 2 proposals a week), and deduping proposals with `devops-roadmap-insight:<id>`.

#### Scenario: Weekly run in plan mode with confirm
- **WHEN** `devops roadmap brain weekly --confirm` runs while `roadmap.brain.weekly_mode` is `plan`.
- **THEN** The run writes a plan line to the log and sends no GitHub write.

### Requirement: Prometheus egress and BrainSpendHigh alert
The cluster manifests SHALL include NetworkPolicy `roadmap-brain-prometheus-egress` selecting `app.kubernetes.io/name: devops-cli-job` and `app.kubernetes.io/component: roadmap-brain` (with no `row` key), alert `BrainSpendHigh` firing when 7-day brain spend exceeds 1.20 USD, and dashboard panels `proposals 30 days` and `brain spend 7 days`.

#### Scenario: Weekly egress labels
- **WHEN** `roadmap-brain-prometheus-egress` is inspected.
- **THEN** Its `podSelector.matchLabels` holds `app.kubernetes.io/name: devops-cli-job` and `app.kubernetes.io/component: roadmap-brain`, and no `row` key.
