# Spec Delta

## REMOVED Requirements

### Requirement: The Argo CD gate permits the placeholder only in host fields
**Reason**: The Argo CD gate (`check_argocd_gate`) had no caller outside its own test: no command, hook or workflow ran it (#11313), and this change deletes it.
**Migration**: None. No product path checks the placeholder domain of an Application's rendered manifests any more.
