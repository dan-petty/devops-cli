# ci-fail-to-pass Specification

## Purpose
When the fail-to-pass check runs on a pull request, what the replay reads, and what its report tells the author: only a fix that changes the code under `src/` or a gate check must show a changed test that fails on its base, or a case of a changed gate check that fails on its base and passes on its head.

## Requirements

### Requirement: The replay reads no title, label or body
`devops test fail-to-pass` SHALL take no pull request title, label or body. It SHALL fail unless at least one changed test fails on base, or errors there at collection or setup, or a case of a changed gate check fails on base and passes on head.

#### Scenario: An escape line in the environment
- **WHEN** `PR_TITLE` is `feat(ci): add a check`, `PR_BODY` holds `Fail-to-pass: not applicable: the tests pass on base`, and every changed test passes on base
- **THEN** `devops test fail-to-pass --base main` exits 1 and prints no `not applicable` line

#### Scenario: The removed options
- **WHEN** `devops test fail-to-pass` gets `--title`, `--labels` or `--body`
- **THEN** it exits 2 as for an unknown option

### Requirement: A replay that cannot run names the next step

When the replay's pytest is interrupted, stops with an internal or usage error, passes the
process-runner limit, or writes no complete JUnit report, the check SHALL fail, and its report
SHALL tell the author to merge the change to the test harness or the dependencies first, in a pull
request that is not a fix.

#### Scenario: pytest stops with an internal error

- **WHEN** the replay's pytest exits with status 3 and writes no JUnit report
- **THEN** the command exits 1, and its report says that the replay could not run and to merge the change to the test harness or to the dependencies first, in a pull request that is not a fix

### Requirement: A host path guard failure refuses the replay
`devops test fail-to-pass` SHALL treat a replay as not satisfied when a failure or an error of the replay carries the message `host path reached without a fake`, which the host path guard of the test harness writes, and its report SHALL name the tests that carry it and the two causes: a path that the harness does not allow, and a path that a test reads with no fake.

#### Scenario: A host path guard failure
- **WHEN** a changed test fails on base and another test of the replay fails with `Failed: host path reached without a fake: <checkout>/.git/worktrees/tree/HEAD`
- **THEN** the command exits 1, and its report says that the host path guard of the test harness stopped the replay, names the second test and names the two causes

#### Scenario: A host path guard error on teardown
- **WHEN** a test of the replay errors on teardown with `Failed: host path reached without a fake`
- **THEN** the command exits 1 and the report names that guard failure

### Requirement: A network, process or keyring edge failure keeps the replay valid
`devops test fail-to-pass` SHALL NOT treat the message of the network, process or keyring guard of the test harness as a reason to refuse a replay, since a fix that stops code from reaching an edge proves itself by a changed test that fails on base at that edge.

#### Scenario: A changed test fails at a process edge
- **WHEN** a changed test fails on base with `Failed: process edge reached without a fake: gh api user`
- **THEN** the replay is satisfied

### Requirement: An unchanged test that still fails on the head refuses the replay
`devops test fail-to-pass` SHALL treat a replay as not satisfied when an unchanged test fails or errors on base and does not pass on the head, or when it passes on the plain merge base. It SHALL NOT refuse the replay for an unchanged test that fails or errors on the plain merge base and passes on the head.

#### Scenario: An unchanged test fails
- **WHEN** a changed test file holds one changed test that fails on base and one unchanged test that fails on base and does not pass on the head
- **THEN** the command exits 1, and its report says that a test the fix does not change does not pass on the head and names the unchanged test

#### Scenario: An unchanged test errors
- **WHEN** a changed test file holds one changed test that errors on base and one unchanged test that errors on base, passes on the plain merge base, and passes on the head
- **THEN** the command exits 1, and its report says that a test the fix does not change does not pass on the head and names the unchanged test

#### Scenario: An unchanged test that the head repairs
- **WHEN** a changed test file holds one changed test that fails on base and one unchanged test that fails on base, fails on the plain merge base, and passes on the head
- **THEN** the command exits 0, and its report names the unchanged test as repaired on the head

#### Scenario: An unchanged test that passes on the plain merge base refuses the replay
- **WHEN** a changed test file holds one changed test that fails on base and one unchanged test that fails on base, passes on the plain merge base, and passes on the head
- **THEN** the command exits 1, and its report says that a test the fix does not change fails on base and names the unchanged test

