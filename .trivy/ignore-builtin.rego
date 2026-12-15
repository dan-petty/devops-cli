# Scope the `trivy-configmap-size` pre-commit hook to custom `USER-*` Rego checks
# under `.trivy/checks/`. Built-in Trivy checks still run in `Security Scan`
# (`devops scan report`), which passes no `--ignore-policy` flag.
package trivy

import rego.v1

ignore if {
	not startswith(input.ID, "USER-")
}
