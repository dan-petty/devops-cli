# Design

## Context

See `proposal.md` - Why. `kubernetes_manifests` (`src/devops_cli/security/kubeconform.py:179-197`) already leaves out a file whose manifest documents all belong to Kustomize through `_is_kustomization_only` (`:159-162`). `is_kubernetes_manifest` (`:66-83`) accepts each YAML document that holds `apiVersion` through `_is_manifest_document` (`:51-63`), and a Helm `Chart.yaml` needs `apiVersion` and no `kind`. The review pipeline also calls `is_kubernetes_manifest` (`src/devops_cli/ai/review/pipeline.py:603`), so its result stays unchanged.

A folder with `ok.yaml` holding a valid ConfigMap, `chart/Chart.yaml` holding `apiVersion: v2`, `name: web` and `version: 1.0.0`, and `other.yaml` holding `apiVersion: v1` and no `kind` gives these kubeconform `v0.8.0` runs:

```text
$ kubeconform -output json -kubernetes-version master -strict ok.yaml chart/Chart.yaml
{
  "resources": [
    {
      "filename": "chart/Chart.yaml",
      "kind": "",
      "name": "",
      "version": "v2",
      "status": "statusError",
      "msg": "error while parsing: missing 'kind' key"
    }
  ]
}
exit=1
$ kubeconform -output json -kubernetes-version master -strict other.yaml
{
  "resources": [
    {
      "filename": "other.yaml",
      "kind": "",
      "name": "",
      "version": "v1",
      "status": "statusError",
      "msg": "error while parsing: missing 'kind' key"
    }
  ]
}
exit=1
```

`kubeconform -h` on `v0.8.0` lists `-ignore-filename-pattern value` as a regular expression over paths and `-skip string` as a comma-separated list of kinds or GVKs. Neither option selects a file by the absence of a `kind`.

Sample source: `kubeconform -output json -kubernetes-version master -strict other.yaml`

The command test for `other.yaml` scripts this captured `v0.8.0` report, with `filename` set to the test path.

## Goals / Non-Goals

**Goals:**

- A `Chart.yaml` whose manifest documents all hold no `kind` stays out of `kubernetes_manifests`, the kubeconform command and the applicable set.
- Any other file with `apiVersion` and no `kind` stays a finding.
- A `Chart.yaml` that holds a manifest document with a `kind` stays in the manifest set.

**Non-Goals:**

- Change `is_kubernetes_manifest` or the review pipeline.
- Add a kubeconform flag, a command option or a configuration setting.
- Filter an unparseable `Chart.yaml` out of the unparseable-YAML finding.

## Decisions

### Filter in kubernetes_manifests with a helper on file name and missing kind

Add `_CHART_METADATA_FILENAME: Final = "Chart.yaml"` at module level and a helper `_is_chart_metadata_only(path)` beside `_is_kustomization_only`. The helper returns `False` when `path.name != _CHART_METADATA_FILENAME`, before it parses the file. It parses the documents with `_parse_documents`, keeps the manifest documents with `_is_manifest_document`, and returns `True` when at least one manifest document exists and each has no `kind` key (`"kind" not in doc`). `kubernetes_manifests` adds `and not _is_chart_metadata_only(path)` beside `and not _is_kustomization_only(path)`. The name test runs first, so a normal manifest gets no second parse. `_parse_documents` returns `None` for an unparseable file, so the helper returns `False` and `_is_unparseable_yaml` keeps that file as a finding.

### Rejected alternatives

- **Reject each document without `kind` in `is_kubernetes_manifest`.** The review pipeline calls `is_kubernetes_manifest` (`src/devops_cli/ai/review/pipeline.py:603`), and `_is_manifest_document` uses `apiVersion` alone on purpose (`src/devops_cli/security/kubeconform.py:54-63`). That rule would drop each malformed manifest without `kind` from kubeconform, against the criterion that `other.yaml` with `apiVersion: v1` and no `kind` stays a finding.
- **Select by document content alone, for each file with `apiVersion: v1` or `v2` and no `kind`.** The acceptance criterion requires `other.yaml` with `apiVersion: v1` and no `kind` to stay a finding, and Helm values files can hold other keys. The file name `Chart.yaml` and the missing `kind` identify the Helm chart metadata.
- **Pass `-ignore-filename-pattern Chart.yaml` to kubeconform.** `kubeconform -h` on `v0.8.0` gives a regular expression over paths, so it would also skip a `Chart.yaml` that holds a manifest document with a `kind`, and it cannot express the missing-`kind` condition.

## Risks / Trade-offs

- A `Chart.yaml` that holds an invalid manifest document with no `kind` stays out of kubeconform. Helm reads the file as chart metadata, not as a cluster object, and kubeconform has no schema for it, so the file gives no finding.
- An unparseable `Chart.yaml` stays a finding through `_is_unparseable_yaml`, because a broken chart metadata file is still a fault.