#### Scenario: A comment changes no test
- **WHEN** the head of a test only adds a comment or a blank line to a test that fails on base
- **THEN** the test counts as unchanged

#### Scenario: A changed helper changes every test
- **WHEN** the head of a changed test file changes a helper of that file, and a test that calls the helper and that the fix leaves alone fails on base
- **THEN** the replay is satisfied

### Requirement: One new test that fails on base keeps the replay valid
`devops test fail-to-pass` SHALL treat a test that the fix adds as changed, so a fix with one new test that fails on base is satisfied when no failure carries the message of the host path guard.

#### Scenario: The only test of the file is new
- **WHEN** a fix adds one test to a test file and the replay fails that test with an assertion
- **THEN** the replay is satisfied

### Requirement: The head run of a named head uses a worktree of that head
For `--head HEAD`, `devops test fail-to-pass` SHALL run the head row and the head replay of the unchanged failures in the working tree, so an uncommitted change counts. For another head, it SHALL run both in one detached worktree of that head, and remove that worktree after the runs.

#### Scenario: A named head
- **WHEN** the command runs with `--head feature` for a fix that changes a gate check
- **THEN** it adds one detached worktree of `feature`, runs the head row there, and removes the worktree

#### Scenario: A named head with an unchanged failure
- **WHEN** the command runs with `--head feature` for a fix whose base replay holds an unchanged failure
- **THEN** it runs the head replay of those test files in the same worktree

#### Scenario: The default head
- **WHEN** the command runs with the default `--head HEAD` and the base replay holds an unchanged failure
- **THEN** it runs the head replay in the working tree and adds no worktree

### Requirement: The report names a repaired test
`devops test fail-to-pass` SHALL name in its report each test that the fix does not change, that fails or errors on the plain merge base and that passes on the head, and each unchanged test file whose file-level collection error on the plain merge base is followed by at least one head case and only passing head cases for that file, as repaired on the head.

#### Scenario: A repaired test in the report
- **WHEN** an unchanged test fails on base, fails on the plain merge base, and passes on the head
- **THEN** the report holds a line that names the test and says that the head repairs it

#### Scenario: All head cases of a file with a collection error pass
- **WHEN** the base and plain merge base reports hold an error case with the module-path id of an unchanged test file and the head report holds passing cases for each test of that file
- **THEN** `_repaired_and_refused` counts the file as repaired and does not refuse it

### Requirement: A head replay that cannot run refuses the replay

`devops test fail-to-pass` SHALL treat a replay as not satisfied when the head replay of the test
files that hold an unchanged failure is interrupted, stops with an internal or usage error, passes
the process-runner limit, or writes no complete JUnit report. Its report SHALL name the head run
and pytest's exit status, or the limit when pytest passed it.

#### Scenario: A head replay that writes no complete report

- **WHEN** the head replay of the test files that hold an unchanged failure writes no complete JUnit report
- **THEN** the command exits 1, and its report says that the replay could not run on the head and names pytest's exit status

#### Scenario: A head replay that passes the process-runner limit

- **WHEN** the head replay stops after `DEFAULT_SUBPROCESS_TIMEOUT_SECONDS`
- **THEN** the command exits 1, and its report names the limit and the test files and prints no pytest exit status

### Requirement: The dry run lists the head replay
`devops test fail-to-pass --dry-run` SHALL list the head replay of the test files that hold an unchanged failure with the condition `a test that failed or errored on base is unchanged`, and SHALL start no process.

#### Scenario: A dry run of the head replay
- **WHEN** `devops test fail-to-pass --dry-run` runs
- **THEN** the plan lists the head pytest run with the condition `a test that failed or errored on base is unchanged`, and the process fake records no call

### Requirement: A changed test that errors on base proves the fix
`devops test fail-to-pass` SHALL count a changed test that errors on base at collection or setup as a proof of the fix, as it counts a changed test that fails in the call phase. An error at teardown SHALL NOT prove the fix. A collection error names a whole test file: it SHALL count as changed when the syntax tree of the file differs from the merge base or the file is new. The report SHALL name each changed test that proves the fix.

