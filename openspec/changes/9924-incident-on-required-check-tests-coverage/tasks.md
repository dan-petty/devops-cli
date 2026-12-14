# Tasks

## 1. The check log names the failing test

Kind: other.
Reads: `.github/workflows/ci.yml`, `src/devops_cli/roadmap/incident.py`, `docs/SDLC.md`.
Changes: no file. One comment on #9924.

- [ ] 1.1 Find the push run of `main` at `718615a8f` and read its failed log. `devops gh run list --branch main --workflow ci.yml --limit 30 --json databaseId,headSha,conclusion` gives the run whose `headSha` starts with `718615a8f`, and `devops gh run view <run_id> --log-failed` gives the failed job and step. Write down the run id, the failing test id (`FAILED <path>::<test>`) or the name of the step that ended at its limit, and the last 30 lines of the failure.
  Verification: `$ uv run devops gh run list --branch main --workflow ci.yml --limit 30 --json databaseId,headSha,conclusion`
- [ ] 1.2 Post one comment on #9924 with the run id, the failing test id or the failed step, the last 30 lines of the failure, and the class of the cause: `test` for a `FAILED` line, `shard-limit` for a shard step that ended at its limit, `coverage-floor` for `coverage report` under `fail_under`. This comment is the record that the repair answers the incident, and it decides the file set of group 3.
  Verification: `$ uv run devops gh issue view 9924 --comments`

## 2. The regression test fails before the repair

Kind: behavior.
Reads: the test module that task 1.2 names.
Changes: the test module that task 1.2 names, at `tests/<package path>/test_<module>.py`.

- [ ] 2.1 Write the regression test in the module that task 1.2 names, as `test_<the behavior>_<the condition>`. It asserts the behavior that the failing test of the log asserts, and it drives the path that the log shows, so the cause of the failure reaches the test. For the class `test`, it repeats the failing case enough times that the nondeterminism shows in one run. It reads no manifest and no config file, and it patches no `devops_cli` name (`docs/TESTING.md:61`, `docs/TESTING.md:93`).
  Verification: `$ uv run pytest -n 0 -q tests/<package path>/test_<module>.py -k <the test name>`
- [ ] 2.2 Prove that the test fails before the repair. Run it 20 times on the tree before group 3 changes a file, each run with another order, and record in the comment of task 1.2 the number of runs that failed. At least one run fails.
  Verification: `$ for i in $(seq 20); do uv run --no-sync pytest -n 0 -q -p randomly tests/<package path>/test_<module>.py -k <the test name> || echo "failed on run $i"; done`

## 3. The repair

Kind: behavior.
Reads: the file set of the class of task 1.2.
Changes: the file set of the class of task 1.2.

- [ ] 3.1 Repair the cause that task 1.2 records, in the file set of its class:
  - Class `test`: the test module that the log names. Remove the cause of the nondeterminism, such as a shared path, a clock, a leftover file or an order that the test assumes, and keep every assertion that the failing test held.
  - Class `shard-limit`: `tests/module_durations.json`, which the split reads. Add the test file that the log shows in the slow shard and that the record lacks, with the seconds that `uv run pytest -n 0 <that file> --durations=0` prints. `uv run --no-sync python -m devops_cli.core.test_shards <k> 6` prints the files of shard `k`.
  - Class `coverage-floor`: the test module of the source file that `coverage report` names as uncovered.
  - A defect of `src/devops_cli/` that the log names is not repaired here: the Workflow follow-up files it as its own item.
  Verification: `$ uv run pytest -n 0 -q tests/<package path>/test_<module>.py -k <the test name>`
  Verification: `$ make test SHARD=<k> SHARDS=6`
- [ ] 3.2 Show that the test passes on every run. Run the same 20 runs again. No run fails.
  Verification: `$ for i in $(seq 20); do uv run --no-sync pytest -n 0 -q -p randomly tests/<package path>/test_<module>.py -k <the test name> || echo "failed on run $i"; done`

## 4. The required check passes

Kind: other.
Reads: `Makefile`, `pyproject.toml`, `.github/workflows/ci.yml`.
Changes: no file.

- [ ] 4.1 Run the whole gate: `make lint` and `make test`. `make test` runs the suite with the coverage floor of `pyproject.toml`.
  Verification: `$ make lint`
  Verification: `$ make test`
- [ ] 4.2 Open the draft pull request with the title `fix(ci): ...` and the body that `devops pr describe` writes, and watch the required checks. The check `Tests & Coverage` concludes `success`.
  Verification: `$ uv run devops pr monitor --allow-draft --no-require-reviews <the pull request number>`

## Workflow follow-up

- A defect of `src/devops_cli/` that the check log names gets its own item, with the log line and the failing test id of the comment of task 1.2. This change repairs no such defect.
- Pending an agent: after the merge, run `uv run devops gh run list --branch main --workflow ci.yml --limit 1 --json databaseId,headSha,conclusion` on the first push run of `main` after the merge, and post one comment on #9924 with the run id, the head commit and the conclusion `success` of the check `Tests & Coverage`.
- Pending a person: merge the pull request that closes #9924 into `main`, because only a person merges a pull request outside homelab (`AGENTS.md:21`).
