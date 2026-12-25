# Design

## Context

See `proposal.md` - Why. `run_kubeconform_validation` already has the `schema_locations` parameter (`src/devops_cli/security/kubeconform.py:230-245`), and `KubeconformScanner.build_command` appends `-schema-location <value>` for each given value (`src/devops_cli/security/kubeconform.py:206-222`). `k8s_validate` calls it without the parameter (`src/devops_cli/commands/k8s/security_audit.py:389-393`), and `plan_k8s_validate` builds the dry-run command without schema locations (`src/devops_cli/k8s/manifest_plans.py:348-364`).

kubeconform `v0.8.0` on `PATH` gives the two relevant edges:

- `pkg/validator/validator.go` `New` in kubeconform `v0.8.0` sets the built-in schema location only when `len(schemaLocations) == 0`. Any `-schema-location` therefore replaces the default unless the command also passes the literal `default`.
- `pkg/registry/registry.go` `New` in kubeconform `v0.8.0` expands the literal `default` to `https://raw.githubusercontent.com/yannh/kubernetes-json-schema/master/{{ .NormalizedKubernetesVersion }}-standalone{{ .StrictSuffix }}/{{ .ResourceKind }}{{ .KindSuffix }}.json`.

A probe on the tree confirmed the missing-schema finding and the ignore option:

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
$ kubeconform -output json -ignore-filename-pattern 'kustomization\.ya?ml$' -schema-location default kustomization.yaml
{
  "resources": []
}
exit=0
```

The census is `git grep -l 'apiVersion: kustomize.config.k8s.io' -- '*.yaml' '*.yml' | wc -l` = 12 tracked YAML files, all under `k8s/` and all named `kustomization.yaml`. `git ls-files | grep -E '(^|/)(kustomization\.ya?ml|Kustomization)$' | wc -l` = 15; the 3 other files under `tests/fixtures/` have no `apiVersion` and already stay out of `kubernetes_manifests` (`src/devops_cli/security/kubeconform.py:49-81`).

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
- A kustomization file gives no finding, while a kind that no schema location knows stays a finding with exit code 1.
- The dry-run plan of the command shows the same schema-location and ignore-pattern arguments as the real command.

**Non-Goals:**

- Replace kubeconform or add a schema registry or cache option to the CLI.
- Change `devops k8s validate-policy`, the `Security Scan` step or the `kubeconform` pre-commit hook.
- Exclude files whose content holds `kustomize.config.k8s.io` but whose name is not one of the kustomize file names. No such file exists in the tracked YAML files of the repository (the census above finds 12, all `kustomization.yaml`).
- Change the JSON finding shape, the table columns or the output formats.

## Decisions

### Keep the default schema location beside custom locations

Add a shared helper in `src/devops_cli/config/commands.py` that returns the `-schema-location` arguments for a sequence of locations:

- Empty sequence: return `[]`, so kubeconform uses its built-in default. This keeps the command of the existing test `test_kubeconform_reads_only_the_manifests_that_git_lists` (`tests/security/test_security_kubeconform.py:217-247`) with no `-schema-location` flag.
- Non-empty sequence: return `["-schema-location", "default"]`, then `["-schema-location", value]` for each distinct value in the sequence in input order, skipping a value equal to `default`. This keeps the existing case `schema_locations=("default", catalog)` (`tests/security/test_security_kubeconform.py:388-418`) at one `default` followed by the catalog, and makes `schema_locations=("https://schema-a.example",)` produce `default` then that location.

`KubeconformScanner.build_command` and `plan_k8s_validate` both call the helper, so the dry-run plan and the real command cannot drift. Define the literal `"default"` and the ignore regex as named constants beside their owner rather than inline in two functions.

### Add the repeatable CLI option

In `src/devops_cli/commands/k8s/security_audit.py`, add to `k8s_validate`:

```python
schema_locations: Annotated[
    list[str] | None,
    typer.Option("--schema-location", help=HELP.k8s.schema_location),
] = None,
```

Pass `schema_locations=tuple(schema_locations or ())` to `run_kubeconform_validation` and `plan_k8s_validate`. The pattern matches the existing repeatable list options in `src/devops_cli/commands/k8s/probe.py:74-76` and `src/devops_cli/commands/sandbox.py:150`.

Add `schema_location` to `K8sCommandHelp` in `src/devops_cli/lang/en/help.py` beside `k8s_version` and `strict_schema` (`:575-576`). The text names the option's repeatable use and says that the default location stays in use. Write it in ASD-STE100.

Update `plan_k8s_validate` in `src/devops_cli/k8s/manifest_plans.py` to accept `schema_locations: Sequence[str] = ()` and append the helper's schema-location arguments plus the ignore-pattern flag before the target path, after `-strict`.

### Ignore kustomization files with the kubeconform option

Add `-ignore-filename-pattern` with the regular expression `(^|/)(kustomization\.ya?ml|Kustomization)$` to `KubeconformScanner.build_command`, after the schema-location arguments and before the file paths. The regular expression matches a relative path and an absolute path, and covers the three default kustomize file names. kubeconform `v0.8.0` ignores an explicitly named file that matches the regex, as the probe above shows.

The argument order becomes:

```text
kubeconform -output json -kubernetes-version <version> [-strict]
  [-schema-location <value> ...] -ignore-filename-pattern <regex> <file path> ...
