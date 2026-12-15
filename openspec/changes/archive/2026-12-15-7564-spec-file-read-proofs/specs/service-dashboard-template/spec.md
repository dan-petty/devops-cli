## MODIFIED Requirements

### Requirement: The colors are token hex or Grafana color names
Each color of a service dashboard SHALL be the token hex of `color.data.cat.1` or `color.data.cat.2`, which pass 3:1 on the four Grafana backgrounds, or one of the Grafana names `text`, `semi-dark-orange` and `red`. Each color mode SHALL be `fixed`, `thresholds`, `shades` or `continuous-cividis`. The template source SHALL hold no hex color.

#### Scenario: The committed dashboards and a fixture build
- **WHEN** `uv run pre-commit run check-jsonschema --all-files --hook-stage manual` runs and the dashboard builder renders a fixture build
- **THEN** the check reports no color

#### Scenario: A palette color
- **WHEN** a dashboard holds the mode `palette-classic`, the hex `#73bf69`, the name `green` and the light hex of `color.data.cat.3`
- **THEN** the check reports each of them

### Requirement: The Service jobs table shows the live Jobs of the Service
The dashboard of a spec whose `jobs` field is true SHALL hold the table panel `Service jobs: branch, worktree and state`, whose description names the Service jobs table. The table SHALL show the job name, row, repository, item, branch, worktree, state, start time and duration of each live Job from the `kube_job` series of kube-state-metrics, and SHALL link the item to its issue and the branch to its tree on GitHub.

#### Scenario: The builder returns the table
- **WHEN** A test calls the dashboard builder with a spec whose `jobs` field is true.
- **THEN** The table `Service jobs: branch, worktree and state` holds the columns job from `job_name`, row from `label_app_kubernetes_io_component`, repo from `label_roadmap_devops_cli_repo`, item from `label_roadmap_devops_cli_item`, branch from `annotation_roadmap_devops_cli_branch`, worktree from `annotation_roadmap_devops_cli_worktree`, state, start time and duration, and links the item to `https://github.com/<owner>/<repo>/issues/<item>` and the branch to `https://github.com/<owner>/<repo>/tree/<branch>`.

#### Scenario: The state, the start time and the duration read the status series
- **WHEN** `uv run pre-commit run check-jsonschema --all-files --hook-stage manual` runs.
- **THEN** The query of the state column reads `kube_job_status_active`, `kube_job_status_succeeded` and `kube_job_status_failed`, the query of the start time column reads `kube_job_status_start_time`, and the query of the duration column reads `kube_job_status_completion_time` and `kube_job_status_start_time`.

### Requirement: The Job panels filter on the repo, item and job variables
The dashboard of a spec whose `jobs` field is true SHALL offer the variables repo, item and job; the Service jobs table SHALL filter on all three, and the Work log panel SHALL filter on job. The job column of the table SHALL link to the same dashboard with the job variable set to the Job of its row.

#### Scenario: The builder returns the variables
- **WHEN** A test calls the dashboard builder with a spec whose `jobs` field is true.
- **THEN** The dashboard holds the variables `$repo`, `$item` and `$job`, the Service jobs table query holds all three, and the Work log query holds `$job`.

#### Scenario: A selected row sets the job variable
- **WHEN** `uv run pre-commit run check-jsonschema --all-files --hook-stage manual` runs.
- **THEN** One link opens the dashboard of the spec with `var-job=${__value.raw}` and `${__url_time_range}`.
