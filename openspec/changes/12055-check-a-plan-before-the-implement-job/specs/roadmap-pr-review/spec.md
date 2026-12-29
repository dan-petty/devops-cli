## MODIFIED Requirements

### Requirement: A search with read tools finds the texts that a plan leaves opposite
For a plan, the phase `agent` SHALL make one search after the two reviewers, with the prompt `roadmap_review_search.md` and the task `ai.tasks.review_defects`. It SHALL look for texts that say the opposite and for callers that break and that the plan does not name. It SHALL hold only the tools `search_code`, `list_files` and `read_file` on the clone at the judged head. A blocking claim that does not hold SHALL join the statements for defects. A pull request with code SHALL get no search.

#### Scenario: The search reads the head of a plan
- **WHEN** the work tree of the clone holds another text than the judged head and the search of a plan reads the file
- **THEN** the tool gives the text of the judged head, and the search gets the tools `search_code`, `list_files` and `read_file` and no other tool

#### Scenario: A small claim is no statement
- **WHEN** the two reviewers answer mergeable for a plan, and each claim of the search is small or holds
- **THEN** the phase makes no confirm run and the verdict is mergeable

#### Scenario: A delivery gets the two reviewers only
- **WHEN** the phase `agent` reviews a delivery and no reviewer asks for a fix
- **THEN** it makes the two runs of the reviewer of defects and no other run with tools