```

The exact-argv assertions and slice offsets in `tests/security/test_security_kubeconform.py:217-247`, `:287-315`, `:340-370` and `:388-418` and in `tests/commands/test_k8s_validate.py:113-170` change to include the two ignore-pattern arguments. The file-path offset changes from `argv[6:]` to `argv[8:]` when no schema location is given.

Keep `_kubeconform_finding` untouched (`src/devops_cli/security/kubeconform.py:142-178`): a `statusError` from kubeconform still becomes a HIGH finding and the command still exits 1 (`src/devops_cli/commands/k8s/security_audit.py:402-414`).

### Test the offline edges

- `tests/security/test_security_kubeconform.py` asserts the adapter command: empty locations give no `-schema-location`; one custom gives `default` then the custom; two custom values keep their order; a given `default` is not duplicated; the ignore-pattern regex matches all three kustomize names.
- `tests/commands/test_k8s_validate.py` uses `scanner_fake` and reads `scanner_fake.runs[0].argv`. It passes two `--schema-location` values and asserts `default`, then the two values in order; it runs on a folder with a correct Pod and a `kustomization.yaml` and asserts exit 0, no finding for `Kustomization`, and the ignore-pattern flag; it scripts the captured `Widget` report above and asserts exit 1 and a finding that names the document and reports `could not find schema for Widget`.
- `tests/commands/test_k8s_manifest_dry_run.py` asserts `plan_k8s_validate` includes the schema-location arguments and the ignore-pattern flag.
- `uv run devops docs generate` regenerates `docs/commands/k8s.md` and `docs/CLI_REFERENCE.md` from the new option.

## Rejected alternatives

- **Filter documents whose `apiVersion` is `kustomize.config.k8s.io` in Python.** This adds a YAML parser path to the adapter, while kubeconform already has `-ignore-filename-pattern` (`kubeconform -h` in `v0.8.0`; the probe above exits 0 with the pattern). The tracked files that hold that group are all named `kustomization.yaml` (12 of 12 from the census), so the tool option covers the set without a second parser.
- **Add the default location in the CLI and leave `KubeconformScanner.build_command` as it is.** Rejected because the adapter is also called directly by `devops scan report`, the agent tool `k8s_validate_manifests` (`src/devops_cli/ai/tools/builtin_tools.py:541-545`) and the gate check. A default added only in `k8s_validate` would be lost for those callers, and the adapter test in `tests/security/test_security_kubeconform.py` would not prove the requirement.
- **Pass `-skip Kustomization` to kubeconform.** Rejected because the group has more than one API version (`kustomize.config.k8s.io/v1beta1` in the 12 tracked files, and kustomize also defines `v1alpha1`), while the skip option names kinds or GVKs; the filename option covers the file set and is what `kubeconform -h` gives for paths to ignore (`kubeconform -h`, `-ignore-filename-pattern value`).
- **Pass `-ignore-missing-schemas`.** Rejected because the issue requires an unknown kind to stay a finding with exit code 1; `-ignore-missing-schemas` turns an unknown kind into `statusSkipped` (`pkg/validator/validator.go` `ValidateResource` in `v0.8.0`), which `parse_kubeconform_json` does not report (`src/devops_cli/security/kubeconform.py:181-189`).

## Risks / Trade-offs

- A kustomization document in a file with another name is still validated as a cluster object. The repository has no such file (12 of 12 are `kustomization.yaml`), and a file with a non-standard name is not a kustomize default file. If one appears later, the finding names its file and a follow-up can add content detection.
- The ignore pattern also hides a malformed file named `kustomization.yaml`, including one that breaks kustomize itself. `devops k8s lint` renders kustomizations and fails on a broken kustomization, so kubeconform does not need to read it.
- Adding a kustomization path to the kubeconform arguments while passing an ignore pattern keeps the path in the command line. A test that asserts the path is absent would fail; the test asserts the ignore-pattern flag instead, which is the kubeconform contract (`kubeconform -h`).

## Open Questions

None.
