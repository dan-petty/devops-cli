# Design

## Context

See `proposal.md` - Why. `run_kubeconform_validation` already has the `schema_locations` parameter (`src/devops_cli/security/kubeconform.py:230-245`), and `KubeconformScanner.build_command` appends `-schema-location <value>` for each given value (`src/devops_cli/security/kubeconform.py:206-222`). `k8s_validate` calls it without the parameter (`src/devops_cli/commands/k8s/security_audit.py:389-393`), and `plan_k8s_validate` builds the dry-run command without schema locations (`src/devops_cli/k8s/manifest_plans.py:348-364`).

kubeconform `v0.8.0` on `PATH` gives the two relevant edges:

- `pkg/validator/validator.go` `New` in kubeconform `v0.8.0` sets the built-in schema location only when `len(schemaLocations) == 0`. Any `-schema-location` therefore replaces the default unless the command also passes the literal `default`.
- `pkg/registry/registry.go` `New` in kubeconform `v0.8.0` expands the literal `default` to `https://raw.githubusercontent.com/yannh/kubernetes-json-schema/master/{{ .NormalizedKubernetesVersion }}-standalone{{ .StrictSuffix }}/{{ .ResourceKind }}{{ .KindSuffix }}.json`.

A probe on the tree confirmed the missing-schema finding for a kustomization document in any file name:

```text
$ kubeconform -output json -schema-location ./schemas kustomization.yaml
{
  "resources": [
    {
      "filename": "kustomization.yaml",
      "kind": "Kustomization",
      "name": "",
      "version": "kustomize.config.k8s.io/v1beta1",
      "status": "statusError",
      "msg": "could not find schema for Kustomization"
    }
  ]
}
exit=1
$ kubeconform -output json -schema-location ./schemas base.yaml
{
  "resources": [
    {
      "filename": "base.yaml",
      "kind": "Kustomization",
      "name": "",
      "version": "kustomize.config.k8s.io/v1beta1",
      "status": "statusError",
      "msg": "could not find schema for Kustomization"
    }
  ]
}
exit=1
```

A second probe confirmed that a kustomization document beside a Pod in one file gives a finding, and that the GVK form of `-skip` removes it while kubeconform validates the Pod:

```text
$ kubeconform -output json -kubernetes-version 1.32.0 -strict mixed.yaml
{
  "resources": [
    {
      "filename": "mixed.yaml",
      "kind": "Kustomization",
      "name": "",
      "version": "kustomize.config.k8s.io/v1beta1",
      "status": "statusError",
      "msg": "could not find schema for Kustomization"
    }
  ]
}
exit=1
$ kubeconform -output json -kubernetes-version 1.32.0 -strict -skip kustomize.config.k8s.io/v1beta1/Kustomization mixed.yaml
{
  "resources": []
}
exit=0
```

The census is `git grep -l 'apiVersion: kustomize.config.k8s.io' -- '*.yaml' '*.yml' | wc -l` = 12 tracked YAML files, all under `k8s/` and all named `kustomization.yaml`. `git ls-files | grep -E '(^|/)(kustomization\.ya?ml|Kustomization)$' | wc -l` = 15; the 3 other files under `tests/fixtures/` have no `apiVersion` and already stay out of `kubernetes_manifests` (`src/devops_cli/security/kubeconform.py:49-81`).

`kubernetes_manifests` already reads and parses each candidate file (`src/devops_cli/security/kubeconform.py:64-81` and `:124-139`), so a check of the API group of each document adds no new parser path.

Sample source: `kubeconform -output json -schema-location ./schemas widget.yaml`

The new unknown-kind test scripts this captured `v0.8.0` report (the test starts from the JSON below with its `filename` set to the test path):

```json
{
  "resources": [
    {
      "filename": "widget.yaml",
      "kind": "Widget",
      "name": "blue",
      "version": "example.com/v1",
      "status": "statusError",
      "msg": "could not find schema for Widget"
    }
  ]
}
```

## Goals / Non-Goals

**Goals:**

- `devops k8s validate` takes repeated `--schema-location` values and keeps kubeconform's default location beside them.
- A kustomization document of group `kustomize.config.k8s.io` gives no finding, whatever its file name and whether it shares a file with another manifest, while a kind that no schema location knows stays a finding with exit code 1.
- The dry-run plan of the command shows the same schema-location arguments as the real command.

**Non-Goals:**

