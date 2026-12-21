## ADDED Requirements

### Requirement: Brain proposal counter starts at zero
`devops roadmap brain` SHALL create a zero child of `devops_cli_brain_proposals_total` for each outcome of `PROPOSAL_OUTCOMES` (`accepted`, `refused_no_source`, `refused_gate`, `refused_cap`, `planned_accept`, `planned_refuse` and `planned_refused_cap`) when it starts, before the first proposal decision, with the zero children of `devops_cli_brain_task_runs_total`. A zero sample SHALL NOT change a count.

#### Scenario: The outcome series exist before the first decision
- **WHEN** a test primes the brain task series for the `daily` or the `repair` command and reads the exporter
- **THEN** `devops_cli_brain_proposals_total` holds one sample with the value 0 for each of the 7 outcomes, and one of them matches the `outcome="refused_cap"` selector of the alert `BrainCapRefusals`

#### Scenario: A cap refusal adds to its primed series
- **WHEN** a test primes the brain task series and then counts one outcome `refused_cap`
- **THEN** the series of the outcome `refused_cap` holds the value 0 first and the value 1 after, with the same labels
