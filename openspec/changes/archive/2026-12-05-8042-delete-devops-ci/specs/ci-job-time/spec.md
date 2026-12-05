## MODIFIED Requirements

### Requirement: The test jobs skip the bytecode compile
`setup-toolchain` SHALL take a `compile-bytecode` input with the default `true`, and the `test-shard`, `changed-tests` and Service Image Tests jobs SHALL pass `false`.

#### Scenario: A test job synchronizes dependencies
- **WHEN** the `test-shard` job runs `setup-toolchain` with `compile-bytecode: "false"`
- **THEN** `uv sync` runs without `--compile-bytecode`

#### Scenario: A job that keeps the compile
- **WHEN** a job calls `setup-toolchain` with no `compile-bytecode`
- **THEN** `uv sync` runs with `--compile-bytecode`

## REMOVED Requirements

### Requirement: The mean time of the test job over its last runs is checked
**Reason**: The command `devops ci job-time` and the daily job `Test Job Duration` are deleted (#8042).
**Migration**: The alarm of a slow check returns with the job-time work of #7513. The stage premise reads the run times through `check_job_time` in `devops_cli.roadmap.stage.stage_time`.

### Requirement: The time of a run covers the shard jobs of the check
**Reason**: The command `devops ci job-time` and the daily job `Test Job Duration` are deleted (#8042).
**Migration**: The alarm of a slow check returns with the job-time work of #7513. The stage premise reads the run times through `check_job_time` in `devops_cli.roadmap.stage.stage_time`.

### Requirement: A short read never passes
**Reason**: The command `devops ci job-time` and the daily job `Test Job Duration` are deleted (#8042).
**Migration**: The alarm of a slow check returns with the job-time work of #7513. The stage premise reads the run times through `check_job_time` in `devops_cli.roadmap.stage.stage_time`.

### Requirement: The conclusion of the job counts, not the conclusion of the run
**Reason**: The command `devops ci job-time` and the daily job `Test Job Duration` are deleted (#8042).
**Migration**: The alarm of a slow check returns with the job-time work of #7513. The stage premise reads the run times through `check_job_time` in `devops_cli.roadmap.stage.stage_time`.

### Requirement: Only the wanted runs are read
**Reason**: The command `devops ci job-time` and the daily job `Test Job Duration` are deleted (#8042).
**Migration**: The alarm of a slow check returns with the job-time work of #7513. The stage premise reads the run times through `check_job_time` in `devops_cli.roadmap.stage.stage_time`.

### Requirement: A dry run makes no request
**Reason**: The command `devops ci job-time` and the daily job `Test Job Duration` are deleted (#8042).
**Migration**: The alarm of a slow check returns with the job-time work of #7513. The stage premise reads the run times through `check_job_time` in `devops_cli.roadmap.stage.stage_time`.

### Requirement: The workflow runs the check on main
**Reason**: The command `devops ci job-time` and the daily job `Test Job Duration` are deleted (#8042).
**Migration**: The alarm of a slow check returns with the job-time work of #7513. The stage premise reads the run times through `check_job_time` in `devops_cli.roadmap.stage.stage_time`.

### Requirement: A mean over the limit has one P0 issue
**Reason**: The command `devops ci job-time` and the daily job `Test Job Duration` are deleted (#8042).
**Migration**: The alarm of a slow check returns with the job-time work of #7513. The stage premise reads the run times through `check_job_time` in `devops_cli.roadmap.stage.stage_time`.

### Requirement: The alarm issue holds the report one time
**Reason**: The command `devops ci job-time` and the daily job `Test Job Duration` are deleted (#8042).
**Migration**: The alarm of a slow check returns with the job-time work of #7513. The stage premise reads the run times through `check_job_time` in `devops_cli.roadmap.stage.stage_time`.

### Requirement: No issue request without a breach
**Reason**: The command `devops ci job-time` and the daily job `Test Job Duration` are deleted (#8042).
**Migration**: The alarm of a slow check returns with the job-time work of #7513. The stage premise reads the run times through `check_job_time` in `devops_cli.roadmap.stage.stage_time`.

### Requirement: The release image jobs of the release workflow are checked
**Reason**: The command `devops ci job-time` and the daily job `Test Job Duration` are deleted (#8042).
**Migration**: The alarm of a slow check returns with the job-time work of #7513. The stage premise reads the run times through `check_job_time` in `devops_cli.roadmap.stage.stage_time`.

### Requirement: The DevContainer Image job of its pull request runs is checked
**Reason**: The command `devops ci job-time` and the daily job `Test Job Duration` are deleted (#8042).
**Migration**: The alarm of a slow check returns with the job-time work of #7513. The stage premise reads the run times through `check_job_time` in `devops_cli.roadmap.stage.stage_time`.

### Requirement: The DevContainer Image alarm files one P0 issue over the limit
**Reason**: The command `devops ci job-time` and the daily job `Test Job Duration` are deleted (#8042).
**Migration**: The alarm of a slow check returns with the job-time work of #7513. The stage premise reads the run times through `check_job_time` in `devops_cli.roadmap.stage.stage_time`.

### Requirement: A check with no branch is named by its event
**Reason**: The command `devops ci job-time` and the daily job `Test Job Duration` are deleted (#8042).
**Migration**: The alarm of a slow check returns with the job-time work of #7513. The stage premise reads the run times through `check_job_time` in `devops_cli.roadmap.stage.stage_time`.
