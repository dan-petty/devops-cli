## ADDED Requirements

### Requirement: The unknown_path failure says how to clear it
The failure text of the check `unknown_path` SHALL name each missing path and say to write `*(target)*` right after a path that the change creates, and to correct a path that exists elsewhere. The task files of the proposal step SHALL say that a `when` or a `then` that names a file that the change creates marks it `*(target)*`, and that a command that serves only as test input, or that must fail, is marked `*(example)*`.

#### Scenario: A round that cites a file that the change creates
- **WHEN** a proposal cites `.github/workflows/labels.yml` in a `when`, the commit tree has no such path, and no mark follows it
- **THEN** refine records `refine.failed_check` `unknown_path`, and `refine.failure` names the path, `*(target)*` and the correction of a path that exists elsewhere

#### Scenario: A criterion with a marked path
- **WHEN** `form_check_details` reads a criterion that names `src/new_file.py` *(target)* in its `when`
- **THEN** it returns no detail
