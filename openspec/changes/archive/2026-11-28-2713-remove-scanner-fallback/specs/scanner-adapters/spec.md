## ADDED Requirements

### Requirement: Scanner base and adapters carry no fallback machinery
`BaseSecurityScanner` and every scanner class in `ScannerRegistry` SHALL NOT define `has_builtin_patterns` or `fallback_scan`, and no file under `src/devops_cli/` SHALL reference `built-in patterns` or `built-in fallback`.

#### Scenario: Registry classes and source scan
- **WHEN** a test inspects `BaseSecurityScanner` and every registered scanner class
- **THEN** none defines `has_builtin_patterns` or `fallback_scan`, and missing binaries produce `unavailable` with no findings

### Requirement: Scanner failures and timeouts return failed outcomes
`BaseSecurityScanner` SHALL return a `failed` outcome when the tool command raises, times out, or exits non-zero without producing findings.

#### Scenario: Timeout, exception, and non-zero non-JSON output
- **WHEN** a fake tool executor times out, raises an exception, or exits with code 2 and non-JSON output
- **THEN** the `ScanOutcome` status is `failed` and its reason names the timeout, exception, or exit code without mentioning built-in patterns

### Requirement: Review report omits built-in patterns state
The AI review pipeline and security pipeline SHALL NOT define `ANALYZER_BUILTIN_PATTERNS` or include `"built-in patterns"` in `CONST_SCAN_STATUS_PRECEDENCE` or `_RAN_STATUSES`.

#### Scenario: Status constants and missing analyzer prediction
- **WHEN** `static_analyzer_states` runs for an analyzer whose binary is missing and no outcome is observed
- **THEN** the predicted state is `not installed`, and neither `CONST_SCAN_STATUS_PRECEDENCE` nor `_RAN_STATUSES` contains `"built-in patterns"`