- Replace kubeconform or add a schema registry or cache option to the CLI.
- Change `devops k8s validate-policy`, the `Security Scan` step or the `kubeconform` pre-commit hook.
- Change `is_kubernetes_manifest` for the review pipeline. Only the kubeconform adapter selection and its command leave kustomization documents out.
- Change the JSON finding shape, the table columns or the output formats.

## Decisions

### Keep the default schema location beside custom locations

Add a shared helper in `src/devops_cli/config/commands.py` that returns the `-schema-location` arguments for a sequence of locations:

- Empty sequence: return `[]`, so kubeconform uses its built-in default. This keeps the command of the existing test `test_kubeconform_reads_only_the_manifests_that_git_lists` (`tests/security/test_security_kubeconform.py:217-247`) with no `-schema-location` flag.
- Sequence that holds `default`: return `["-schema-location", value]` for each distinct value in the given order. This keeps the existing case `schema_locations=("default", catalog)` (`tests/security/test_security_kubeconform.py:388-418`) at `default` and then the catalog.
- Sequence that does not hold `default`: return `["-schema-location", "default"]` first, and then `["-schema-location", value]` for each distinct value in the given order. So `schema_locations=("https://schema-a.example",)` gives `default` and then that location.

Name the helper `build_kubeconform_schema_args`. kubeconform tries the locations in order and stops at a failed download. A probe with no network (`HTTPS_PROXY=http://127.0.0.1:9`) on a `Widget` with a local schema shows the effect: `-schema-location default -schema-location <local>` exits 1 with `failed downloading schema`, and `-schema-location <local> -schema-location default` exits 0. So a person who has no network gives `default` last.

`KubeconformScanner.build_command` and `plan_k8s_validate` both call the helper, so the dry-run plan and the real command cannot drift. Define the literal `"default"` and the kustomize API group as named constants beside their owner rather than inline in more than one function.

### Add the repeatable CLI option

In `src/devops_cli/commands/k8s/security_audit.py`, add to `k8s_validate`:

```python
schema_locations: Annotated[
    list[str] | None,
    typer.Option("--schema-location", help=HELP.k8s.schema_location),
] = None,
```

Make one tuple of the values and pass it to `run_kubeconform_validation` and `plan_k8s_validate`, so the dry-run plan prints the values of the real command. In the tuple, a value stays as it is when it is `default` or starts with `http`, the prefix by which kubeconform knows a URL (`pkg/registry/registry.go:96` in `v0.8.0`). Each other value is a local path and becomes `str(Path(value).absolute())`. The adapter starts kubeconform in the folder of the target (`_resolve_cwd`, `src/devops_cli/security/base.py:653`), so a relative path would name a folder below the manifests. `absolute()` keeps the text of a path template and of a symlink. The pattern of the option matches the existing repeatable list options in `src/devops_cli/commands/k8s/probe.py:74-76` and `src/devops_cli/commands/sandbox.py:150`.

Add `schema_location` to `K8sCommandHelp` in `src/devops_cli/lang/en/help.py` beside `k8s_version` and `strict_schema` (`:575-576`). The text says that a person can give the option again, that the default location stays in use, and that a given `default` keeps its place. Write it in ASD-STE100.

Update `plan_k8s_validate` in `src/devops_cli/k8s/manifest_plans.py` to accept `schema_locations: Sequence[str] = ()` and append the helper's schema-location arguments before the target path, after `-strict`.

### Publish no schema location on the MCP tool

The generator publishes each option of a command on its MCP tool, unless `_PATH_PARAM_RESTRICTIONS` (`src/devops_cli/ai/mcp/generator.py:52`) leaves it out. Rule 11 of `SECURITY.md` (`SECURITY.md:38`) says that a URL or a path that a model gives is untrusted input, and kubeconform would read each location. So add `("k8s", "validate"): {"denied": frozenset({"schema_locations"})}` to that table. The server then refuses a call that gives `schema_locations` with the kind `HALLUCINATED_PARAM` before the command starts. The snapshot of the tool listing and `docs/MCP_TOOLS.md` do not change.

### Suppress kustomization documents by group

Add `_is_kustomization_document` in `src/devops_cli/security/kubeconform.py`. It returns true when a document is a mapping whose `apiVersion` is a string with the API group `kustomize.config.k8s.io` before the slash, as in `kustomize.config.k8s.io/v1beta1`. It does not read `kind`, because Kustomize builds a file that has no `kind`. It covers each version of the group, such as `v1beta1` and `v1alpha1`.

