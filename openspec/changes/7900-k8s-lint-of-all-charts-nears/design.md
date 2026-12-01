# Design

## Decisions

- **Remove CustomResourceDefinition documents from the renders folder unless the config of the tree declares a custom check whose scope names that kind.**: No enabled check reads a CustomResourceDefinition, and the `make k8s-charts` run without them takes 30 s to 60 s. The guard keeps a config that does check them.
- **Keep one kube-linter run for the whole tree and give it a wall limit of 900 s, set by a new default constant.**: The checks `non-isolated-pod` and `dangling-service` read sibling files. 900 s is more than twice the 363 s that the issue records on a loaded host, and it still bounds a hung tool.
- **Filter by splitting each render file on `---` lines and rewrite a file only when it drops a document.**: Files keep their text, so the existing tests that compare file content stay true, and a file with no CRD is not touched.
- **A TARGET lint keeps all documents and the default 300 s limit.**: A person who names a folder asks for that folder to be linted as it is.

## Rejected alternatives

- **Remove CustomResourceDefinition documents always.**: .kube-linter.yaml:37:`objectKinds: [PersistentVolumeClaim]` shows a custom check scopes to a kind. A config with `objectKinds: [CustomResourceDefinition]` would lose its objects with no message.
- **One kube-linter run for each rendered file or chart source.**: .kube-linter.yaml:26:`- non-isolated-pod` enables a check that reads sibling files, so a run for each file reports false findings.
- **Keep the CustomResourceDefinition documents and only raise the limit.**: The issue measures 238 s and 247 s with them against 30 s to 60 s without them, so the limit alone leaves the run near the bound.
- **Run several kube-linter processes at the same time.**: The issue measures the timeout at a load average of about 23 on 16 CPUs, so more processes add load.
- **Raise the limit of kube-linter itself.**: src/devops_cli/config/defaults.py:344:`DEFAULT_SECURITY_SCANNER_TIMEOUT_SECONDS: float = 300.0` shows the 300 s is the default of the devops CLI, not a kube-linter setting.

## Security

The change reads only the rendered files of the tree and the `.kube-linter.yaml` of its repository. No new host, credential or network call crosses a trust boundary. It removes CustomResourceDefinition documents from the lint input, so a person must confirm that the config of the tree declares no check of that kind, or that the guard keeps the documents. The guard test `test_drop_custom_resource_definitions_keeps_the_kind_that_the_config_checks` fails if a CRD-scoped custom check loses its objects. It does not loosen any enabled check: the checks of the config stay as they are, and a TARGET lint keeps every document.
