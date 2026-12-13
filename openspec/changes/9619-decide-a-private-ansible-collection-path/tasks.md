# Tasks

## 1. The requirements file gives the Git collections

Kind: behavior. Reads: `src/devops_cli/infra/repo_content.py`. Changes: `src/devops_cli/infra/repo_content.py`, `tests/infra/test_git_collection_names.py`.

- [ ] 1.1 Write `tests/infra/test_git_collection_names.py` (new file) first: a file with one `type: galaxy`, one `type: git` and one `type: file` requirement gives only the `type: git` name; a `type: git` requirement with a `source` and no `name` gives the source; a mapping with no `type` and the name `git+https://example.com/org/priv.git` gives that name; a plain string entry `git+https://example.com/org/priv.git,main` gives that string; a mapping with no `type` and a `source` that starts with `git+` gives no name; a mapping with `type: galaxy` and a `git+` name gives no name; an entry that is a number or a list is skipped with no error; a bare list and a file that is not YAML give no name. The test fails on the base because `git_collection_names` does not exist.
  - Verification: `$ uv run pytest -n 4 tests/infra/test_git_collection_names.py`
- [ ] 1.2 Add `git_collection_names(requirements: Path) -> tuple[str, ...]` to `src/devops_cli/infra/repo_content.py` beside `read_collection_requirements`, export it in `__all__`, and add the module-level constant of the one type that it selects (`git`). It reads the top-level `collections:` list with `yaml.safe_load` and gives the identifier of each Git requirement: for a mapping with `type: git`, its `name`, else its `source`; for a mapping with no `type`, its `name` when it starts with `git+` or `git@`; for a plain string entry, the string when it starts with `git+` or `git@`. It skips an entry that is not a mapping or a string, so no `.get` runs on another type. `ansible-galaxy` resolves the untyped forms to `git` (`/usr/lib/python3/dist-packages/ansible/galaxy/dependency_resolution/dataclasses.py:165-166`, `:400-402`). It returns an empty tuple for a file that does not read as that mapping or that raises `yaml.YAMLError`, `UnicodeDecodeError` or `OSError`. Do not read the bare-list form: `ansible-galaxy collection install -r` refuses it (`/usr/lib/python3/dist-packages/ansible/cli/galaxy.py:974-978`).
  - Verification: `$ uv run pytest -n 4 tests/infra/test_git_collection_names.py`

## 2. The install runs with no git prompt and names the supported sources

Kind: behavior. Reads: `src/devops_cli/infra/plan.py`, `src/devops_cli/infra/ansible_facts.py`, `src/devops_cli/lang/en/errors.py`, `tests/support/fakes/process.py`. Changes: `src/devops_cli/infra/ansible_facts.py`, `src/devops_cli/infra/plan.py`, `src/devops_cli/lang/en/errors.py`, `tests/infra/test_plan.py` and `tests/infra/test_ansible_facts.py`.

- [ ] 2.1 Write the tests first. In `tests/infra/test_plan.py`, first give the `fake_install` double of the existing `test_install_collections_uses_requirements_yaml` (`tests/infra/test_plan.py:546-551`) an `env: dict[str, str] | None = None` parameter, as task 2.2 makes `install_collections` pass `env`; the test then passes before and after task 2.2. Then, with the `process_fake` fixture and `AnsibleTool(bin_dir=tmp_path / "bin")`: the recorded environment of the `ansible-galaxy` call of `install_collections` holds `GIT_TERMINAL_PROMPT=0`; a `type: git` requirement named `community.private` with exit 1 raises `InfraReadError` that holds `community.private`, `ADR 0061`, `type: galaxy`, `type: file`, `type: dir`, `type: subdirs`, `type: url`, the exit code and the last line; a doubled `devops_cli.infra.plan.install_requirements` that raises `subprocess.TimeoutExpired(cmd="ansible-galaxy", timeout=600)` raises `InfraReadError` with the same names and `600`; a file of `type: galaxy` requirements with exit 1 raises `InfraReadError` that holds `ansible-galaxy collection install stopped with exit code 1` and no `ADR 0061`; a file of `type: galaxy` requirements whose install raises `subprocess.TimeoutExpired` raises `InfraReadError` that holds `600` and no `ADR 0061`; a `type: git` requirement with exit 0 returns the install folder and records one `ansible-galaxy collection install` call. In `tests/infra/test_ansible_facts.py`, `install_requirements` with no environment records no `GIT_TERMINAL_PROMPT`, and with `GIT_TERMINAL_PROMPT=0` it records `0` and `ANSIBLE_COLLECTIONS_PATH` of the target. The environment test, the two Git tests and the two timeout tests fail on the base. The Galaxy failure test and the public Git test pass on the base and guard the behavior that stays.
  - Verification: `$ uv run pytest -n 4 tests/infra/test_plan.py tests/infra/test_ansible_facts.py`
- [ ] 2.2 Add the optional `env` parameter to `install_requirements` in `src/devops_cli/infra/ansible_facts.py` and merge it between `config_env(project)` and `{"ANSIBLE_COLLECTIONS_PATH": str(target)}` at `:186`, so the target folder of the function stays the collections path. Add `collection_git_unsupported` and `collection_install_timed_out` to `InfraErrorMessages` in `src/devops_cli/lang/en/errors.py`, one paragraph each as an emitted text must be (CONTRIBUTING.md, "Line Breaks Belong to Source Files"): the first holds `{cause}` and `{collections}` and names ADR 0061 and the five sources that need no credential; the second holds `{seconds:g}`, names no git and no source, and is the `{cause}` of the first for a timeout. In `install_collections` (`src/devops_cli/infra/plan.py:489`), pass `dict(CONST_GIT_NONINTERACTIVE_ENV)` to `install_requirements`, and catch `subprocess.TimeoutExpired` and `InfraReadError` around the install: when `git_collection_names(requirements)` is empty, raise the original `InfraReadError` for a failure, and a new `InfraReadError` with `collection_install_timed_out` for a timeout; else raise the new message with the identifiers joined by `, ` and the cause of the failure or the timeout. Do not change `devops infra onboard` (`src/devops_cli/infra/onboard.py:269`).
  - Verification: `$ uv run pytest -n 4 tests/infra/test_plan.py tests/infra/test_ansible_facts.py`

## 3. Integration checks

Kind: other. Changes: none.

- [ ] 3.1 Run the targeted tests of the new behavior on one worker set.
  - Verification: `$ uv run pytest -n 4 tests/infra/test_git_collection_names.py tests/infra/test_plan.py tests/infra/test_ansible_facts.py`
- [ ] 3.2 Run the full gate of the repository.
  - Verification: `$ make lint`
  - Verification: `$ make test`

## Workflow follow-up

- Pending an agent: run `uv run pytest -n 4 tests/infra/test_git_collection_names.py tests/infra/test_plan.py tests/infra/test_ansible_facts.py` on `main` after the merge, and post in one comment on #9619 that it exits 0 and how many tests it ran.
- Pending an agent: run `uv run devops docs check` on `main`, and post its exit status 0 in the same comment on #9619.
- Pending a person: review the diff in tuicr (`tuicr -r <base>..HEAD`).