Add `_is_kustomization_only` beside it. It reads each document of the file with the existing `_parse_documents` path and returns true when the file holds at least one manifest document and each manifest document is a kustomization document. A file that holds a kustomization document beside a document of another group returns false, so its other document still goes to kubeconform.

Test the text of the file for `kustomize.config.k8s.io` before this second parse, and do not parse the file when the text does not hold the group. On the folder `k8s` of this repository, one call of `kubernetes_manifests` makes 124 parses today, 238 with no text test and 136 with it, and `is_applicable` and `build_command` each make one call. `_kustomization_skips` uses the same text test.

Change `kubernetes_manifests` to leave out a file that matches `_is_kustomization_only`. The filter uses the content of the file, not its name, so a kustomization document named `base.yaml` or `overlay.yaml` stays out of the kubeconform command. A target with no file left is not applicable and starts no kubeconform, as `KubeconformScanner.is_applicable` already decides (`src/devops_cli/security/kubeconform.py:199-204`).

Add `_kustomization_skips` beside the other helpers. It takes each file path of the command and, after the text test, parses its documents with the existing `_parse_documents` path. For each kustomization document that has a non-empty string `kind`, it collects `f"{apiVersion}/{kind}"`, as in `kustomize.config.k8s.io/v1beta1/Kustomization`, and keeps each value once in input order. It leaves out a value with a comma: kubeconform splits `-skip` at each comma, so the kind `a,Pod` would skip each Pod of the target, and the command would then report invalid manifests as valid. `KubeconformScanner.build_command` extends the command with `["-skip", ",".join(skips)]` when the list is not empty. A file that holds a kustomization document beside a Pod therefore stays in the command with its Pod validated, and kubeconform skips the kustomization document whatever version of the group it uses. In such a file, kubeconform cannot skip a kustomization document that has no `kind` (`missing 'kind' key`), so that document stays a finding.

The argument order becomes:

```text
kubeconform -output json -kubernetes-version <version> [-strict]
  [-schema-location <value> ...] [-skip <API version>/<Kind>,...] <file path> ...
```

The helper sets the order of the `-schema-location` values. The existing exact-argv assertions and the `argv[6:]` slices in `tests/security/test_security_kubeconform.py:217-247`, `:287-315`, `:340-370` and `:388-418` and in `tests/commands/test_k8s_validate.py:113-170` keep their offsets when no schema location and no kustomization skip are given, because the change adds no new argument for an empty sequence.

Keep `_kubeconform_finding` untouched (`src/devops_cli/security/kubeconform.py:142-178`): a `statusError` from kubeconform still becomes a HIGH finding and the command still exits 1 (`src/devops_cli/commands/k8s/security_audit.py:402-414`).

### Test the offline edges

- `tests/security/test_security_kubeconform.py` asserts the adapter command: empty locations give no `-schema-location`; one custom gives `default` then the custom; two custom values keep their order; a repeated value comes one time; a given `default` keeps its place, first in one test and last in one test. It also asserts `kubernetes_manifests` leaves out a file named `kustomization.yaml` and a file named `base.yaml` whose documents all belong to group `kustomize.config.k8s.io`, leaves out a `kustomization.yaml` of this group with no `kind`, and keeps a file that holds a Pod and a kustomization document. It asserts `build_command` for that mixed file contains the mixed path and `-skip kustomize.config.k8s.io/v1beta1/Kustomization`, and names both versions when the file holds a `v1beta1` and a `v1alpha1` kustomization document.
- `tests/commands/test_k8s_validate.py` uses `scanner_fake` and reads `scanner_fake.runs[0].argv`. It passes two `--schema-location` values and asserts `default`, then the two values in order; it runs from the parent directory of the manifests with the relative path template `./schemas/{{.ResourceKind}}.json` and then `default`, and asserts the absolute path and then `default` in the command, and the same absolute path in the output of `--dry-run`; it runs on a folder with a correct Pod and a `kustomization.yaml` and asserts exit 0, no finding for `Kustomization`, and no kustomization path in the command; it runs on a folder with a correct Pod and `base.yaml` holding `apiVersion: kustomize.config.k8s.io/v1beta1` and `kind: Kustomization` and asserts exit 0 and no kustomization path in the command; it runs on a folder with `mixed.yaml` holding a correct Pod and a kustomization document and asserts exit 0, no finding for `Kustomization`, the path of `mixed.yaml`, and `-skip kustomize.config.k8s.io/v1beta1/Kustomization` in the command; it runs on a folder with only a `kustomization.yaml` and asserts exit 1, the reason `No Kubernetes manifest in the target` and no run of kubeconform; it scripts the captured `Widget` report above, runs with `--json`, and asserts exit 1 and a finding with the location `widget.yaml:Widget/blue` and the description `could not find schema for Widget`. The table output prints `fix` and not `description` (`src/devops_cli/output/formatters/tables.py:571`), so only a serialized format shows this text.
- `tests/commands/test_k8s_manifest_dry_run.py` asserts `plan_k8s_validate` includes the schema-location arguments.
- `tests/ai/mcp/test_mcp_argument_refusal.py` calls `k8s_validate` with `schema_locations` and asserts an error of the kind `HALLUCINATED_PARAM` and no run of the handler. This test fails when the option has no `denied` entry. `tests/ai/mcp/test_mcp_tool_listing.py` passes with no change of its snapshot.
- `uv run devops docs generate` regenerates `docs/commands/k8s.md` from the new option.

