## REMOVED Requirements

### Requirement: Refine unit runs in five ordered isolated phases
**Reason**: Each phase held a placeholder, so the refine Job did no work (#11220).
**Migration**: The pod runs the refine unit in one container. #10265 brings the phases back when each phase calls the refine engine.
