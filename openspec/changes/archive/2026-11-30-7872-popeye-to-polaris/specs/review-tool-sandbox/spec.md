## REMOVED Requirements

### Requirement: Popeye reads the user database of the host
**Reason**: Popeye is gone (#7872). Polaris 10.2.7 starts with no user database, so no tool of the `kube-api` profile gets `/etc/passwd`.
**Migration**: None.

### Requirement: Only Popeye selects the kube-api network profile
**Reason**: Polaris replaces Popeye (#7872).
**Migration**: The added requirement of this change names Polaris.

## MODIFIED Requirements

### Requirement: Each scanner names the network of its scan
Every scanner of the scanner registry other than Polaris SHALL select no network. Polaris SHALL select `kube-api` for the context of its scan, and for the current context when the scan names none or names `current`.

#### Scenario: The network of each scanner
- **WHEN** each scanner of the scanner registry gives the network of a scan of the context `example`
- **THEN** Polaris gives `kube-api` for the context `example`, and every other scanner gives no network

### Requirement: The direct executor runs no network profile
The direct executor SHALL refuse a request that selects a network profile, and start nothing.

#### Scenario: The direct executor and the profile
- **WHEN** the direct executor gets a Polaris request that selects `kube-api`
- **THEN** it raises `SandboxError` and starts nothing

### Requirement: A kube-api run reaches the API server only through a read-only proxy
The sandbox executor SHALL run a request that selects `kube-api` as one command. Outside the sandbox, that command SHALL start `kubectl proxy` under `setpriv --pdeathsig KILL`, on a Unix socket in a scratch directory, for the context of the request. The proxy SHALL refuse the methods POST, PUT, PATCH and DELETE, and the exec, attach, port-forward and proxy paths.

#### Scenario: The command outside the sandbox
- **WHEN** the sandbox executor runs a Polaris request that selects `kube-api` for the context `example`
- **THEN** the command starts the host script with the socket, `setpriv`, `kubectl`, `example`, the two filters and `socat`, then bubblewrap

### Requirement: A kube-api sandbox has no network of its own
The sandbox of a `kube-api` request SHALL keep `--unshare-all` with no `--share-net`, SHALL bind the scratch directory read-only, and SHALL relay `127.0.0.1:8001` to the socket with `socat` before the tool starts under `prlimit`.

#### Scenario: The command in the sandbox
- **WHEN** the sandbox executor runs a Polaris request that selects `kube-api`
- **THEN** bubblewrap runs with `--unshare-all` and no `--share-net`, binds the scratch directory read-only, and starts the sandbox script with `socat`, the socket and the port 8001, then `prlimit` and Polaris

## ADDED Requirements

### Requirement: Only Polaris selects the kube-api network profile
The sandbox SHALL have one network profile, `kube-api`, which a `ToolRequest` selects with `network`. A request SHALL be refused when it selects `kube-api` for a tool other than `polaris`, or when it selects `kube-api` and names a `program`. The sandbox executor SHALL refuse to build the command of a request that selects no network profile with a relay to the API server, and of a request that selects `kube-api` with no relay.

#### Scenario: Another tool selects the profile
- **WHEN** a request for the tool of any scanner of the scanner registry other than Polaris selects `kube-api`
- **THEN** the request is refused

#### Scenario: Polaris from another program
- **WHEN** a request for `polaris` selects `kube-api` and names a program
- **THEN** the request is refused

#### Scenario: A relay for a request with no profile
- **WHEN** the sandbox executor builds the command of a Gitleaks request with the relay of a `kube-api` run
- **THEN** it raises `SandboxError` and starts nothing
