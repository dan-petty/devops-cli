# Design

## Decisions

- **Retire the command, keep no model sync.** The live key comes from the generator, and the generator holds the model list. A sync in devops-cli would be a second owner of the same key.
- **Remove the credential.** No setting, row or command reads `roadmap_service.llm_key` after the removal. A keyring entry that stays has no reader.
- **Delete the old gateway key after the merge.** The delete uses the alias `roadmap-service`, so no step reads the old key value. A read of the live key first confirms that it has no alias.

## Rejected alternatives

- **Rework the command into a model sync of the live key.** It would read the live key from the cluster and change it with `POST /key/update`. The owner chose the retirement, and homelab would then not be the only owner of the key.
- **Make devops-cli the source again.** It needs a removal of the ExternalSecrets in homelab. It also adds back a manual mint step that dan-petty/homelab#1277 replaced.
