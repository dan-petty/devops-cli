# Delta for ai-gateway-routing

## ADDED Requirements

### Requirement: GPU family label fallback for threshold selection
`_newest_architecture` SHALL read `nvidia.com/gpu.architecture` from DaemonSet `nodeSelectorTerms` first, and SHALL fall back to `nvidia.com/gpu.family` only when the template holds no `nvidia.com/gpu.architecture` expression.

#### Scenario: A tier uses the GPU family label as fallback
- **WHEN** a tier template holds `nvidia.com/gpu.family` with `ampere` and no `nvidia.com/gpu.architecture` expression
- **THEN** the threshold reader returns `ampere`

#### Scenario: A tier holds both architecture and family labels
- **WHEN** a tier template holds both `nvidia.com/gpu.architecture` and `nvidia.com/gpu.family` with different values
- **THEN** the threshold reader returns the `nvidia.com/gpu.architecture` value
