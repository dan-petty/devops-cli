# Tasks

## 1. Scope of a claim and the commit pin (`behavior`)

- [ ] 1.1 Write failing tests for the sentence, the table cell and the column header of a code span, and for the skip of a path that a commit pins (`tests/roadmap/steps/test_roadmap_step_docs_audit_claims.py`)
  - Verification: `$ uv run pytest -n 2 tests/roadmap/steps/test_roadmap_step_docs_audit_claims.py`
- [ ] 1.2 Add `src/devops_cli/roadmap/steps/docs_audit_claim_scope.py` and the commit pin rule of `_should_skip_path_claim`
  - Verification: `$ uv run pytest -n 2 tests/roadmap/steps/test_roadmap_step_docs_audit_claims.py tests/roadmap/steps/test_roadmap_step_docs_audit.py`

## 2. Paths of another owner (`behavior`)

- [ ] 2.1 Write failing tests, with the sentence of each repository example as the fixture, for a repository or a caller after the path, an upstream product after the path, a table column of the caller, a caller subject with `in`, the keys `repo` and `path`, a first paragraph that gives a folder to another repository, and `through the ref`, each with a control that keeps its finding
  - Verification: `$ uv run pytest -n 2 tests/roadmap/steps/test_roadmap_step_docs_audit_claims.py`
- [ ] 2.2 Add the owner rules to `docs_audit_claim_scope.py` and `_should_skip_path_claim`, and `through the ref` to `_CROSS_REPO_PHRASE_RE`
  - Verification: `$ uv run pytest -n 2 tests/roadmap/steps/test_roadmap_step_docs_audit_claims.py tests/roadmap/steps/test_roadmap_step_docs_audit.py`

## 3. Absence verb and command prohibition (`behavior`)

- [ ] 3.1 Write failing tests for `lacks` and for a command in a sentence with `SHALL NOT`, with a control for a sentence with `and no`
  - Verification: `$ uv run pytest -n 2 tests/roadmap/steps/test_roadmap_step_docs_audit_claims.py`
- [ ] 3.2 Add `lack`, `lacks`, `lacked` and `lacking` to `_NEGATIVE_CLAUSE_RE` and the prohibition check to the command claims of `_audit_span`
  - Verification: `$ uv run pytest -n 2 tests/roadmap/steps/test_roadmap_step_docs_audit_claims.py tests/roadmap/steps/test_roadmap_step_docs_audit.py`

## 4. Documents (`docs`)

- [ ] 4.1 Check the documents and the specs
  - Verification: `$ uv run devops docs check && uv run pre-commit run openspec-validate --all-files`

## Workflow follow-up

- Pending an agent: after the release that holds this change, run `argo submit -n devops --from cronwf/roadmap-docs-audit --wait --log` and post on #10246 the `claims` groups and findings of each repository. The run keeps the 25 true findings of the sample and reports at most 1 false finding of the sample (class 2).
- Pending an agent: label each `claims` finding of that run with a second agent, who reads only the repository content and merges by the stricter verdict, and post the precision on #5161. The precision must reach 90% before `roadmap.docs_audit.mode: "on"`.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
