# Tasks

## 1. An ansible.cfg that the parser refuses names the file

Kind: behavior. Reads: `src/devops_cli/project/profile.py`, `src/devops_cli/lang/en/errors.py`, `tests/project/test_profile.py`. Changes: `tests/project/test_profile.py`, `src/devops_cli/project/profile.py`, `src/devops_cli/lang/en/errors.py`.

- [ ] 1.1 In `tests/project/test_profile.py`, add two failing tests that build their own repository folder instead of using `_repo`. `test_an_ansible_cfg_that_the_parser_refuses_names_the_file` writes an empty folder, writes `ansible.cfg` with the one line `inventory = hosts` and no section header, and asserts that `resolve_profile` raises `ConfigurationError` with `error_code` `CONFIGURATION_ERROR`, `key` `ansible.cfg`, and a message that holds `ansible.cfg` and `File contains no section headers`. `test_a_project_file_beside_an_ansible_cfg_that_the_parser_refuses_names_the_file` writes the same `ansible.cfg` beside `.devops/project.toml` with `extends = "ansible-k8s"` and asserts the same. On the base, both tests fail because `resolve_profile` raises `configparser.MissingSectionHeaderError`.
  - Verification: `$ uv run pytest -n 4 tests/project/test_profile.py` (fails before 1.2 and passes after)
- [ ] 1.2 In `src/devops_cli/project/profile.py`, move the reason expression at line 157 into `_reason(exc: Exception) -> str`: the first line of `str(exc)` with one trailing period removed, else `type(exc).__name__`. Make `_invalid` call `_reason(exc)`. Wrap `parser.read(config, encoding="utf-8")` at line 214 in `try` and `except configparser.Error as exc: raise _invalid_ansible_config(exc) from exc`; add `_invalid_ansible_config(exc: configparser.Error) -> ConfigurationError` that returns `ConfigurationError(ERRORS.config.ansible_config_invalid.format(file=_ANSIBLE_CONFIG, reason=_reason(exc)), key=_ANSIBLE_CONFIG)`. Add the field `ansible_config_invalid` beside `project_file_invalid` in `src/devops_cli/lang/en/errors.py:187` with the text `"The Ansible config {file} of the repository is not valid: {reason}. Fix the file, or remove it to use the project file and detection."`, split over two lines as the project string is. Add the `ansible.cfg` case to the `Raises:` of the docstring of `resolve_profile` at lines 131-132. Then run `uv run devops docs generate` and commit any change it writes; the group changes a message under `src/devops_cli/lang/`, and the design shows that `docs/ERRORS.md` comes from the exception classes and the change adds no exception class.
  - Verification: `$ uv run pytest -n 4 tests/project/test_profile.py`
  - Verification: `$ uv run mypy --python-version 3.15 --strict src/devops_cli/project/profile.py src/devops_cli/lang/en/errors.py`
  - Verification: `$ uv run devops docs check`

## 2. A model error names each failed key and its reason

Kind: behavior. Reads: `src/devops_cli/project/profile.py`, `tests/project/test_profile.py`. Changes: `tests/project/test_profile.py`, `src/devops_cli/project/profile.py`.

- [ ] 2.1 Add two failing tests to `tests/project/test_profile.py`. `test_a_model_error_names_the_failed_key_and_its_reason` uses `_repo` with the project file `[docs]` and `unpublished = "AGENTS.md"`, and asserts that the `ConfigurationError` message holds `.devops/project.toml`, `docs.unpublished` and `Input should be a valid list`, and holds no `1 validation error`. `test_a_model_error_names_each_of_two_failed_keys` uses `_repo` with `[ansible]` `hosts = 3` and `[docs]` `unpublished = "AGENTS.md"`, and asserts that the message holds `ansible.hosts`, `Extra inputs are not permitted`, `docs.unpublished` and `Input should be a valid list`. On the base, both tests fail because the message holds only the count line.
  - Verification: `$ uv run pytest -n 4 tests/project/test_profile.py` (fails before 2.2 and passes after)
- [ ] 2.2 In `_reason` of `src/devops_cli/project/profile.py`, before the first-line branch, return for a `ValidationError` the entries `".".join(str(part) for part in error["loc"]) + ": " + error["msg"]` for each error of `exc.errors()`, joined with `"; "`. Leave the `TOMLDecodeError` of `_project_file` at line 171 and the `ValueError` of `_kind` at line 181 on the first-line branch of `_reason`.
  - Verification: `$ uv run pytest -n 4 tests/project/test_profile.py`
  - Verification: `$ uv run mypy --python-version 3.15 --strict src/devops_cli/project/profile.py`

## 3. Integration checks

Kind: other. Reads: the changed files. Changes: none.

- [ ] 3.1 Run the targeted tests of the profile and of the docs site that reads it, the repository lint target and the strict OpenSpec validation.
  - Verification: `$ uv run pytest -n 4 tests/project/test_profile.py tests/docs/test_site_unpublished.py`
  - Verification: `$ make lint`
  - Verification: `$ openspec validate 10954-name-the-file-and-the-key --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 10954-name-the-file-and-the-key` after every task is ticked and the checks pass.
- Pending an agent: after the merge, run `uv run pytest -n 4 tests/project/test_profile.py` on `origin/main`, and post in one comment on #10954 that the test of an `ansible.cfg` with no section header passes with a `ConfigurationError` whose key is `ansible.cfg`, and that the model-error tests name each failed key and its Pydantic reason.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