#### Scenario: The only changed test file fails to collect on base
- **WHEN** the fix changes `tests/test_sample.py`, and the replay reports only a collection error of `tests.test_sample`
- **THEN** the command exits 0, and its report names `tests.test_sample` as errored on base and as the proof of the fix

#### Scenario: A changed test errors on setup
- **WHEN** a changed test errors on base with `failed on setup with "AttributeError: module has no attribute 'new_field'"`
- **THEN** the replay is satisfied

#### Scenario: A changed test errors only at teardown
- **WHEN** the only changed test passes in the call phase on base and errors with `failed on teardown with "AttributeError: fixture has no attribute 'close'"`
- **THEN** the replay is not satisfied, and its report says that a fix needs a changed test that fails on base, or that errors there at collection or setup

#### Scenario: A comment does not change an errored file
- **WHEN** the head of a test file adds only a comment, and the file fails to collect on base
- **THEN** the command exits 1, and its report says that a test the fix does not change does not pass on the head and names the file

### Requirement: The replay keeps the addopts of the tree
The pytest run of the replay SHALL keep the `addopts` of the tree that it runs in, and SHALL start no xdist worker. A test that reads `addopts` SHALL pass in the replay when it passes in a normal run.

#### Scenario: A test reads addopts in the replay
- **WHEN** the replay runs a test that reads `addopts` and the number of xdist workers, in a project whose `addopts` give `-n 2`
- **THEN** the test reads the `addopts` of the project and 0 workers, and the JUnit report of the replay gives it as passed

### Requirement: A test that records a JUnit property passes in the replay

The replay SHALL write its JUnit report in a family that holds the property of a test, so a test
that calls `record_property` passes in the replay when it passes in a normal run. The suite turns
every warning into an error, and pytest warns that `record_property` records into no `xunit2`
report, which the default family writes.

#### Scenario: A test records a property

- **WHEN** the replay runs a test that calls `record_property` in a project whose `filterwarnings`
  turns a warning into an error
- **THEN** the JUnit report of the replay gives the test as passed and holds its property

### Requirement: File-level collection error without passing head cases is refused
`_repaired_and_refused` SHALL refuse a file-level collection error when any head case of that file does not pass or when the head report holds no case for that file.

#### Scenario: One head case of the file fails
- **WHEN** the plain merge base report holds an error case with the module-path id of a test file and the head report holds a failing case for one test of that file
- **THEN** `_repaired_and_refused` refuses the file

#### Scenario: The head report has no case for the file
- **WHEN** the plain merge base report holds an error case with the module-path id of a test file and the head report holds no case for that file
- **THEN** `_repaired_and_refused` refuses the file

### Requirement: Documentation states the error rule
The `Fail-to-Pass Evidence` section of `CONTRIBUTING.md` SHALL state that an unchanged test is repaired when it fails or errors on the plain merge base and that a file-level collection error is repaired when every head case of that file passes.

#### Scenario: The documentation check passes
- **WHEN** `uv run pre-commit run docs-check --hook-stage manual --all-files` runs on the branch
- **THEN** the command exits 0 and the docs row reports no stale document

### Requirement: Phase reader follows real pytest
The fail-to-pass test suite SHALL include a test that runs real pytest on a module with a collection error and on tests with setup and teardown errors and asserts the phase (`collection`, `setup`, `teardown`) that `TestCaseOutcome.error_phase` reads from the JUnit XML.

#### Scenario: Real pytest collection and setup errors
- **WHEN** the test runs pytest in a subprocess on a temporary directory that holds a module whose import raises and a test whose fixture raises, then parses the JUnit XML
- **THEN** `TestCaseOutcome.error_phase` reads `'collection'` for the module case and `'setup'` for the fixture setup case

### Requirement: A changed support file takes the base version
The replay SHALL write the base version of each changed file under `tests/` that is neither a `tests/**/test_*.py` module, when the base holds that path.

#### Scenario: Changed support module and tests conftest
- **WHEN** the changed files hold `src/devops_cli/core/fail_to_pass.py`, `tests/support/base_replay.py`, and `tests/conftest.py`, and the base holds both `tests/` paths
- **THEN** the base worktree holds the base versions of `tests/support/base_replay.py` and `tests/conftest.py` when pytest starts

