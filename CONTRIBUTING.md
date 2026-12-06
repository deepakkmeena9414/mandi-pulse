# Contributing to Mandi Pulse

Use a supported Node.js version from [the web setup guide](web/AGENTS.md) and Python 3.12. Run these commands from the repository root. The tests use saved or synthetic offline fixtures and require no API key.

```sh
npm ci --prefix web
python3 -m unittest discover -s pipeline/tests
python3 -m unittest discover -s scripts/ci
npm --prefix web run lint
npm --prefix web run typecheck
npm --prefix web test
npm --prefix web run build
```

## Data rules

1. Archive original rows and preserve exact labels and price precision. Keep coverage, vehicles and geography in configuration.
2. Parse day-first dates strictly and compare arrival dates in Asia/Kolkata. Attach quote and capture dates to estimates.
3. Remove exact duplicates and quarantine conflicts, impossible ranges, negative prices and modal prices below ₹100/q.
4. Keep missing data missing. Avoid inferred unit conversions and fuzzy market merges.
5. Publish only complete captures. Keep the last good release on failure and show the gap.

Keep secrets, personal data, raw GPS and unredacted logs out of issues and commits. Report vulnerabilities through [the security policy](SECURITY.md). Every pull request must pass CI before merging.
