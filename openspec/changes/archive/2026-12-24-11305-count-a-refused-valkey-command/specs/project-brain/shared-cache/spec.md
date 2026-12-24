## MODIFIED Requirements

### Requirement: The issue cache reads the visibility only after the shared tier answered
In a process that holds no visibility answer for a repository, the issue cache SHALL send one `GET` of the key prefix `valkey:roadmap:v1:issue`, which names no repository, before the visibility read. When that `GET` fails, when the tier failed to build or when its breaker is open, a read SHALL count `fallback`. When the process has no shared tier, a read SHALL count `source`. In each of these cases the cache SHALL send no visibility read and a write SHALL count `skipped`.

#### Scenario: No visibility read without the shared tier
- **WHEN** the `valkey_server` fake has `connected = False`, and a caller reads and writes an entry with a visibility read
- **THEN** the visibility read is not called, `devops_cli_brain_reads_total{store="issue",result="fallback"}` rises by one, and `devops_cli_brain_writes_total{store="issue",result="skipped"}` rises by one

#### Scenario: A command that Valkey refuses counts fallback
- **WHEN** Valkey answers the `GET` of the key prefix with an error reply, such as a refusal of its ACL, and a caller reads and writes an entry with a visibility read
- **THEN** the visibility read is not called, `devops_cli_brain_reads_total{store="issue",result="fallback"}` rises by one, and `devops_cli_brain_writes_total{store="issue",result="skipped"}` rises by one

#### Scenario: A process that holds no shared tier counts source
- **WHEN** a process holds no shared tier, because `valkey.url` is unset or `install_shared_cache_tier(None)` turned the tier off, and a caller reads and writes an entry with a visibility read
- **THEN** the visibility read is not called, `devops_cli_brain_reads_total{store="issue",result="source"}` rises by one, no `devops_cli_brain_reads_total{store="issue",result="fallback"}` sample is counted, and `devops_cli_brain_writes_total{store="issue",result="skipped"}` rises by one
