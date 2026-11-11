# pipeline/

The expensive runs -- each a script that writes into a store under `TCAT_STORE` and prints what it minted, so a notebook can read results in minutes instead of re-fitting for hours. Keep each run's provenance in the store, never in a pickle beside it.

`rig/synthetic-rig.json` is the rig table every design in this campaign runs inside: the limits of the instrument, as a file `tcat-design` reads with `--bounds` and hashes by content. Its numbers are invented, like the data. A real campaign writes its own rig's limits in the same form (the structure is in the `tcat-design` README, "The rig table").
