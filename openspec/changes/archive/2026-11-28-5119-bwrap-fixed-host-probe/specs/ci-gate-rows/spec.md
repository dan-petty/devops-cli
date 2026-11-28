## MODIFIED Requirements

### Requirement: The bwrap row runs the sandbox contract suites where the host can make a sandbox
The `bwrap` row of `devops ci` SHALL run the bounded `pytest -m bwrap -n 0` contract suites after verifying `bwrap`, `prlimit`, and a fixed `bwrap` host probe without calling `HostSandbox.build_bwrap_args`. If a binary is missing or the probe exits nonzero, it SHALL skip cleanly (also in cache). If the probe times out, the row MUST fail with `timed_out=True` and `skipped=None`.

#### Scenario: A host that can make the sandbox
- **WHEN** `devops ci --only bwrap` runs and the fixed probe `bwrap --unshare-all --ro-bind / / -- true` exits 0
- **THEN** the row starts `uv run pytest -m bwrap -n 0 --timeout=60` with `tests/sandbox/test_host_sandbox.py` and `tests/ai/test_tool_executor_contract.py`

#### Scenario: A broken product sandbox command does not cause a skip
- **WHEN** `HostSandbox.build_bwrap_args` would produce failing arguments, the fixed probe exits 0, and the suite fails
- **THEN** the host check returns `None`, the row runs the suite without skipping, and the row fails

#### Scenario: A host that cannot make the sandbox
- **WHEN** `devops ci --only bwrap` runs and the fixed probe exits 1 with `bwrap: setting up uid map: Permission denied`
- **THEN** the row starts no test, the gate exits 0, and the output shows `[bwrap] skipped: bubblewrap cannot make a sandbox on this host: bwrap: setting up uid map: Permission denied`

#### Scenario: A fixed-probe timeout fails the row
- **WHEN** the fixed host probe raises `subprocess.TimeoutExpired`
- **THEN** `_execute_check_async` returns a `CheckResult` with `passed=False`, `skipped=None`, and `timed_out=True`, and the `bwrap` row exits 1 without showing `skipped`

#### Scenario: A cached verdict keeps the skip
- **WHEN** a full gate passed with the row skipped, and the gate runs again on the same tree
- **THEN** the cached summary shows the row as skipped and starts no command
