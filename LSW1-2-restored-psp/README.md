# LSW2 base mod data (1.0.0-rc.1)

This folder is what is left of the first repository of the project, merged here with its history. It holds the
released LSW2 base mod (Bounty Hunter missions, network fixes) in the form the full build needs:

| Path | What |
|---|---|
| `installer/data/main.js` | The base mod as deltas against the player's own files (EBOOT, PARAM.SFO, three Cantina files). No game data: checked by `tools/audit_data.py`. |
| `tools/delta.py` | The delta format (make / apply). |
| `tools/ttdat.py` | Archive tool used by stage `base` and the HD stage of `tools/full_build.py`. |
| `tools/audit_data.py` | Checks that a data file stores no game bytes. |
| `docs/` | Build, porting and network notes of the base mod. |

`tools/full_build.py` (stage `base`) reads these to rebuild the base mod from the player's LSW2 PSP disc.

Removed after the merge because the main project has newer copies or replaced them (all still in the git history):
the source of the base mod (`src/`, now `work/bh_src`, `work/net_src`, `tools/rt`, `work/hubmod`), the duplicate
build tools, the old `build.py` pipeline and the browser installer with its tests (replaced by the Windows Setup).
