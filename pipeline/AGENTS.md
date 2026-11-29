# Pipeline

The BUILD-stage data pipeline implements dated collection, price screening, immutable archive revisions and v1 static publication. The exploration scripts and [Understand](../docs/01-understand.md) are the reference for the saved source findings.

Keep raw captures immutable in the production archive. Promote only complete dated revisions. Track attempt health independently of last good data. Verify cleaning and alert eligibility with frozen fixtures and no live network.

## Commands from the repo root

- `python3 -m pipeline run --date 2026-11-29 --offline data/snapshots/2026-11-29.json` replays the known complete capture.
- `python3 -m pipeline run` collects today's IST arrival date using `DATA_GOV_IN_API_KEY`.
- `python3 -m unittest discover -s pipeline/tests` runs the offline pipeline tests, including the Sunday golden.

See [pipeline operations](README.md) for output paths and replay options.
