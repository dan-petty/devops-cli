## ADDED Requirements

### Requirement: A private answer removes the issue keys of the repository
When the visibility check gives private for a process that sends no `sweep` ACL user, the issue cache SHALL remove each key `valkey:roadmap:v1:issue:<owner>/<name>:<number>` of that repository using `SCAN` with `COUNT 500` within a budget of 5 s and 10,000 keys followed by `UNLINK`, so the shared tier holds no issue record of a repository later than 1 hour after it becomes private unless the process sends `sweep`.

#### Scenario: A repository that became private
- **WHEN** A store writes the issue keys of `dan-petty/devops-cli` and of `dan-petty/devops-cli-2` on the `valkey_server` fake, and a store of a new process with no ACL user reads an issue of `dan-petty/devops-cli` while the visibility read gives `isPrivate: true`
- **THEN** The fake holds no key with the prefix `valkey:roadmap:v1:issue:dan-petty/devops-cli:`. It keeps each key with the prefix `valkey:roadmap:v1:issue:dan-petty/devops-cli-2:`. `devops_cli_brain_writes_total{store="issue",result="removed"}` rises by one.

#### Scenario: A scan that passes the budget stops soft
- **WHEN** A store writes issue keys of `dan-petty/devops-cli`, and during removal by a new process with no ACL user the `clock` fixture advances past 5 s on `SCAN`
- **THEN** Removal stops, no `UNLINK` is sent after the budget passes, `devops_cli_valkey_cache_errors_total{op="scan",error="budget"}` rises by one, and no error reaches the caller.

### Requirement: The sweep user keeps the issue keys
A process that sends the `sweep` ACL user SHALL NOT remove the issue keys of a private repository.

#### Scenario: A private repository under the sweep user
- **WHEN** A store writes the issue keys of a repository on the `valkey_server` fake, and a store of a new process that sends the `sweep` user reads an issue while the visibility read gives `isPrivate: true`
- **THEN** The fake keeps each issue key of the repository, and `devops_cli_brain_writes_total{store="issue",result="removed"}` does not rise.

### Requirement: A failed tier fails the removal soft
A removal whose `SCAN` or `UNLINK` command fails SHALL raise no error to the caller, SHALL send no further command, and SHALL count the failure.

#### Scenario: The tier stops before the removal
- **WHEN** A store of a new process with no ACL user reads an issue of a repository whose visibility read gives `isPrivate: true`, and the `valkey_server` fake has `connected = False` before the removal
- **THEN** The read returns no entry and no error reaches the caller. The fake receives no `UNLINK`. `devops_cli_valkey_cache_errors_total{op="scan",error="connection"}` rises by one.

## MODIFIED Requirements

### Requirement: A private repository's issue entries are shared only under the sweep user
The issue cache SHALL take repository visibility from the listing snapshot check. Without the `sweep` ACL user, a process SHALL send no entry command for a private or unknown repository, SHALL remove existing repository keys once per private answer so none stay past 1 hour after turning private, and SHALL keep no entry in memory.

#### Scenario: Private repository
- **WHEN** a store reads one issue of a repository two times, the visibility read gives `isPrivate: true`, and the process sends no ACL user
- **THEN** the `valkey_server` fake holds no key, GitHub gets one visibility read and two requests of the issue, and `devops_cli_brain_reads_total{store="issue",result="private"}` and `devops_cli_brain_writes_total{store="issue",result="private"}` each rise by two

#### Scenario: An issue that the Service opens in a private repository
- **WHEN** a store opens an issue in a repository whose visibility read gives `isPrivate: true`, and the process sends no ACL user
- **THEN** the `valkey_server` fake holds no key, GitHub gets the visibility read after the write, and `devops_cli_brain_writes_total{store="issue",result="private"}` rises by one

#### Scenario: Private repository under the sweep user
- **WHEN** a store reads one issue of a private repository two times and the process sends the `sweep` user
- **THEN** the `valkey_server` fake holds the key of the issue, and GitHub gets one visibility read and one request of the issue

#### Scenario: Public repository
- **WHEN** a store reads an issue of a repository whose visibility read gives `isPrivate: false`, and a store of a new process reads the same issue
- **THEN** the `valkey_server` fake holds the key of the issue, GitHub gets one request of the issue and one visibility read for each process, and the counters of the store `issue` count one `source` read, one `shared` read and one `shared` write

#### Scenario: Unknown visibility
- **WHEN** a store reads one issue of a repository two times and the visibility read fails with `API rate limit exceeded`
- **THEN** the `valkey_server` fake holds no key, GitHub gets one visibility read and two requests of the issue, and each of the two counters counts `unknown` two times for the store `issue`
