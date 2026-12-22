# Design

## Context

`resolve_profile` (`src/devops_cli/project/profile.py:128-153`) builds the profile from `_project_file` (`:164-171`), `_detect` (`:184-207`) and `_kind` (`:174-181`), merges the layers, then validates the merged mapping with `ProjectProfile.model_validate(merged)` (`:148`). Its errors go through `_invalid` (`:156-161`):

- `_invalid` takes `str(exc).splitlines()[0]` (`:157`) and formats `ERRORS.config.project_file_invalid` (`src/devops_cli/lang/en/errors.py:187-190`) with `file=PROJECT_FILE` and `key=PROJECT_FILE`.
- `_detect` reads `ansible.cfg` through `_ansible_config_facts` (`:210-224`), which calls `parser.read(config, encoding="utf-8")` at `:214` with no `try`. A `configparser.Error` leaves `resolve_profile` as it is, and `src/devops_cli/main.py:156-160` turns an exception that is not a `DevOpsCLIError` into `UnexpectedError`.
- The probe of the checkout code (`PYTHONPATH=src python3`) prints `configparser.MissingSectionHeaderError: File contains no section headers.` for an `ansible.cfg` with the one line `inventory = hosts`, and the `ConfigurationError` message `The project file .devops/project.toml of the repository is not valid: 1 validation error for ProjectProfile. Fix the file, or remove it to use the type template and detection.` for `.devops/project.toml` with `[docs]` and `unpublished = "AGENTS.md"`.

## Goals / Non-Goals

**Goals:**

- Name `ansible.cfg` and the parser message when `configparser` refuses `ansible.cfg`, with a `ConfigurationError` that the CLI reports and not an `UNEXPECTED_ERROR`.
- Name each failed key and its Pydantic reason when the merged profile does not fit the model.

**Non-Goals:**

- Change the profile model, the merge, the sources or `declarable()` (`src/devops_cli/project/profile.py:110-153`).
- Change the other `configparser` readers of the repository (`src/devops_cli/design/__init__.py:56-59`, `src/devops_cli/security/bandit.py:67-72`).
- Name the input value or the Pydantic documentation URL in the message.
- Add a command, an option or a dependency.

## Decisions

### D1. Catch `configparser.Error` at the read in `_ansible_config_facts`

Wrap `parser.read(config, encoding="utf-8")` (`src/devops_cli/project/profile.py:214`) in `try` with `except configparser.Error as exc: raise _invalid_ansible_config(exc) from exc`. `_ansible_config_facts` is the one place that opens `ansible.cfg` for the parser, so the catch names the file that the read opened.

`_invalid_ansible_config(exc: configparser.Error)` returns `ConfigurationError` with `ERRORS.config.ansible_config_invalid.format(file=_ANSIBLE_CONFIG, reason=_reason(exc))` and `key=_ANSIBLE_CONFIG`. The key is `ansible.cfg`, as `.devops/project.toml` is the key of the project file error at `:160`.

The new field sits beside `project_file_invalid` at `src/devops_cli/lang/en/errors.py:187`:

```
ansible_config_invalid: str = (
    "The Ansible config {file} of the repository is not valid: {reason}. Fix the file, or "
    "remove it to use the project file and detection."
)
```

The remedy sentence names the project file and detection because those are what the profile uses when the repository holds no `ansible.cfg`; the project file error names the type template and detection, which are what its repository uses without a valid project file.

The docstring `Raises:` of `resolve_profile` (`:131-132`) changes from "`.devops/project.toml` is not TOML or does not fit the profile" to also name an `ansible.cfg` that the parser refuses.

### D2. Build every reason in one helper, `_reason`

Move the expression at `:157` into `_reason(exc: Exception) -> str` and call it from `_invalid` (`:157`), `_invalid_ansible_config` and no other place. The first line of `str(exc)` is the reason, with `type(exc).__name__` when the text is empty, as today. `_reason` strips one trailing period, so that `{reason}` reads as one sentence inside `ERRORS.config.project_file_invalid` and `ERRORS.config.ansible_config_invalid`: the probe shows that `MissingSectionHeaderError` states `File contains no section headers.` with its own period, and a template with a second period would print `..`.