## Rejected alternatives

- **Pass `-ignore-filename-pattern` with the kustomize file names.** Rejected because the option filters by file name only. A kustomization document named `base.yaml` still goes to kubeconform and gives `could not find schema for Kustomization` with exit code 1, as the probe above shows. The issue requires no finding for a kustomization document of group `kustomize.config.k8s.io`, whatever its file name.
- **Pass a fixed `-skip Kustomization` or a fixed `-skip` GVK list to kubeconform.** Rejected because the kind form also skips a `Kustomization` of any other group. A fixed GVK list is correct only for the versions in it: `-skip kustomize.config.k8s.io/v1beta1/Kustomization` exits 0 on the probe file, while a future version of the group would need a new entry. The adapter instead derives each `-skip` GVK from the kustomization documents of the target, so it covers each version the target holds.
- **Put `default` first also when a person gives it in another place.** Rejected because a person with no network then has no way to validate with a local schema: the probe above exits 1 with `failed downloading schema`.
- **Pass a relative location to kubeconform as it is.** Rejected because kubeconform starts in the folder of the target (`src/devops_cli/security/base.py:653`). A probe with `./schemas/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json` gave `could not find schema for Widget` there, and a real check from the directory of the person.
- **Publish `schema_locations` on the MCP tool and update its snapshot.** Rejected because `SECURITY.md:38` calls a tool that publishes an option for a URL a defect.
- **Add the default location in the CLI and leave `KubeconformScanner.build_command` as it is.** Rejected because the adapter is also called directly by `devops scan report`, the agent tool `k8s_validate_manifests` (`src/devops_cli/ai/tools/builtin_tools.py:541-545`) and the gate check. A default added only in `k8s_validate` would be lost for those callers, and the adapter test in `tests/security/test_security_kubeconform.py` would not prove the requirement.
- **Pass `-ignore-missing-schemas`.** Rejected because the issue requires an unknown kind to stay a finding with exit code 1; `-ignore-missing-schemas` turns an unknown kind into `statusSkipped` (`pkg/validator/validator.go` `ValidateResource` in `v0.8.0`), which `parse_kubeconform_json` does not report (`src/devops_cli/security/kubeconform.py:181-189`).

## Risks / Trade-offs

- A file that holds a kustomization document beside a document of another group goes to kubeconform with a `-skip` argument for each kustomization document, so kubeconform validates the other documents and gives no finding for the kustomization document. The repository has no such file, so no current target changes its command.
- A malformed kustomization file that does not parse stays in the command as an unparseable YAML file and gives a finding. `devops k8s lint` renders kustomizations and fails on a broken kustomization, so the finding is correct for an unreadable file. A kustomization document with no `kind` stays a finding only in a file that also holds another manifest, because kubeconform cannot skip it.
- A target with only kustomization files is `not_applicable`, so `devops k8s validate` exits 1 and says `No Kubernetes manifest in the target`, as for each target with no manifest.
- `is_kubernetes_manifest` still returns true for a kustomization file, so other callers keep their current result. Only `kubernetes_manifests` applies the file filter and `KubeconformScanner.build_command` applies the `-skip` arguments.

## Open Questions

None.
