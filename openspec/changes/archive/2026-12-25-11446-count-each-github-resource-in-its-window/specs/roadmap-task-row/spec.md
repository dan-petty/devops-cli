# Spec Delta

## MODIFIED Requirements

### Requirement: The step counts its GitHub requests in the shared windows
The command `devops roadmap step task` SHALL install the shared request windows of its installation with `install_shared_windows` before it sends its first GitHub request, SHALL admit each GitHub request of the step through the installed gate, and SHALL keep no quota ledger file in the pod. A run on a workstation with no `roadmap.state.url` SHALL install no gate.

#### Scenario: A read of the step takes a place in the window
- **WHEN** the step runs with a fake GitHub API and a `valkey-roadmap` fake that holds the sentinel, and the run sends one GitHub read of the resource `core`
- **THEN** the observer `RequestWindows` of the same store shows one spent read, equal to the number of requests that the fake GitHub API received

#### Scenario: The gate is installed before the first request
- **WHEN** a test reads the process GitHub request gate at the moment the step sends its first GitHub request
- **THEN** a gate is installed, and the step keeps no quota ledger file
