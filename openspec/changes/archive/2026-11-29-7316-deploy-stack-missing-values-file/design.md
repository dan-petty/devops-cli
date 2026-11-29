# Design

## Decisions
- Add `EnvironmentTree.require_value_files(trees)` alongside `require` and `require_applications` so one offline tree validator serves both `deploy-stack` and `teardown-stack`, in both dry-run and real modes.
- Resolve values paths through `SourceTrees.origin_value_file` so plain paths and `$ref` entries matching `trees.origin` resolve against the local checkout without triggering git fetches for external repositories.
- Check only paths resolving inside `self.root.resolve()`. Accumulate every missing file across `self.application_dirs` and raise a single `ConfigurationError` (`key="kubernetes.dir"`) naming all of them.
- Call `env.require_value_files(trees)` right after `_source_trees(...)` and before target collection or kubectl/helm execution in both `deploy_stack` and `teardown_stack`.

## Rejected alternatives
- Resolving every `$ref` via `SourceTrees.value_file`: triggers external git fetches during validation/dry-run and fails on non-origin refs that are out of tree scope.
- Checking only selected stack Applications: misses broken trees during `teardown-stack` or when unrelated Applications in the tree reference missing values files.
