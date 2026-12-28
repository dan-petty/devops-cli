# Design

## Context

See `proposal.md` - Why. `_compile_gitleaks_toml` parses a gitleaks TOML string with `tomllib.loads` and passes the table to `_compile_gitleaks_data` (`src/devops_cli/roadmap/brain_gate.py:128-132`). `load_private_rules` parses the private file once into `data` and passes the same table to `_compile_gitleaks_data` and `_has_extend_path` (`:229-235`). Nine lookups read keys of that table: `rules`, `id`, `regex`, `secretGroup`, `allowlists`, `path`, `extend`, `path`, `regexes` (`:138, :139, :140, :143, :145, :152, :163, :166, :175`), counted with `grep -n '\.get(' src/devops_cli/roadmap/brain_gate.py`. The packaged `.gitleaks.toml` already uses the usual case `useDefault` and `secretGroup` (`.gitleaks.toml:4`, `.gitleaks.toml:19`), and `load_gitleaks_rules` compiles it through the same functions (`src/devops_cli/roadmap/brain_gate.py:196-201`).

## Goals / Non-Goals

**Goals:**

- Give every lookup of a parsed gitleaks table the same case rule, in one place.
- Keep the gate offline with one read of the private file, and keep the public packaged rules and both call sites of `load_private_rules` unchanged.

**Non-Goals:**

- Follow `extend.path` into a second file, or change the `extend.path` and `extend.useDefault` results of #11902.
- Change the handling of a missing, empty or malformed file.
- Read a key that the gate does not read today, such as `regexTarget` or a top-level `[allowlist]`.

## Decisions

### D1: Lower-case every key of the parsed table in one recursive pass at parse time

Add a private helper `_lowercase_keys(value)` in `src/devops_cli/roadmap/brain_gate.py`. It returns a mapping with every key lowered and every value recursed (a list of tables, such as `[[rules]]` or `[[rules.allowlists]]`, becomes a list of lowered tables; every other value returns as is). Apply it to the result of `tomllib.loads` at the two parse points: `_compile_gitleaks_toml` (`:132`) and `load_private_rules` (`:231`). Then change the `secretGroup` lookup (`:143`) to `secretgroup`; the other eight lookups already use lower-case keys.

One pass covers all nine lookups, so a lookup that a later change adds reads a lower-case key by default. The gate reads one file, so the pass runs at most once per parse of that file.

### D2: A table that names one key in two cases blocks public promotion

A table that holds both `regex` and `Regex` has one key left after the pass. gitleaks 8.30.1 does not decide by the order in the file: in 12 runs for each order, the key with a capital letter won over the key in lower case each time, and between two keys with a capital letter (`ID` and `Id`) the result changed from run to run. So the gate cannot know which value the hook uses.

`load_private_rules` therefore returns `public_allowed=False` for a file in which one table names a key in two cases, at any depth, and keeps the compiled rules in use. This is the result of a file with `extend.path` (#11902). It is not important which of the two values the gate keeps. The cache holds the mark with the rules, so a second read gives the same result.

### D3: The private cache and the call sites stay as they are

`_PRIVATE_RULES_CACHE` is keyed by path, mtime and size of the private file (`src/devops_cli/roadmap/brain_gate.py:225-237`) and its content changes the key, so the cache needs no change. The second value of `load_private_rules` keeps its meaning, so `src/devops_cli/roadmap/brain_memory_push.py:230`, `src/devops_cli/roadmap/brain_status.py:80` and `src/devops_cli/roadmap/brain_evidence.py:305` stay unchanged.

## Rejected alternatives

- **A case-insensitive getter at each of the nine lookups.** `grep -n '\.get(' src/devops_cli/roadmap/brain_gate.py` shows nine lookups of the parsed table (`:138, :139, :140, :143, :145, :152, :163, :166, :175`). Each site must call the getter, and a key that a later change adds can still read one case only. It also needs a mapping wrapper for the nested `[[rules]]` and `[[rules.allowlists]]` entries.
- **Treat a file with a key outside lower case as `public_allowed=False`.** The packaged rule file already holds `useDefault` (`.gitleaks.toml:4`) and `secretGroup` (`.gitleaks.toml:19`), and `load_gitleaks_rules` compiles it through the same functions (`src/devops_cli/roadmap/brain_gate.py:196-201`). A private file in the same usual case would lose its rules and block public promotion, and the issue asks for the same rules as the hook where the gate can have them.
- **A key lower-cased only in `_has_extend_path` and in the `regex` and `id` lookups of the issue's four files.** `load_private_rules` reads the same table with `_compile_gitleaks_data` and `_has_extend_path` (`src/devops_cli/roadmap/brain_gate.py:232-235`); a per-lookup fix leaves the other five lookups (`allowlists`, `regexes`, `path`, `rules`, `secretGroup`) case-sensitive.

## Risks / Trade-offs

- A rule file that names a key in two cases loses one value in the gate, and it can be the value that the hook uses. The file then gives `public_allowed=False` (D2), so no text leaves the workstation.
- The pass copies the parsed table. A gitleaks TOML file is a few hundred entries at most, and the gate already parses it once per file version (D3).
- A key that gitleaks reads and the gate does not, such as `regexTarget` (`src/devops_cli/roadmap/brain_gate.py:135-155`), stays unread in any case. That is the existing scope of the gate and no part of this change.

## Open Questions

None.
