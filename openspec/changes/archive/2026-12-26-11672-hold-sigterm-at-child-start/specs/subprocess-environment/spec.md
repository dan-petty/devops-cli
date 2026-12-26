## ADDED Requirements

### Requirement: A SIGTERM while a child starts stops its tree
The process runner SHALL hold SIGTERM and SIGINT in the main thread from before the start of a child until it has the record of the child, for `run`, `spawn_sandbox` and `spawn_attached`. It SHALL then put the first handlers back and send each held signal again, one time and SIGTERM last, also when the start or a handler raises. So the handler stops this child as it stops each recorded child. A signal that the process ignores (`SIG_IGN`) SHALL stay ignored.

#### Scenario: A SIGTERM after the exec or before the record
- **WHEN** a fresh interpreter runs a child that ignores SIGTERM, with `install_sigterm_export()` or inside `sigterm_raises()`, and gets SIGTERM after the exec and before the start returns, or before `_record_child` runs
- **THEN** the interpreter ends with `-SIGTERM` or with 143, the child recorded one SIGTERM, and the child and its grandchild have ended

#### Scenario: A SIGTERM in a start that fails
- **WHEN** a SIGTERM or a SIGINT comes while `subprocess.Popen` starts a program that does not exist
- **THEN** the first handler of that signal runs, and it is in place after the call

#### Scenario: The handler stays
- **WHEN** a call ends normally in the main thread
- **THEN** `signal.getsignal(signal.SIGTERM)` is the object that it was before the call

#### Scenario: Both signals during one start
- **WHEN** SIGTERM and SIGINT come during one start, in each order, the start fails, and both first handlers raise
- **THEN** both handlers ran one time, the exception of the SIGTERM handler goes to the caller, and both first handlers are in place

#### Scenario: A signal while the first handlers go back
- **WHEN** a SIGINT or a SIGTERM comes just before the first handler of SIGTERM is back, and the first handler raises
- **THEN** both first handlers are in place after the call
