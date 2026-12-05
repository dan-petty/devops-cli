# check-definitions Delta Specification

## MODIFIED Requirements

### Requirement: The Makefile holds the targets of a developer and of CI
The Makefile SHALL hold the targets `install`, `lint`, `test`, `test-bwrap`, `test-openspec` and `build`. `make test` SHALL accept `SHARD` and `SHARDS`, and with `SHARDS` above 1 it SHALL pass the test files of that shard to pytest and check no coverage floor.

#### Scenario: A shard names its test files
- **WHEN** a person runs `make -n test SHARD=2 SHARDS=6`
- **THEN** the command shows one `pytest` call with the test files of shard 2 and with `--cov-fail-under=0`

#### Scenario: The openspec target runs the contract cases
- **WHEN** a person runs `make -n test-openspec`
- **THEN** the command shows `openspec_contract` selection on `tests/openspec/test_openspec_contract.py`

### Requirement: The check jobs of CI run the hooks and the targets
The jobs `Static Analysis` and `Tests & Coverage` of `.github/workflows/ci.yml` SHALL run `make lint`, `make test-bwrap`, `make test-openspec` and `make test`.

#### Scenario: The check jobs show the hooks and the targets
- **WHEN** a person opens the run of `ci.yml` on a pull request
- **THEN** the `Static Analysis` log shows `pre-commit run --all-files`, `make test-bwrap` and `make test-openspec`, and the test jobs show `make test`
