# Design

## Decisions

### No version field at all

The scan has no source for the version of a model, so `AIBOMComponent` has no `version` field, and `generate_aibom` writes no `version` key. A field that is always empty would ask the next reader which file fills it. A later change that reads a version from a file adds the field with that source.

## Rejected alternatives

- **Keep `version: str | None = None` and write the key only when it is set.** No call sets it: `extract_aibom_components` is the only place under `src/` that makes an `AIBOMComponent`. The branch would have no input that reaches it.
- **Use the tag of the `FROM` line of a `Modelfile` as the version.** The tag of `mistral:7b` is a size, `_parse_modelfile_params` reads the parameter count from it, and the name of the component holds it already.
- **Read the version from `model_card.json`.** The scan parses no field of that file. The issue asks to leave out an unknown version, and a new parser is another item.