The first line, not the full text, is what the two messages carry: the probe shows that the second line of `MissingSectionHeaderError` holds the absolute path of the file (`file: PosixPath('/tmp/.../ansible.cfg'), line: 1`) and the offending line of the file, which the message does not need and which can hold a host path.

### D3. Format a model error from `ValidationError.errors()`

In `_reason`, when `isinstance(exc, ValidationError)`, return one entry for each error of `exc.errors()`: `".".join(str(part) for part in error["loc"])`, then `": "`, then `error["msg"]`. Join the entries with `"; "`. The probe of the checkout model for `[docs]` `unpublished = "AGENTS.md"` gives `loc` `('docs', 'unpublished')` and `msg` `Input should be a valid list`, so the reason is `docs.unpublished: Input should be a valid list`, and the message names `.devops/project.toml`, that key and that reason. An unknown key of a table (`[ansible]` `hosts = 3`) gives `loc` `('ansible', 'hosts')` and `msg` `Extra inputs are not permitted`.

Sample source: `https://pydantic.dev/docs/validation/latest/errors/errors` is the documentation of `errors()`. The probe of the checkout model (`PYTHONPATH=src python3`, Python 3.15.3, pydantic 2.14.4) prints the error dictionary quoted above, and the first test of group 2 of the tasks asserts against that output.

The three callers of `_invalid` (`:150`, `:171`, `:181`) keep working: `TOMLDecodeError` and the `ValueError` of `ProjectType` are not a `ValidationError`, so they keep the first-line reason. Their messages do not change.

### D4. Keep the change out of the documents

No hand-written document states either message: `grep -rn "remove it to use the type template" docs/` prints no line. The change also adds no generated page: `docs/ERRORS.md` is generated from the exception classes (`src/devops_cli/docs/generator.py:118`, `:1951`), and the change adds no exception class. The group that adds the lang field runs `uv run devops docs generate` because it changes a message under `src/devops_cli/lang/`, and the command writes no change.

## Rejected alternatives

- **Catch `configparser.Error` in `resolve_profile` around `_detect`.** `_detect` reads more than `ansible.cfg`: the manifests of `CONST_PROJECT_PACKAGE_SYSTEMS` at `:187-194`, the playbook folders at `:202` and `k8s` at `:205`. A catch at that call site would have to know which of those reads failed to name the file, while the read at `:214` is the one that opens `ansible.cfg` for the parser.
- **Use the full `str(exc)` as the reason.** The probe shows that the full text of the model error holds `[type=list_type, input_value='AGENTS.md', input_type=str]` and the URL `https://errors.pydantic.dev/2.14/v/list_type`, and that the full text of the parser error holds the absolute path of the file and the offending line. Both belong in no one-sentence CLI message.
- **Name the input value of each failed key.** The issue asks for the key and the reason. Pydantic's `input` is a value of any length from a user file, and `DevOpsCLIError` masks and truncates each value in `details` (`CONTRIBUTING.md`, "Strongly Typed Domain Exceptions"), so the message would carry a truncated value.
- **Reuse `ERRORS.config.project_file_invalid` for `ansible.cfg`.** Its remedy sentence sends the user to the type template and detection (`src/devops_cli/lang/en/errors.py:187-190`), which is not the remedy for a repository that only needs a section header in `ansible.cfg`.
- **Keep the count line and add only the key.** The issue expects the reason of each failed error as `errors()` gives it, and `msg` is in the same dictionary as `loc`.

## Risks / Trade-offs

- **The message of an invalid project file changes one more time for a model error.** The existing tests assert only the error code and the key (`tests/project/test_profile.py:153-162`, `tests/docs/test_site_unpublished.py:198-219`), so they keep passing.
- **The key of a value inside a list names the index.** The probe of the checkout model with `[docs]` `unpublished = [1]` gives `loc` `('docs', 'unpublished', 0)` and `msg` `Input should be a valid string`, so the message names `docs.unpublished.0`. The key is still the key that failed, with its index, as Pydantic gives it.

## Migration Plan

1. Merge the change. No data, manifest or document migration is needed.
2. Rollback is a revert of the commit; the old code returns to the count line and to the uncaught `configparser.Error`.
