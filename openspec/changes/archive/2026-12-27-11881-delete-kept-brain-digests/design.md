# Design

## Context

The state folder of the brain client holds one folder for each checkout, with the files of the session hooks, and one `digest-<hash>.json` for each different call of `devops brain digest`. Each pull makes such calls too. #9697 deletes the folders: all when the user names no URL, and else the ones that no pull renewed for 7 days.

## Decisions

### D1. One rule for the folders and the kept digests

`_all_digests` in `brain_pull.py` lists both, and the two rules of #9697 use this list. The refined issue proposed a helper in `brain_remote.py`. That was before #9697 had a cleanup, and a second one could differ from it.

### D2. The time of the file is its age

The client replaces the whole file at each answer. A link counts with the time of its target, because the client writes through it. The cleanup deletes the link and never the target or a file in it, which are no files of the command. This holds for a link to a folder too, with each name. When a person made a link of the folder of a checkout, the text that a pull wrote through it stays in the target, and no hook finds it. A folder with such a name loses only the files that a pull writes, and goes when it is empty.

### D3. A start of the stdio server deletes the old ones itself

With a URL, a start leaves the work to the pull. But it starts no pull in a folder with no repository, or when the checkout names another URL. The work is one list of a small folder, so each start does it.

### D4. An outage does not stop the clock

The rule counts the days with no renewal, and not the days of an outage. A pull deletes the old files before it asks the endpoint. So after 7 days with no answer the kept digest goes, and the files of the hooks go with the failed pull. The same is true when nobody worked for 8 days and the endpoint is away for one minute at the first start. No pull can learn of a purge in that time, and the text can be private.

### D5. No lock between a digest call and the cleanup

`devops brain digest` can replace a file at the moment when a cleanup deletes the old one. The command still prints its answer, and only the copy for an outage is lost until the next call. A lock would make each read of a digest wait for a pull, which can take 50 seconds.

### D6. A digest that cannot be deleted keeps no other one

One foreign folder in the state folder must not keep the private text of all others. So the cleanup goes on with the next one. With no URL it then raises the first failure, because private text is left. With a URL the pull is the work, so a failure of the cleanup does not stop it.

## Rejected alternatives

- **Delete the file with the purge of the entry.** The purge runs on the cluster and reaches no workstation.
- **Refuse an old digest at its read.** The text would stay on the disk.
