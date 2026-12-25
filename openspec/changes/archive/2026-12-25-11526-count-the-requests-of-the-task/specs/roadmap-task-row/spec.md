## ADDED Requirements

### Requirement: The step counts its GitHub requests in the shared windows
The command `devops roadmap step task` SHALL install the shared request windows of its installation with `install_shared_windows` before it sends its first GitHub request, SHALL admit each GitHub request of the step through the installed gate, and SHALL keep no quota ledger file in the pod. A run on a workstation with no `roadmap.state.url` SHALL install no gate.

#### Scenario: A read of the step takes a place in the window
- **WHEN** the step runs with a fake GitHub API and a `valkey-roadmap` fake that holds the sentinel, and the run sends one GitHub read
- **THEN** the observer `RequestWindows` of the same store shows one spent read, equal to the number of requests that the fake GitHub API received

#### Scenario: The gate is installed before the first request
- **WHEN** a test reads the process GitHub request gate at the moment the step sends its first GitHub request
- **THEN** a gate is installed, and the step keeps no quota ledger file

### Requirement: The step fails closed when the store holds no sentinel
When the process acts as the GitHub App and `valkey-roadmap` holds no `roadmap:v1:sentinel`, the command `devops roadmap step task` SHALL end with exit status 75 and SHALL send no GitHub request.

#### Scenario: A store with no sentinel
- **WHEN** the step runs in a process that acts as the GitHub App and `valkey-roadmap` holds no sentinel
- **THEN** the command ends with exit status 75 and the fake GitHub API received no request

### Requirement: A roadmap step module that sends GitHub requests installs the shared windows or names its reason
Each module of `src/devops_cli/commands/roadmap_step_*.py` and `src/devops_cli/roadmap/steps/*.py` that creates a GitHub session SHALL call `install_shared_windows` or SHALL be an entry of the allowlist of the guard test, with a reason.

#### Scenario: A step module that creates a session and installs no window
- **WHEN** the guard reads a step module that calls `get_github_session` with no call to `install_shared_windows` and with no allowlist entry
- **THEN** the guard test fails and names the module path

#### Scenario: An allowlist entry that is no longer needed
- **WHEN** an allowlist entry names a module that calls `install_shared_windows`, or a module that creates no GitHub session, or a module that is no longer a roadmap step module
- **THEN** the guard test fails and names the entry

#### Scenario: An allowlist entry with no reason
- **WHEN** an allowlist entry has an empty reason
- **THEN** the guard test fails and names the entry
