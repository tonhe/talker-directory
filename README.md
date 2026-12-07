# Talker directory

A daily, machine-readable directory of talkers: the text chat servers of the 1990s and later, many still running.

Once a day a GitHub Actions job pulls two sources, and rebuilds the directory when either has changed:

- moopet's [talker archive](https://github.com/moopet/talker-archive-svelte), the record of every known talker
- the [active talker feed](https://talkers.moopet.net/), which checks each known address and lists the ones that answered

The result is published on GitHub Pages and committed here, so every change has a diff.

This job sends no traffic to any talker. A host's status comes from the feed only.

## Files

| Path | What it holds |
|---|---|
| `index.json` | Every talker not merged into another, with its family and the hosts the feed saw up |
| `talkers/<id>.json` | One file per talker ever recorded: names, codebase, years, website and every known host |
| `notes/<id>.md` | The archive's notes, admins and coders for the talker, when it has any |
| `schema/` | JSON Schemas for `index.json` and the talker files |
| `data/ids.json` | The id registry |
| `data/merges.json` | Talkers merged into another, kept by hand |

`index.json` starts with `schemaVersion`, and the version goes up only when its shape changes in a way that breaks readers.

A host is `up` when the latest feed lists it, and `unknown` otherwise. Each host also keeps `lastUp`, the last time the feed saw it up, and `firstSeen`, the first build that recorded it.

## Ids

An id never changes and is never reused. A talker keeps its id through a rename or a move to a new host. A talker that leaves the archive keeps its file. When two records turn out to be one talker, `data/merges.json` points one id at the other: both files stay, the merged one gets `mergedInto`, and it leaves `index.json`.

## Privacy

Email addresses are removed from every field before anything is written. Admin and coder names stay, as the archive publishes them.

## Schedule

The job runs at 04:30 UTC, after the feed's daily check at 03:00 UTC. It can also be run by hand from the Actions tab. A run whose sources match the last copies writes nothing.

## Running it locally

Python 3, standard library only. The job uses 3.12.

```
python3 -m unittest discover -s tests
python3 scripts/build.py
```

`--talkers` and `--active` read the sources from files instead, `--out` writes somewhere else, and `--force` rebuilds when nothing changed.

## Credit and licence

The talker data comes from moopet's talker archive and the active talker feed, under the MIT licence. This code is MIT too. See [LICENSE](LICENSE).
