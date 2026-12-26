## REMOVED Requirements

### Requirement: Diagram generator emits flowchart
**Reason**: `src/devops_cli/ai/diagram.py` and its test `tests/ai/test_ai_diagram.py` are deleted (#11378). The generator returned a fixed Mermaid string, so a change of the code did not change the diagram. The `pygrep-mermaid-graph` hook and the rendering and theme requirements of this spec stay, because the docs site still renders the Mermaid blocks of the repository documents.
