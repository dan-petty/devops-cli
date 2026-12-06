# Tasks

## 1. The reader takes the MADR 4 front matter of another repository

Kind: behavior. Reads: `src/devops_cli/roadmap/adr.py`, `tests/roadmap/test_roadmap_adr.py`, `tests/invariants/test_adr_records.py`, `tests/support/fakes/roadmap_store.py`. Changes: `src/devops_cli/roadmap/adr.py`, `tests/roadmap/test_roadmap_adr.py`.

- [x] 1.1 In `tests/roadmap/test_roadmap_adr.py`, seed the in-memory store with the seven forms of the issue and write one case for each: a record with `status: accepted` and the keys `tags: [a]`, `parent: ADR-0001` and `nav_order: 3` gives an `Adr` with its number and title and logs no warning; a record with `decision-makers: Ann, Bob` gives `decision_makers == ("Ann, Bob",)` and logs no warning; a record with `decision-makers: [Ann, Bob]` gives `("Ann", "Bob")` and logs no warning; `status: Accepted` gives `AdrStatus.ACCEPTED` and reaches the request; `status: draft` gives `AdrStatus.PROPOSED` and does not reach it; `status: superseded by ADR-0005` gives `AdrStatus.SUPERSEDED` and does not reach it; `date: 2025-01` gives no date and logs no warning, while `date: 2025-01-15` gives `datetime.date(2025, 1, 15)`. Add two cases of the skip: a store with one valid record and one record whose front matter is `tags: [a` (not valid YAML) gives the valid record only and a warning that holds `docs/adr/0002-decision.md`; a store with one record that holds `superseded-by: [0012]` gives no record and a warning that holds its file name. Each case reads the log with `caplog.at_level(logging.WARNING)`. Rewrite `test_a_front_matter_that_is_not_valid_stops_the_read_of_the_adrs` into the skip case, and add `decision-makers: Ann, Bob`, `status: accepted\ntags: [a]`, `status: Accepted`, `status: accepted\ndate: 2025-01`, `status: accepted\nparent: ADR-0001\nnav_order: 3` and `status: draft` to the parameters of `test_a_front_matter_that_is_not_valid_stops_the_read_and_names_the_file`, which guards the strict `adr_of`. The new cases fail on the base, which raises `ValidationError` from `read_adrs`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_adr.py` fails on the base
- [x] 1.2 In `src/devops_cli/roadmap/adr.py`, add the lenient read and use it in `read_adrs`. Add `_STATUS_BY_TEXT` (each `AdrStatus` value to its member), `_SUPERSEDED_BY_STATUS` (a `fullmatch` of `superseded\s+by\s+ADR-\d{4}`, without case), `_FRONT_MATTER_KEYS` (the field names and the aliases of `AdrFrontMatter.model_fields`), `_LENIENT_VALUES` (`status`, `date` and `decision-makers` to their normalizer), `_status_of`, `_date_of`, `_people_of`, `_lenient_data` (keep a known key and normalize the three of `_LENIENT_VALUES`; return a value that is no mapping unchanged, so the model refuses it), `_lenient_front_matter` (as `_front_matter`, with the `{} if data is None` that an empty front matter needs, and with `_lenient_data`), `_record_of(path, text, front_matter_of)` (the body of `adr_of`, so the two readers keep one parse), `_lenient_adr_of`, and `_read_adr(store, path)`, which wraps `_lenient_adr_of` in `try`/`except ValidationError` and logs one `logger.warning` that holds the error, which starts with the file name and the cause. Let `adr_of` call `_record_of` with `_front_matter`, let `read_adrs` call `_read_adr` in the loop it holds, and say in the module docstring that the read of the alternatives check is lenient and that a record whose front matter is still not valid is left out with a warning that names it. Keep the strict `AdrFrontMatter` and `_front_matter` as they are.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_adr.py` passes
- [x] 1.3 Keep the guard of this repository, which reads `docs/adr/` through `adr_of`, and the alternatives check, which reads the records through `read_adrs`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_adr.py tests/invariants/test_adr_records.py tests/roadmap/test_roadmap_alternatives.py`

## 2. The document says what the read does with a record that is not valid

Kind: documents. Reads: `docs/roadmap/alternatives.md`, `src/devops_cli/roadmap/adr.py`. Changes: `docs/roadmap/alternatives.md`.

- [x] 2.1 In the section "What the check reads of the ADRs" of `docs/roadmap/alternatives.md`, replace the last sentence, which says that a front matter that is not valid stops the run, with the read of another repository: the check ignores a key that the front matter model does not define, takes `decision-makers` as a text or a list, matches the status without case, reads `superseded by ADR-NNNN` as superseded, reads any other status value as not in force, and takes a date of month precision with no date. A record whose front matter is still not valid is left out, with a warning that names its file.
  - Verification: `$ uv run devops docs check`
  - Verification: `$ ! git grep -n "A front matter that is not valid stops the run" docs/`
  - Verification: `$ git grep -n "left out, with a warning" docs/roadmap/alternatives.md`

## 3. The checks of the change

Kind: other. Reads: the tree. Changes: none.

- [x] 3.1 Run the tests of the ADRs and of the alternatives check, and the strict guard of this repository.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_adr.py tests/invariants/test_adr_records.py tests/roadmap/test_roadmap_alternatives.py`
- [x] 3.2 Run the hooks of the repository over the files of the change.
  - Verification: `$ uv run pre-commit run --from-ref origin/main --to-ref HEAD`
- [x] 3.3 Check that the documents of the alternatives check and the module docstring agree with the code.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: run `uv run pytest -n 4 tests/roadmap/test_roadmap_adr.py tests/invariants/test_adr_records.py` on `main` after the merge and post the result line in one comment on #8546.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
- The keys `consulted` and `informed` stay strict: a record that writes one of them as text is left out with a warning. #8546 names `decision-makers` only, and no follow-up issue exists; the review agent files one when a managed repository writes those keys as text (see the open question of the design).
