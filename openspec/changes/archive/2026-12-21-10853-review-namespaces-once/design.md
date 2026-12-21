# Design

## Decisions

- `dispatch.resolve_namespaces` gives one `ProjectNamespaces` for each review: names, an error or a reason. `read_catalog` calls it before the fact loop and puts the result on `CatalogResult`. `run_review` gives the same result to `evaluate_sre`.
- The setting stays an override. When it lists names, the review sends no read of the labels.
- The loader rule needs `namespace=~"{namespaces}"` in each field of a `rows` fact that groups or joins by `namespace` or `pod`. A fixed namespace next to it reads that namespace only in the review that owns it.
- The runner facts, `loki.alternatives_checks`, `prometheus.ingress_codes` and the private ingress facts keep their scope. A test names each one with its reason.

## Rejected alternatives

- A new `requires` kind for the namespace of the Service: the `{namespaces}` placeholder and the skip of a missing series give the same result with no new code.
- A fixed namespace of the Service in Python: two mechanisms for one quantity.
