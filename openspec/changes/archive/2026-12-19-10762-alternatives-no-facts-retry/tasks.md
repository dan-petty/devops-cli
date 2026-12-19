# Tasks

## 1. Behavior

- [x] 1.1 Write the failing test: a reply that names a tool with no facts gets one more turn to read them
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_alternatives.py -q -k names_a_tool`
- [x] 1.2 Return a `no_facts` reply once, with a message that names the tool URL
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_alternatives.py -q`

## 2. Documents

- [x] 2.1 Name the extra turn in `docs/roadmap/alternatives.md`
  - Verification: `$ uv run devops docs check`
