# Design: Add one privacy gate for every brain write

## Context

`#9643` (design decision 8) requires one offline privacy gate shared by workstation writes, `brain-mcp`, job publish writes, and curator runs.

## Decisions

- **Single gate function with origin enum**: `gate_text(text, origin=GateOrigin.WORKSTATION, ...)` applies universal refusals (`secret`, `secret_value`, `entropy`, `email`) for all origins, refuses `injection` and `action` for `job` records while marking them on `workstation`/`curator` records, and collects private labels and security class flags without logging input text or matched values.
- **In-process gitleaks TOML compilation**: Read `.gitleaks.toml` (packaged via Hatch `force-include` at `devops_cli/data/gitleaks.toml` with repo fallback) and `roadmap.brain.private_rules_path` using `tomllib`, compile regexes and regex allowlists with Python `re`, and cache compiled private rules by `(path, mtime_ns, size)`. Missing, unset, unreadable, or empty private rule files set `public_allowed=False` without refusing private writes.
- **Local Shannon entropy check**: Flag runs of `>= 32` characters from `[A-Za-z0-9_+/=-]` with entropy `>= 4.5` bits/char while allowing pure hexadecimal SHAs and UUIDs, avoiding an extra third-party dependency.
- **Zero-network CLI command**: `devops brain gate --stdin` reads standard input, prints only labels/marks (plain or `--json`), exits `1` on refusal and `0` otherwise, and opens no socket.
