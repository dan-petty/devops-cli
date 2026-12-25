# Spec Delta

## REMOVED Requirements

### Requirement: The Argo CD gate reads the sources of another repository
**Reason**: `check_argocd_gate`, which the requirement names, had no caller outside its own test: no command, hook or workflow ran it (#11313).
**Migration**: None. `devops k8s image-pins` reads and checks the sources of another repository itself, and the requirement "A source of another public repository is fetched at its revision" stays.

### Requirement: The Argo CD gate reads a plain equals of a path build as a string
**Reason**: `check_argocd_gate`, which the requirement names, had no caller outside its own test (#11313). `devops k8s image-pins` keeps the shared safe loader of a path build.
**Migration**: None.
