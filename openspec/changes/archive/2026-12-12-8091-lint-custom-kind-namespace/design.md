# Design

Read the CRD scope from the folder stream (`_crd_scopes`) and key it by API group and kind. `_namespace_folder_stream` splits the objects that name no namespace in three: `Namespaced` custom kinds get the namespace in the lint, `Cluster` custom kinds stay as they are, and the rest go to the function as before. The function is the only tool that knows the built-in kinds, so the lint keeps it for them. Rejected: a placeholder namespace for the function to replace; it adds a fake value and a second step for the same result.

Existing Tool Considered: `set-namespace` of `kptdev/krm-functions-catalog` stays in use for built-in kinds; it cannot read a CRD scope.
