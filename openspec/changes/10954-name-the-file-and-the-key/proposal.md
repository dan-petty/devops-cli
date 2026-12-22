# Proposal

## Why

`resolve_profile` in `src/devops_cli/project/profile.py` does not give the user a helpful error in two cases (#10954). A repository whose `ansible.cfg` the `configparser` parser refuses stops with `UNEXPECTED_ERROR: File contains no section headers`, which names no file, because the read of the file has no `try` (`src/devops_cli/project/profile.py:213-214`). A `.devops/project.toml` that fails the Pydantic model stops with `1 validation error for ProjectProfile`, which names no key and no value, because `_invalid` keeps only the first line of the error text (`src/devops_cli/project/profile.py:157`). The docs site build reads the profile since #10930 (closed as completed), so a repository with an `ansible.cfg` that the parser refuses fails `devops docs site build` with no hint at the file to fix.

## What Changes

- `resolve_profile` raises `ConfigurationError` with the key `ansible.cfg` when `configparser` refuses `ansible.cfg` in detection, and the message names `ansible.cfg` and the message of the parser error. The catch sits at the read in `_ansible_config_facts`, so each of the nine call sites of `resolve_profile` in `src/` gets the error.
- The reason of a Pydantic model error of `.devops/project.toml` comes from `ValidationError.errors()`: each error gives its key, as the dotted location that Pydantic returns, and its Pydantic message. The message names each failed key and its reason in place of the count line. A TOML decode error and an unknown `extends` value keep the first line of their text.
- A new message field `ansible_config_invalid` of `ConfigErrorMessages` in `src/devops_cli/lang/en/errors.py` holds the text of the `ansible.cfg` error.
- The error code `CONFIGURATION_ERROR`, the key `.devops/project.toml` and the exit code of `ConfigurationError` stay.

The change alters the text of two errors that a user reads, so it carries a spec delta for `project-profile`. It fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `project-profile`: two ADDED requirements. An `ansible.cfg` that the parser refuses raises `ConfigurationError` that names the file; a model error of the profile names each failed key and its reason.

## Impact

- `src/devops_cli/project/profile.py` and `src/devops_cli/lang/en/errors.py`.
- `tests/project/test_profile.py`.
- No command, option, manifest, dependency, generated document or hand-written document changes.

## Feasibility

**Premise verdict:** holds

Confirmed in this checkout (Python 3.15.3, pydantic 2.14.4) on 2026-12-22 with probes of the checkout code (`PYTHONPATH=src python3`):

- A temporary repository that holds `ansible.cfg` with the one line `inventory = hosts` and no `.devops/project.toml` makes `resolve_profile` raise `configparser.MissingSectionHeaderError: File contains no section headers.` The CLI maps an exception that is not a `DevOpsCLIError` to `UNEXPECTED_ERROR` at `src/devops_cli/main.py:156-160`.
- `parser.read(config, encoding="utf-8")` at `src/devops_cli/project/profile.py:214` has no `try`, and the module catches no `configparser.Error`: `grep -n "configparser" src/devops_cli/project/profile.py` prints lines 24 and 213 only.
- A temporary repository whose `.devops/project.toml` holds `[docs]` and `unpublished = "AGENTS.md"` makes `resolve_profile` raise `ConfigurationError` with the message `The project file .devops/project.toml of the repository is not valid: 1 validation error for ProjectProfile. Fix the file, or remove it to use the type template and detection.` `src/devops_cli/project/profile.py:157` takes `str(exc).splitlines()[0]`, which is the count line.
- `ProjectProfile.model_validate(merged).errors()` for the same value returns one error with `loc` `('docs', 'unpublished')`, `msg` `Input should be a valid list` and `type` `list_type`, so both the location and the reason are available.
- `grep -n "resolve_profile(" src/` prints 9 call sites outside the definition at `src/devops_cli/project/profile.py:128`.
- `#10930` is closed as completed, its commit `2e5507fd9` is an ancestor of this branch, and `src/devops_cli/docs/site.py:195` calls `resolve_profile`.

Not confirmed: no probe ran a `devops` command through the whole CLI entry point, so the printed `UNEXPECTED_ERROR` line was read from `src/devops_cli/main.py:156-160` and not from a terminal.

## Existing Tool Considered

The alternatives check of 2026-12-22 in the issue (#10954) records verdict `none` and no tool found: no open library wraps `configparser.Error` for this profile reader or turns Pydantic `ValidationError.errors()` into the sentence of a CLI error. `configparser` does the parse and `pydantic` gives the error list, and the change calls both. Estimated cost to build, keep and fix: about 3,000 tokens and 30 minutes, with no new dependency and no runtime service. Internal code deleted: none. The change replaces the one-line reason expression at `src/devops_cli/project/profile.py:157` with `_reason`, and adds the `try` at `src/devops_cli/project/profile.py:214`.
