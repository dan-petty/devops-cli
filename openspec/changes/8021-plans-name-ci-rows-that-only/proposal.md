# Proposal

## Why

A plan of a repository other than devops-cli can name the `k8s` row of `devops ci` as its `verify` command. That row runs `from tests.gate.k8s import main`, and only this source tree holds that module. The implement step stopped with `ModuleNotFoundError`, and no change of the plan could pass. Issue #8021 gives one availability rule that the command and the plan check both read.

## What Changes

- `src/devops_cli/ci/row_availability.py` holds `WHOLE_ROW_GATE_MODULES`, `row_refusal` and `ci_check_rows`, the one rule that the command and the plan check read.
- `devops ci` shows a whole-row gate check as skipped, names the gate module file that the checkout does not hold, and exits 0.
- The `domain` row gives the missing gate module reason before its config cause.
- `path_problems` refuses a `verify` command that names a row that the target checkout cannot run.
- `docs/TESTING.md` states the skip rule of a whole-row gate check.
- The spec delta adds the skip rule to `ci-gate-rows` and the refusal to `roadmap-stage/paths-gate`.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `ci-gate-rows`: A whole-row gate check is skipped where its module is absent, The whole-row gate rows match their check specs, The domain row is skipped where no domain is configured
- `roadmap-stage/paths-gate`: A verify command names a devops ci row that the checkout can run

## Impact

- Code: `src/devops_cli/ci/row_availability.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/commands/ci.py`, `src/devops_cli/roadmap/stage/stage_paths.py`
- Documents: `docs/TESTING.md`
- Tests: `tests/ci/test_row_availability.py`, `tests/commands/test_ci_gate_rows.py`, `tests/commands/test_ci_domain_row.py`, `tests/roadmap/stage/test_roadmap_stage_paths.py`

## Feasibility

