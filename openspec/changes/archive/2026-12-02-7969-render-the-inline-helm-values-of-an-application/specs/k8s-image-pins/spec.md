## ADDED Requirements

### Requirement: Inline Helm values and parameters rendering
The chart command builder SHALL write non-empty `helm.valuesObject` (serialized as YAML) or `helm.values` text to `<render-dir>/values.yaml`, pass `--values <path>` after any `helm.valueFiles` `--values` flags, and append each `helm.parameters` entry after inline values using `--set-string` when `forceString` is true and `--set` otherwise. If both `helm.values` and `helm.valuesObject` are set on a chart source, it SHALL raise `ImagePinError` naming the Application and `valuesObject`.

#### Scenario: Chart source with valuesObject and parameters
- **WHEN** an Application `demo` chart source sets `helm.valuesObject` to `{replicaCount: 2}` and `helm.parameters` with `image.tag` (`forceString: true`) and `replicaCount` (`forceString` false)
- **THEN** the `helm template` argv places the inline `--values` after `valueFiles` and ends with `--set-string image.tag=1.2.3 --set replicaCount=2`, while an image tag named in inline values or parameters counts as named by `_value_file_texts` and `_names_tag`

#### Scenario: Chart source setting both values and valuesObject
- **WHEN** an Application `demo` chart source sets both `helm.values` and `helm.valuesObject`
- **THEN** `collect_image_pins` raises `ImagePinError` whose message names `demo` and `valuesObject`
