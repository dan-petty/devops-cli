## REMOVED Requirements

### Requirement: The architecture spec verifier has no indentation rule
**Reason**: `devops ai spec` and its verifier `src/devops_cli/ai/spec/` are deleted (#11378). The verifier read no spec file and tested every source file for the three fixed names `telnetlib`, `cgi` and `pipes`, so the requirement has no subject. The nesting cap of this capability stays with Ruff `PLR1702` at 4 blocks and `devops scan complexity` (the other three requirements of this spec).