### Requirement: The dry run lists the base support file reads
`devops test fail-to-pass --dry-run` SHALL list each git read (`ls-tree` and `cat-file`) of the base version of a changed support file and SHALL start no process.

#### Scenario: A dry run of a support file fix
- **WHEN** `uv run devops test fail-to-pass --dry-run` runs
- **THEN** the plan lists git `ls-tree` and `cat-file` requests for `<changed support file>` and `process_fake` records no call

### Requirement: The contributing guide states the base support file rule
`CONTRIBUTING.md` SHALL state that the replay writes the base version of each changed support file under `tests/` (such as `tests/conftest.py` or `tests/support/` modules) while keeping the head version of changed test modules, and that a new helper imported on base belongs in a new support file or the changed test file.

#### Scenario: Contributing guide documents base support replay
- **WHEN** the fail-to-pass section of `CONTRIBUTING.md` is read
- **THEN** it states that changed `tests/conftest.py` and `tests/support/` modules replay at their base version and new helpers go in a new file or the changed test file

### Requirement: The check runs only for a fix that changes the code under src
The workflow `Fail-to-Pass Test Replay` SHALL run for a pull request that changes a `.py` file under `src/` outside the knowledge base, and its job SHALL run only for a fix title. A change of a path under `tests/gate/` starts nothing, because the directory no longer exists.

#### Scenario: A change of source code
- **WHEN** a pull request with a fix title changes a `.py` file under `src/devops_cli/`
- **THEN** the job runs

### Requirement: A fix that changes no source code needs no failing proof
`devops test fail-to-pass` SHALL pass with no replay when the fix changes no source code. A `.py` file under `src/` outside the knowledge base is source code only when its syntax tree differs between the merge base and the head, so a change of comments or layout needs no failing test. A file that is new, a file that does not parse and a change of a docstring count as a change.

#### Scenario: A fix of documents
- **WHEN** a fix changes only documents
- **THEN** the command exits 0 and names no replay

#### Scenario: A fix of comments
- **WHEN** a fix changes only comments or layout of `.py` files under `src/`
- **THEN** the command exits 0 and names no replay

#### Scenario: A fix of code with no test
- **WHEN** a fix changes the code of a `.py` file under `src/` and changes no test
- **THEN** the command exits 1

### Requirement: The job that runs the check holds promtool on PATH

The job `fail-to-pass` of `.github/workflows/fail-to-pass.yml` SHALL copy `promtool` from the devtools image with `.github/actions/devtools-commands`, and SHALL add the directory that the action outputs to `PATH` in the step after it, before the step `Replay changed tests against base`. It SHALL name no version of its own and SHALL run no download.

#### Scenario: The workflow checks pass

- **WHEN** a developer runs `uv run pre-commit run actionlint --hook-stage manual --all-files` and `uv run pre-commit run zizmor --hook-stage manual --all-files` on the branch
- **THEN** both hooks exit 0 and report no finding for `.github/workflows/fail-to-pass.yml`

#### Scenario: A fix whose only proof is a promtool rule case

- **WHEN** a fix pull request changes a test module `test_*.py` under `tests/prometheus/` that runs promtool and a line under `src/` that the `paths` filter matches, after the merge of this change
- **THEN** the log of the job `Fail-to-Pass Check` holds no `promtool is not installed` line, and the job passes
- **AND** a changed YAML case under `tests/fixtures/prometheus_rules/` is a support file (`is_support_file` in `src/devops_cli/core/fail_to_pass.py`), so it is no proof alone: a pull request that changes only such a case and a line under `src/` gives a report with no outcome, and the check fails

### Requirement: A replay that stops at the process-runner limit names the limit

When a replay stops after `DEFAULT_SUBPROCESS_TIMEOUT_SECONDS`, the report SHALL name the limit and
each test file of the replay, and SHALL NOT print a pytest exit status that pytest did not return.
The base, plain-base and head replays SHALL use this report.

#### Scenario: The base replay passes the limit

- **WHEN** the base replay stops after `DEFAULT_SUBPROCESS_TIMEOUT_SECONDS`
- **THEN** the command exits 1, the report names the limit and the test files, and it prints no traceback or pytest exit status
