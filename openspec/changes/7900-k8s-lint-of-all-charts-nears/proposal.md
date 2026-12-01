# Proposal

## Why

#7900: `devops k8s lint` with no TARGET gives all renders to one kube-linter run with a 300 s wall limit of the devops CLI. The run needs 328 s to 342 s of CPU time on the homelab tree, so a loaded host ends it with a timeout. No enabled check reads a CustomResourceDefinition, so those documents add time and no finding.

## What Changes

- Add a filter in `src/devops_cli/k8s/image_pins.py` that removes each CustomResourceDefinition document from the renders folder and returns the count, unless the config of the tree declares a custom check scoped to that kind.
- Add `DEFAULT_K8S_TREE_LINT_TIMEOUT_SECONDS` (900.0) to `src/devops_cli/config/defaults.py` and a `timeout` argument to `run_kubelinter_scan` in `src/devops_cli/security/kubelinter.py`.
- Make the tree lint in `src/devops_cli/commands/k8s/security_audit.py` filter the renders, use the 900 s limit, print the skipped count and the wall time, and name the limit and the root on a timeout. A TARGET lint keeps all documents and the 300 s limit.
- Add requirements to the `k8s-lint` capability for the filter, the guard, the TARGET lint, the single run, the wall limit, the timeout message, the report and the live check that a person runs after the merge.
- Regenerate the command documents and the MCP tool snapshot for the new docstring of `k8s_lint`.
- The live wall time on the homelab tree, and the share of the CRDs in it, is a check that a person runs after the merge: `uv run devops k8s lint --k8s-dir k8s` in dan-petty/homelab. No offline test asserts it.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `k8s-lint`: The tree lint skips the CustomResourceDefinition documents, The tree lint keeps the documents that the config checks, A TARGET lint keeps the document that it names, One kube-linter run for the whole tree, The tree lint has its own wall limit, A timeout names the limit and the tree, The tree lint reports the wall time and the skipped count, Pending a person after the merge

## Impact

- Code: `src/devops_cli/k8s/image_pins.py`, `src/devops_cli/config/defaults.py`, `src/devops_cli/security/kubelinter.py`, `src/devops_cli/commands/k8s/security_audit.py`, `src/devops_cli/lang/en/messages.py`
- Documents: `docs/CLI_REFERENCE.md`, `docs/MCP_TOOLS.md`, `docs/commands/k8s.md`
- Tests: `tests/k8s/test_image_pins.py`, `tests/commands/k8s/test_k8s.py`, `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json`

## Feasibility

- Premise confirmed with read_file of `src/devops_cli/config/defaults.py` lines 343 to 345: src/devops_cli/config/defaults.py:344:`DEFAULT_SECURITY_SCANNER_TIMEOUT_SECONDS: float = 300.0`. The 300 s limit is the CLI default, not a kube-linter limit.
- Timeout text, read with read_file of `src/devops_cli/security/base.py` lines 722 to 746: src/devops_cli/security/base.py:726:`return self._failed_run(f"timed out after {timeout:g} s")`. The reason builds from the timeout argument, so a limit of 900.0 gives `timed out after 900 s`.
- The scan entry point takes the timeout: src/devops_cli/security/base.py:744:`timeout: float = DEFAULT_SECURITY_SCANNER_TIMEOUT_SECONDS,`. A new keyword `timeout` of `run_kubelinter_scan` in `src/devops_cli/security/kubelinter.py` passes it on. The call chain of `run_kubelinter_scan` into `scanner.scan` is from the earlier plan run and the group re-reads it first.
- The tree lint, read with read_file of `src/devops_cli/commands/k8s/security_audit.py` lines 120 to 215: src/devops_cli/commands/k8s/security_audit.py:180:`_kube_lint(renders, str(env.root), config=config if config.is_file() else None)` is the one kube-linter call of the tree, so one run already covers the whole tree and only the limit, the filter and the report change. src/devops_cli/commands/k8s/security_audit.py:189:`findings = run_kubelinter_scan(target=target, config=config, require_objects=True)` is the call that gets the timeout.
- Render files, read with read_file of `src/devops_cli/k8s/image_pins.py` lines 440 to 462: src/devops_cli/k8s/image_pins.py:455:`(renders / f"{name}-{index}.yaml").write_text(rendered, encoding="utf-8")`. One file is written for each chart source, so the filter works on the files of the renders folder.
- Staged constant: `DEFAULT_SECURITY_SCANNER_TIMEOUT_SECONDS` is the float 300.0, so it is no integer and the plan makes no constant claim. The plan creates the new constant `DEFAULT_K8S_TREE_LINT_TIMEOUT_SECONDS` and gives no new name to a staged bound.
- Probe lines: "The path `.kube-linter.yaml` is a file of the staging commit." The probe lines for `scope.objectKinds` and `limits.wall_seconds` say they are no files. They are identifiers of the config and of the tool request, so this is no false premise.
- The enabled checks of .kube-linter.yaml:26:`- non-isolated-pod` and the custom check scope .kube-linter.yaml:37:`objectKinds: [PersistentVolumeClaim]` read no CustomResourceDefinition. The guard reads `customChecks[].scope.objectKinds` for a config that does.
- references with the text `Lint Kubernetes manifests with kube-linter. With no TARGET` listed 5 files: src/devops_cli/commands/k8s/security_audit.py, docs/CLI_REFERENCE.md, docs/MCP_TOOLS.md, docs/commands/k8s.md and the MCP tool listing snapshot. Groups 2 and 3 change all of them.
- find_issues with the terms `k8s lint kube-linter` listed open #7899 (tree lint reads folder sources with no namespace) and #7907 (delete the unused write_path_renders). Both can touch the same files, so the plan lists them as dependencies. The open pull request #8003 is the plan of this item.
- Precondition of `write_application_renders` in `src/devops_cli/k8s/image_pins.py`: a checkout of the repository and a network for a git source of another repository. Unit tests double the process edge through the fake tool executor. The new filter needs only the renders folder on disk and the config file.
- No new program. kube-linter is in the runner image (`Runner tools` list) and the pod settings stay unchanged. Failure classes: a timeout (`result.timed_out`) and a failed run, both exit 1 with a message.
- The live wall time on the homelab tree, and how much of it the CustomResourceDefinitions take, is not checked in this run. The issue asks for that measure first. A person measures it before the merge or after it with `uv run devops k8s lint --k8s-dir k8s`, and the requirement Pending a person after the merge holds the bound of 120 s. The 30 s to 60 s of `make k8s-charts` without the CRDs is a figure of the issue, not checked here.

## Existing Tool Considered

kube-linter 0.8.3 stays the linter. No tool shards a kube-linter run, and the alternatives check records the verdict none. The change builds a small filter of rendered documents and one wall limit in the devops CLI: about 40k tokens to build, 10k tokens to keep and fix, over about half a day. It deletes no internal code.

## Dependencies

- #7899: open item that changes the tree lint in `src/devops_cli/k8s/image_pins.py` and `src/devops_cli/commands/k8s/security_audit.py`; merge order decides the rebase.
- #7907: open item that changes `src/devops_cli/k8s/image_pins.py`; merge order decides the rebase.
