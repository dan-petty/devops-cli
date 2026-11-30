# Design

## Decisions
- One adapter, one tool. `PolarisScanner` keeps the sandbox profile, the empty working directory and the outcome rules of the scanner base class.
- The namespace belongs to the scanner object, because the command and the parser both need it.
- The parser keeps only the resources of the namespace, because Polaris lists controllers of every namespace. The recorded run holds such a resource, so a test fails if the filter goes.
- The audit uses the default checks of Polaris. A repository that needs exemptions can add a Polaris config file in a later item.
- `--only-show-failed-tests` keeps passed checks out of the report, and `--log-level error` leaves only errors on standard error, which a failed scan shows as its reason.

## Rejected alternatives
- Trivy `k8s` (0.76.2): in the devtools image, 50 s, security checks only, and no probe check.
- Kubescape: a security posture scanner that downloads its control frameworks. The sandbox profile reaches only the Kubernetes API server.
- kor (0.7.1): finds unused resources only, 253 s on the same cluster. It is a candidate for the findings that Polaris does not cover.
- No `--namespace` flag with only the parser filter: Polaris would then read each namespaced kind of the whole cluster for a one-namespace scan.
