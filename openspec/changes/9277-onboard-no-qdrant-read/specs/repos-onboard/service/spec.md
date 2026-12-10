## ADDED Requirements

### Requirement: The Service round sends no Qdrant request
The `onboard` row of the Service SHALL check rows 2 to 10, 12 and 16 (`ONBOARD_CHECK_ROWS`), and SHALL NOT check row 15 (RAG), because the Service holds no Qdrant key (#6518). The check pass, the write pass and the re-read of a round SHALL send no Qdrant request. `devops repos onboard` SHALL keep row 15 for a caller that holds the key.

#### Scenario: A round that needs the write pass
- **WHEN** `run_onboard_for_repo` runs on a repository that needs the write pass, so that the round runs the check pass, the write pass and the re-read, with the fake Qdrant client of the Qdrant seam installed
- **THEN** the round opens one draft template pull request, and the fake Qdrant client records no call