- The `probes` answer holds this line word for word: The path `tests.gate.k8s` is no file of the staging commit. No commit in the history deleted or renamed it.
- The `probes` answer also holds: The path `tests/gate/k8s.py` is a file of the staging commit. That file is the import of the row: `tests/gate/k8s.py:14:import tests.gate.k8s_checks as k8s_checks`.
- `read_file` of `src/devops_cli/config/constants.py:2766:CONST_GATE_DIR: Final[str] = "tests/gate"` and of `src/devops_cli/config/constants.py:2775:"import sys; from tests.gate.{module} import main; sys.exit(main())"` showed that a whole-row gate check starts the `main` of a `tests/gate` module.
- The staged value of each constant that the plan relies on: `src/devops_cli/config/constants.py:2774:CONST_GATE_ROW_SCRIPT: Final[str] = (` and `src/devops_cli/config/constants.py:2778:CONST_GATE_MODULE_ROWS: Final[dict[str, str]] = {`.
- `read_file` of `src/devops_cli/config/constants.py:2782:"k8s": "k8s",` to `src/devops_cli/config/constants.py:2787:"roadmap_eval_commits": "roadmap-eval-commits",` counted nine members of `CONST_GATE_MODULE_ROWS`, and the plan decides each one.
- Six members are whole-row gate rows, `src/devops_cli/config/constants.py:2782:"k8s": "k8s",`, `src/devops_cli/config/constants.py:2786:"configured_domain": "domain",` and `src/devops_cli/config/constants.py:2787:"roadmap_eval_commits": "roadmap-eval-commits",`, with the tree, startup-import and swallowed-failure members beside them.
- The other three members are restricted with a reason, `src/devops_cli/config/constants.py:2779:"ruff_config": "lint",`, `src/devops_cli/config/constants.py:2780:"construct_gate": "constructs",` and `src/devops_cli/config/constants.py:2781:"rumdl_links": "docs",`, because each runs inside a row that keeps a command of its own.
- `list_files` of `tests/gate` showed the nine modules of that table, `k8s.py` and `configured_domain.py` among them, so each whole-row gate row of the plan has its module.
- `read_file` of `src/devops_cli/commands/ci.py:625:if check_spec.host_refusal is not None:` and of `src/devops_cli/commands/ci.py:639:skipped=refusal,` showed that a refused row starts no program, passes, and returns the cause in `skipped`.
- `read_file` of `src/devops_cli/commands/ci.py:630:check_spec.name, MESSAGES.ci.row_skipped.format(cause=refusal)` with `src/devops_cli/lang/en/messages.py:2467:row_skipped: str = "skipped: {cause}"` showed the line that a skipped row prints.
- `read_file` of `src/devops_cli/commands/ci.py:206:host_refusal: Callable[[], str | None] | None = None` showed that no field of the check spec changes, and `src/devops_cli/commands/ci.py:1128:host_refusal=_domain_host_refusal,` with `src/devops_cli/commands/ci.py:1080:host_refusal=_sandbox_host_refusal,` showed the two rows that set it today.
- `read_file` of `src/devops_cli/commands/ci.py:880:def _domain_host_refusal() -> str | None:` and of `src/devops_cli/lang/en/messages.py:2461:domain_not_configured: str = (` showed the existing refusal that the `domain` row reads.
- `read_file` of `src/devops_cli/commands/ci.py:1097:cmd=_python_check_cmd("k8s"),` and of `src/devops_cli/commands/ci.py:892:return ["uv", "run", "python", "-c", CONST_GATE_ROW_SCRIPT.format(module=module)]` showed that the `k8s` row starts the gate module in a child process.
- `read_file` of `src/devops_cli/commands/ci.py:895:def get_check_specs() -> list[CheckSpec]:` showed the one ordered table that each row joins.
- `read_file` of `src/devops_cli/ci/fail_to_pass.py:75:CONST_GATE_MODULE_ROWS,` showed that the fail-to-pass replay already reads the one row table, so the plan keeps no second list in the stage code.
- `read_file` of `tests/commands/test_ci_gate_rows.py:11:_GATE_ROWS = {` and of `tests/commands/test_ci_gate_rows.py:22:def test_a_gate_row_runs_the_main_of_its_module(row: str, module: str) -> None:` showed the local table of the six rows that group 2 replaces with `WHOLE_ROW_GATE_MODULES`.
- `read_file` of `tests/commands/test_ci_domain_row.py:27:def test_the_domain_row_is_skipped_with_its_cause_when_no_domain_is_configured(` and of `tests/commands/test_ci_domain_row.py:43:def test_the_domain_row_starts_its_check_when_a_domain_is_configured(` showed the two tests that group 3 changes.
- `read_file` of `tests/support/ci_root.py:47:(root / ".git").mkdir(parents=True)` showed that the `ci_root` fixture makes an empty work tree, so a test that needs the gate module writes the file.
- `read_file` of `src/devops_cli/roadmap/stage/stage_paths.py:663:def path_problems(` and of `src/devops_cli/roadmap/stage/stage_paths.py:701:problems.extend(caller_problems(groups, tree))` showed the place where the new row check joins the plan check.
- `read_file` of `src/devops_cli/roadmap/stage/stage_paths.py:152:def files(self) -> frozenset[str]:` and of `src/devops_cli/roadmap/stage/stage_paths.py:194:def has(self, path: str) -> bool:` showed the tracked-file fact that the stage gate reads.
- `read_file` of `src/devops_cli/roadmap/stage/stage_change.py:3023:*path_problems(proposal.groups, tree, manifest_references, change=change),` showed that the gate runs `path_problems` with the staged tree, so no call site changes.
- `read_file` of `src/devops_cli/roadmap/verification_command.py:211:def read_verification(command: str) -> Verification | str:` showed the one reader of a `verify` command, which gives its argv.
- `search_code` for `WHOLE_ROW_GATE_MODULES`, `row_refusal`, `ci_check_rows`, `row_gate_module_absent` and `stage_row_not_in_repository` answered No match, and `list_files` of `src/devops_cli/ci` and of `tests/ci` showed no row availability module and no test of it, so group 1 creates both and the two messages are new.
- `src/devops_cli/commands/ci.py:135:def _get_project_root() -> Path:` needs a checkout of the repository, and it returns `src/devops_cli/commands/ci.py:145:return find_gate_root()`.
- `src/devops_cli/roadmap/stage/stage_paths.py:140:def read(cls, source: Path, *, operation: str) -> Self:` needs a checkout of the target repository, because it reads the tracked files there.
- `row_refusal`, `ci_check_rows` and `read_verification` take text and a predicate of a path, so they need no checkout, no client and no network.
- The `verify` command of each group runs `uv run devops ci test`, whose programs `uv` and `pytest` are tools of the runner image; a failed run is of the failure class `test`, no program is `NOT_IN_RUNNER`, and the pod settings `readOnlyRootFilesystem: true`, `runAsNonRoot: true`, `allowPrivilegeEscalation: false`, `capabilities.drop: ALL` and `seccompProfile: RuntimeDefault` apply.
- The first checks against the real system are `uv run devops ci --check --only k8s` in this checkout, which must still run the row, then `uv run devops ci test tests/ci/test_row_availability.py`, `uv run devops ci test tests/commands/test_ci_gate_rows.py`, `uv run devops ci test tests/commands/test_ci_domain_row.py` and `uv run devops ci test tests/roadmap/stage/test_roadmap_stage_paths.py`.
- The reproduction in the target repository, `devops ci --check --only k8s` with no gate folder, is not checked: the inputs hold no file list of that repository.

## Existing Tool Considered

No open tool covers the need: the alternatives check of 2026-12-01 in the issue body gives the verdict none, and it names only `Path.is_file` and `pytest importorskip`, which test one path and skip one test. This change builds the policy itself: about 25,000 tokens to build, keep and fix the row table and its two call sites, and about 2 hours of elapsed time. The change deletes no internal code.

## Dependencies

- Pull request #7929 also changes `src/devops_cli/commands/ci.py`; group 2 edits the check table of that module, so a person merges #7929 first or resolves the conflict.
- Pull request #8015 also changes `src/devops_cli/roadmap/stage/stage_change.py`, a path that the issue cites; this plan changes no file of that pull request, so the two merge in either order.
