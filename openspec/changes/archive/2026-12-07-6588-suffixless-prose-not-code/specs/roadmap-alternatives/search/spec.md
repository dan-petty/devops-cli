# Spec Delta

## ADDED Requirements

### Requirement: A prose file with no suffix is no code hit
The gate SHALL drop a hit whose path has no suffix and whose file name `identify` reads as plain text, such as `NEWS`, `README`, `CHANGELOG`, `LICENSE`, `AUTHORS`, `COPYING` and `NOTICE`. A path with no suffix that `identify` does not read as plain text, and each path with a suffix that is no prose suffix, SHALL stay a code hit.

#### Scenario: A NEWS file costs no read
- **WHEN** a code hit names the file `NEWS` or `docs/NEWS`
- **THEN** the step keeps no link and sends no read for it

#### Scenario: A build file and a source file with a prose stem stay code
- **WHEN** a code hit names `Dockerfile`, `Makefile`, `HISTORY`, `configure` or `README.c`
- **THEN** the hit is a code hit and the step links it
