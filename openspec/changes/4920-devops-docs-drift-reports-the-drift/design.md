# Design

## Decisions

- **Put the rules in new modules `drift*.py` of `src/devops_cli/docs/`, with one registry that maps a rule name to a function.**: The registry gives the option --rule its filter and the JSON writer its one schema. Each module stays small and fits one step.
- **Read lychee JSON from a file that --lychee-json names and never start lychee.**: lychee is not in the runner tool list, and a command that needs no new program works in the runner and offline.
- **Make --offline skip the duplicated-rule rule and the paced REST fallback, and print a message that names each skipped rule.**: Both rules need a network. The issue sets a 60 s limit for --offline and --dry-run sends 0 requests.
- **Compute the similarity of chunks from the stored Qdrant vectors with cosine similarity in Python.**: The stored vectors need no embedder, so the rule makes 0 model calls, as ADR 0005 asks for findings from tools and not models.
- **Count a superseded ADR and report no stale-reference finding for it. For an ADR in force, propose a superseding ADR or a status change and never an edit of its text.**: An ADR is a record, and a later ADR supersedes it.
- **Compare a copied constant after unit conversion, with a table of units (for example seconds, minutes, hours) and numeric equality, so 60 equals 60.0 seconds.**: The issue asks for conversion, and a text compare would give false positives.
- **Add the setting docs.kb_review_max_age_days with default 180 as a new nested docs config of the settings model, and regenerate docs/CONFIGURATION.md with the docs generator.**: Each area of the settings model has a nested config, the default lives in the defaults module, and the generator writes the configuration document from the settings.

## Rejected alternatives

- **Write a custom external URL checker.**: `src/devops_cli/roadmap/steps/pages_health.py:def _extract_lychee_404_urls` already reads lychee JSON, and the alternatives check in the issue gives the verdict `partly` for lycheeverse/lychee.
- **Use a model to judge duplicated rules.**: The issue asks for 0 model calls, and ADR 0005 (`docs/adr/0005-review-findings-come-from-tools-not-models.md`) says findings come from tools and checked facts.
- **Call REST for every closed-item check on every run.**: `src/devops_cli/roadmap/stores/listing_snapshot.py:class FileSnapshotStore` keeps the state of each issue on disk, so the snapshot sends 0 requests.
- **Embed the chunks again for the duplicated rule.**: `src/devops_cli/ai/rag/qdrant.py:class QdrantProtocol` has `scroll_points` with `with_vectors`, so the stored vectors are enough and the embedder is not needed.
- **Edit the text of an ADR in force to remove its drift.**: The issue asks for a superseding ADR or a status change, and `src/devops_cli/docs/stale_issue.py:def _adr_paths_in_force` treats an ADR in force as a record.
- **Edit docs/CONFIGURATION.md by hand for the new setting.**: `src/devops_cli/docs/generator.py:67:`"CONFIGURATION.md": "src/devops_cli/config/settings.py",`` shows the document is generated from the settings, so a hand edit fails the docs check.
