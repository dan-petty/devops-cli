## MODIFIED Requirements

### Requirement: The release image jobs of the release workflow are checked
The `devops ci job-time` command SHALL read the jobs `Build`, `Verify` and `Attest & Tag` of `MCP Server Image` and of `Runner Image`, which the Actions API names `Publish / <image> / <job>`, such as `Publish / Runner Image / Build`, in `release.yml` on `main` over their last 10 completed runs. Each job SHALL be one check with a limit of 360 seconds. The command SHALL print the mean of each job and SHALL exit 1 when a mean is over its limit or a read is short.

#### Scenario: Both release image jobs are measured
- **WHEN** the last 10 release runs give the three jobs of both images their own times, the runs between them hold only the release job and one skipped job `Publish`, and the test job is inside its limit
- **THEN** the output names the mean of each of the six jobs, and the command exits 0

#### Scenario: A release image job over the limit files one P0 issue
- **WHEN** the last 10 release runs give `Publish / Runner Image / Verify` 380 seconds each, every other check is inside its limit, and the user runs `devops ci job-time --file-issue`
- **THEN** the command files one issue titled `fix(ci): Publish / Runner Image / Verify averages 380 s, over the 360 s limit` with the labels `type/bug`, `scope/ci`, `status/new` and `priority/p0-critical`, and exits 1

#### Scenario: A mean at the limit files no issue
- **WHEN** each of the last 10 runs of `Publish / Runner Image / Build` took 360 seconds, every other check is inside its limit, and the user runs `devops ci job-time --file-issue`
- **THEN** the command exits 0 and makes no issue request

#### Scenario: A short read of the release runs never passes
- **WHEN** only 2 completed runs of the release workflow hold the release image jobs, and the user runs `devops ci job-time --file-issue`
- **THEN** the command exits 1, its output says that only 2 of the last 10 runs of `Publish / MCP Server Image / Build` were read, and it makes no issue request

#### Scenario: An option reads one check
- **WHEN** the user runs `devops ci job-time --workflow release.yml --job "Publish / Runner Image / Build" --runs 5` and the last 5 release runs gave that job 200 seconds each
- **THEN** the command prints one mean of 200 seconds, reads no other job, and exits 0
