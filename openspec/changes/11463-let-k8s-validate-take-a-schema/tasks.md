# Tasks

## 1. Behavior: schema locations and kustomization skip in the kubeconform adapter

Kind: behavior.

- [ ] 1.1 In `tests/security/test_security_kubeconform.py`, add adapter tests that `run_kubeconform_validation` passes `-schema-location default` then one custom location, keeps two custom locations in the given order after `default`, does not duplicate `default` when `schema_locations=("default", custom)` is given, and passes no `-schema-location` argument when `schema_locations` is empty. Add a test that a target with a Pod manifest and a `kustomization.yaml` produces a command with `-ignore-filename-pattern` whose regular expression matches `kustomization.yaml`, `kustomization.yml` and `Kustomization`. Update the exact-argv assertions and `argv[6:]` slices in the existing tests at `tests/security/test_security_kubeconform.py:217-247`, `:287-315`, `:340-370` and `:388-418` for the new ignore-pattern arguments.
  Verification: `$ uv run pytest -n 4 tests/security/test_security_kubeconform.py` (the new cases fail before task 1.2)
- [ ] 1.2 In `src/devops_cli/config/commands.py`, add a helper that returns the `-schema-location` arguments: none for an empty sequence, else `-schema-location default` followed by each distinct given value in input order with a duplicate `default` skipped. Add named constants for the `default` literal and the kustomization ignore regular expression beside their owner in `src/devops_cli/config/constants.py`. In `src/devops_cli/security/kubeconform.py`, change `KubeconformScanner.build_command` to add the helper's arguments after `-strict`, then `-ignore-filename-pattern` with the kustomization regex, then the file paths. Update the docstrings of `build_command`, `run_kubeconform_validation` and `kubernetes_manifests` where they describe the adapter arguments.
  Verification: `$ uv run pytest -n 4 tests/security/test_security_kubeconform.py`

## 2. Behavior: CLI option, kustomization result and unknown-kind finding

Kind: behavior.

- [ ] 2.1 In `tests/commands/test_k8s_validate.py`, add a test that runs `devops k8s validate` with `--schema-location https://schema-a.example --schema-location https://schema-b.example` and asserts the kubeconform command contains `-schema-location default`, then both values in the given order. Add a test on a folder with a correct Pod and a `kustomization.yaml` holding `apiVersion: kustomize.config.k8s.io/v1beta1` and `kind: Kustomization`: the kubeconform fake answers `{"resources": []}`, the command exits 0 with no finding for `Kustomization`, and the command has the kustomization ignore pattern. Add a test that scripts the captured `Widget` report of `design.md` for a `widget.yaml` document, passes one `--schema-location`, and asserts exit 1, a finding that names `widget.yaml` and reports `could not find schema for Widget`, and the default location before the given location. Update the `argv[6:]` offset at `tests/commands/test_k8s_validate.py:144`. In `tests/commands/test_k8s_manifest_dry_run.py`, extend `test_plan_k8s_validate` to assert that `plan_k8s_validate` with one custom location includes the schema-location arguments and the ignore-pattern flag.
  Verification: `$ uv run pytest -n 4 tests/commands/test_k8s_validate.py tests/commands/test_k8s_manifest_dry_run.py` (the new cases fail before task 2.2)
- [ ] 2.2 In `src/devops_cli/commands/k8s/security_audit.py`, add the repeatable `schema_locations` option `--schema-location` to `k8s_validate` with `HELP.k8s.schema_location`, and pass `tuple(schema_locations or ())` as `schema_locations` to `run_kubeconform_validation` and `plan_k8s_validate`. In `src/devops_cli/k8s/manifest_plans.py`, add `schema_locations: Sequence[str] = ()` to `plan_k8s_validate` and use the shared schema-location helper and the kustomization ignore pattern in the planned command. In `src/devops_cli/lang/en/help.py`, add `schema_location` to `K8sCommandHelp` beside `k8s_version` and `strict_schema`; state that the option repeats and that the default schema location stays in use.
  Verification: `$ uv run pytest -n 4 tests/commands/test_k8s_validate.py tests/commands/test_k8s_manifest_dry_run.py tests/security/test_security_kubeconform.py`
- [ ] 2.3 Regenerate the command documents after the option change with `uv run devops docs generate` and commit the generated change under `docs/`.
  Verification: `$ uv run devops docs generate && uv run devops docs check`

## 3. Documents: kubeconform knowledge base page

Kind: documents.

- [ ] 3.1 Update `src/devops_cli/ai/knowledge_base/it_domains/tools/kubeconform.md` to state that `devops k8s validate` accepts repeated `--schema-location` values, keeps the kubeconform default location beside them, ignores kustomization files of `kustomize.config.k8s.io`, and keeps an unknown kind as a finding with exit code 1. Add an example of the repeatable option to the CLI invocations section.
  Verification: `$ uv run devops docs check`

## 4. Checks

Kind: other.

- [ ] 4.1 Run the repository lint gate over the changed tree.
  Verification: `$ make lint`

## Workflow follow-up

- Archive the change when every task is ticked: `uv run devops openspec archive 11463-let-k8s-validate-take-a-schema`.
- Pending an agent: run `uv run pytest -n 4 tests/commands/test_k8s_validate.py tests/commands/test_k8s_manifest_dry_run.py tests/security/test_security_kubeconform.py` on `origin/main` after the merge and post the result in one comment on the item.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
