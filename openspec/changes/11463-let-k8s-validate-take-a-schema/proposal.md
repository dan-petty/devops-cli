# Proposal

## Why

`devops k8s validate` now exits 1 when kubeconform has no schema for a manifest's kind, but the command has no option to name a schema location, so a person cannot correct the finding (#11463). Every folder with a `kustomization.yaml` also fails because `Kustomization` of `kustomize.config.k8s.io` is not a cluster object and has no schema in the default location.

## What Changes

- Add a repeatable `--schema-location` option to `devops k8s validate`. The command passes the values in the given order to `run_kubeconform_validation` through its `schema_locations` parameter and includes them in the dry-run plan of the command.
- Keep the kubeconform default schema location in use beside given locations. With no given location, the command leaves the default in use; with one or more, it passes `-schema-location default` first and then each distinct given value in order.
- Stop kubeconform from reporting a kustomization file as a cluster object by passing `-ignore-filename-pattern` with a regular expression that matches `kustomization.yaml`, `kustomization.yml` and `Kustomization`.
- Keep an unknown kind as a finding with exit code 1 when the default location and every given schema location lack a schema for it. A valid Pod beside a `kustomization.yaml` gives exit code 0 and no finding.
- Test each of these behaviors. Regenerate the command documents and correct the kubeconform knowledge base page.

The change alters observable CLI options, output and exit code, so it carries spec deltas for `k8s-validate` and `scanner-adapters`. The change fits one pull request. It adds no dependency, manifest or workflow.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `k8s-validate`: the command accepts repeated `--schema-location` values, reports no finding for a kustomization file, and keeps an unknown kind as a finding with exit code 1.
- `scanner-adapters`: the kubeconform command keeps its default schema location beside extra locations and ignores kustomization files.

## Impact

- Code: `src/devops_cli/security/kubeconform.py`, `src/devops_cli/commands/k8s/security_audit.py`, `src/devops_cli/k8s/manifest_plans.py`, `src/devops_cli/config/commands.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/lang/en/help.py`.
- Tests: `tests/commands/test_k8s_validate.py`, `tests/commands/test_k8s_manifest_dry_run.py`, `tests/security/test_security_kubeconform.py`.
- Documents: the generated `docs/commands/k8s.md` and `docs/CLI_REFERENCE.md` where the command generator changes them, and `src/devops_cli/ai/knowledge_base/it_domains/tools/kubeconform.md`.
- Behavior: `devops k8s validate`, the kubeconform scanner adapter, the dry-run plan of the command and the agent tool `k8s_validate_manifests` use the adapter. No new dependency or command group is added.

## Feasibility

**Premise verdict:** holds

The premise was confirmed against the tree, the issue counts and kubeconform `v0.8.0` on `PATH`:

- `src/devops_cli/security/kubeconform.py:230-245` already accepts `schema_locations` in `run_kubeconform_validation`, and `src/devops_cli/security/kubeconform.py:206-222` appends `-schema-location <value>` for each entry (`:219-220`). `src/devops_cli/commands/k8s/security_audit.py:389-393` calls `run_kubeconform_validation` with no `schema_locations`, and `src/devops_cli/commands/k8s/security_audit.py:346-371` defines no option for one.
- `src/devops_cli/security/kubeconform.py:219-220` emits only the given locations. In kubeconform `v0.8.0`, `pkg/validator/validator.go` `New` uses its built-in location only when `len(schemaLocations) == 0`, and `pkg/registry/registry.go` `New` expands the literal `default` to that location. So a custom `-schema-location` replaces the default unless the command also passes `default`.
- `kubeconform -h` on `v0.8.0` lists `-schema-location value` with `can be specified multiple times` and `-ignore-filename-pattern value` with `regular expression specifying paths to ignore (can be specified multiple times)`.
- A probe over a folder with `apiVersion: kustomize.config.k8s.io/v1beta1` and `kind: Kustomization` ran `kubeconform -output json -schema-location ./schemas kustomization.yaml` and exited 1 with `"kind": "Kustomization"`, `"status": "statusError"` and `"msg": "could not find schema for Kustomization"`. The same file with `-ignore-filename-pattern 'kustomization\.ya?ml$'` gave `{"resources": []}` and exited 0.
- A census with `git grep -l 'apiVersion: kustomize.config.k8s.io' -- '*.yaml' '*.yml' | wc -l` returns 12, all under `k8s/` and all named `kustomization.yaml`, which matches the 12 `Kustomization` findings of the issue. `git ls-files | grep -E '(^|/)(kustomization\.ya?ml|Kustomization)$' | wc -l` returns 15; the other 3 files under `tests/fixtures/` have no `apiVersion` and already stay out of `kubernetes_manifests`.
- A probe over `apiVersion: example.com/v1`, `kind: Widget` with the same local schema location exited 1 with `"status": "statusError"` and `"msg": "could not find schema for Widget"`.

## Existing Tool Considered

The alternatives check of 2026-12-25 in the issue body records the verdict `in-use` for `yannh/kubeconform` (`https://deps.dev/go/github.com%2Fyannh%2Fkubeconform`, Apache-2.0 and MIT, maintained). kubeconform already provides repeated `-schema-location`, the literal `default` location, `-ignore-filename-pattern` and the existing JSON report parsed by `parse_kubeconform_json` (`src/devops_cli/security/kubeconform.py:181-189`). The change adds no new tool or library and builds no replacement validator.

Internal code replaced:

- The schema-location loop in `KubeconformScanner.build_command` (`src/devops_cli/security/kubeconform.py:219-220`), which emits only the given locations and no default beside them.
- The `k8s_validate` call without `schema_locations` (`src/devops_cli/commands/k8s/security_audit.py:389-393`).
- The `plan_k8s_validate` command builder without schema-location or ignore-pattern arguments (`src/devops_cli/k8s/manifest_plans.py:348-364`).
