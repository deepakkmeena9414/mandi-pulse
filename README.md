# Mandi Pulse

Mandi Pulse helps a farmer compare estimated proceeds from selling the same lot at nearby mandis, or agricultural markets. On Sunday 29 November 2026, five mandis in Seoni district, Madhya Pradesh, reported modal prices for Local maize of FAQ grade ranging from ₹2,200 to ₹2,621 per quintal in the [snapshot](data/snapshots/2026-11-29.json). The ₹421 gap is ₹8,420 for a 20-quintal load before freight and fees. The higher price is not always the better sale once the trip is paid for.

[Open Mandi Pulse](https://deepakkmeena9414.github.io/mandi-pulse/)

<table><tr>
<td><img src="docs/screenshots/home-en.png" width="250" alt="English comparison screen showing wheat prices and estimated proceeds at nearby mandis"><br>English comparison. On Sunday 6 December 2026, the leading Ujjain wheat quote was six days old; the app labels an older quote instead of hiding its age.</td>
<td><img src="docs/screenshots/home-hi-dark.png" width="250" alt="Hindi comparison screen in dark theme showing nearby mandi prices"><br>Hindi and dark theme, captured on 6 December 2026.</td>
<td><img src="docs/screenshots/map-en.png" width="250" alt="Map screen showing nearby mandis around the district centre"><br>Map view, captured on 6 December 2026.</td>
</tr></table>

## What a farmer gets

Compare the same crop, variety and grade after estimated freight and mandi fees.
See the quote date and the load and distance used in the estimate.
Read the app in Hindi or English.
A saved comparison can work offline after the first visit and download.
There is no account or analytics tracking.

## What is live today and what is being built

The live pilot covers Madhya Pradesh, Uttar Pradesh and Punjab.
Its registry has 15 crops, 125 districts and 268 markets; these are registered coverage counts, not a promise that every market has a current quote.
A market is counted by its state, district and market identity.
See the [pilot plan](docs/02-plan.md) and [coverage audit](docs/03-nationwide-plan.md#audit).

The nationwide launch is being built. Package status as of 6 December 2026:

| Package | Work | Status |
|---|---|---|
| MP-34 | Two-feed transport | Merged |
| MP-35 | Source-aware receipts | Merged |
| MP-36 | Daily merge and replay | In progress |
| MP-37 | IST dispatcher | Merged |
| MP-38 | Stable registry schema | Merged |
| MP-39 | Reviewed commodity roster | Merged |
| MP-40 | Resumable geography import | Merged |
| MP-41 | National place registry | In progress |
| MP-42 | Sparse comparison publisher | Planned |
| MP-43 | Packed exact-lot history | In progress |
| MP-44 | Versioned release bridge | Planned |
| MP-45 | Validated v2 loading | Merged |
| MP-46 | National picker and dated views | In progress |
| MP-47 | Two-feed slot runner | Planned |
| MP-48 | National health and runbook | Planned |
| MP-49 | Offline release gates | Planned |
| MP-50 | Release candidate cutover and recovery review | Planned |

Merged packages do not mean the nationwide service has launched.
The [nationwide plan](docs/03-nationwide-plan.md#work-packages) describes dependencies and release gates.

## How it works

```mermaid
flowchart LR
  D[Daily official feed] --> P[Mumbai proxy]
  H[Historical official feed] -. planned national capture .-> P
  P --> C[Capture mandi data workflow]
  C --> S[Pipeline screening]
  S --> R[GitHub Release archive]
  R --> B[Static data bundle and Pages]
  B --> A[Installed app]
```

The current pilot captures the daily feed; historical-feed transport is merged, but the national two-feed slot runner is planned.
The Mumbai proxy passes authorised requests from [capture.yml](.github/workflows/capture.yml) to the official source.
The [pipeline](pipeline/README.md) keeps original rows and screens unsuitable or conflicting quotes.
Complete captures and bundles are restored through the Release archive; a failed capture keeps the last good data visible with its date.
[deploy.yml](.github/workflows/deploy.yml) builds the static site, and [freshness-watchdog.yml](.github/workflows/freshness-watchdog.yml) checks freshness.
The app calculates on the device using the selected load, freight, fee and distance; its modal price is the price reported as most common, not a guaranteed bid.
A quintal is 100 kg, and an APMC is an Agricultural Produce Market Committee.

## What it refuses to do

- Guess a price unit from the size of a price.
- Present a price without its date.
- Present an example fee as a verified charge. An unverified fee stays unknown in published data; the estimate uses a visibly labelled 0% example until the farmer enters the real fee.
- Present an estimated distance as a measured road distance.
- Send device location to the service; location is used on the device to choose a district.
- Silently update the app while an edit is open.

See the [distance decision](docs/adr/0003-distances.md), [fee decision](docs/adr/0008-mandi-fees.md), [registry decision](docs/adr/0011-nationwide-registry-and-bundle.md) and [About screen](web/src/components/About.tsx).

## Built with Codex

[Codex Evidence Pack](evidence/EVIDENCE_PACK.md)

| Stage | Work and evidence |
|---|---|
| Understand | Probed and profiled the source; [findings](docs/01-understand.md). |
| Plan | Set comparison and release contracts; [plan](docs/02-plan.md). |
| Build | Implemented capture and app features; [build evidence](EVIDENCE.md). |
| Test | Offline suites in [pipeline/tests](pipeline/tests/), [scripts/ci](scripts/ci/), [scripts/geo/tests](scripts/geo/tests/) and the [web Vitest suite](web/); [CI](.github/workflows/ci.yml) runs them on every pull request. Tests were written during Build and Review runs; [evidence](EVIDENCE.md) has no standalone Test run. |
| Review | Independent review and fix passes are recorded; [review example](evidence/sessions/20261206-155801-review-trust.md) among 22 review records. |
| Document | This page and licence; [stage evidence](EVIDENCE.md). |
| Ship | The [pilot site](https://deepakkmeena9414.github.io/mandi-pulse/) is live; [deployment](.github/workflows/deploy.yml) and [capture](.github/workflows/capture.yml) restore from the [Release archive](https://github.com/deepakkmeena9414/mandi-pulse/releases/tag/data-archive-2026-12). |
| Automate | Built capture and freshness workflows; [capture workflow](.github/workflows/capture.yml). |

The repository's [model and effort policy](AGENTS.md) is:

| Work | Model | Effort |
|---|---|---|
| Architecture, ambiguous data decisions, tricky bugs | gpt-6.2-astra | high |
| Feature implementation | gpt-6.2-sol | medium |
| Tests, refactors, boilerplate | gpt-6-luna | medium |
| Docs, copy, translation | gpt-6.1-terra | low |
| Reviews | gpt-6.2-sol | high |

On 6 December 2026, [the ledger](evidence/ledger.csv) has 65 rows: 57 gpt-6.2-sol, 6 gpt-6.2-astra and 2 gpt-6.1-terra runs; 30 high, 28 medium and 7 low effort runs.
The change routine is build, independent review, fix pass and human verification; see [contributing](CONTRIBUTING.md) and [evidence](EVIDENCE.md).

## Run it yourself

The [CI workflow](.github/workflows/ci.yml) uses Python 3.12 and Node 24.
From the repository root, run the offline Python and workflow checks:

```sh
python3 -m unittest discover -s pipeline/tests
python3 -m unittest discover -s scripts/ci
python3 -m unittest discover -s scripts/geo/tests
ruby scripts/ci/check_capture_workflow.rb
```

For the web app, stage the recorded price data before building or starting the app. This needs no API key.

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m pipeline run --date 2026-11-29 \
  --offline data/snapshots/2026-11-29.json \
  --archive-dir /tmp/mandi-pulse-track-d-archive --output-dir web/public
```

Install the locked dependencies, then run the checks and build:

```sh
npm --prefix web ci
npm --prefix web run lint
npm --prefix web run typecheck
npm --prefix web test
npm --prefix web run build
```

Start the development server separately:

```sh
npm --prefix web run dev
```

See [web instructions](web/AGENTS.md) for staging local price data and [pipeline instructions](pipeline/README.md) for offline replay.
The checks use fixtures; production capture needs credentials and is a separate operation.

## Repository map

- [.codex](.codex/) — configured agent roles.
- [.github](.github/) — workflows and issue templates.
- [config](config/) — coverage, registry, geography and trip inputs.
- [data](data/) — fixtures, samples, snapshots and geography evidence.
- [docs](docs/) — findings, plans, decisions, design and operations.
- [evidence](evidence/) — session records and run ledger.
- [infra](infra/) — capture proxy and dispatcher infrastructure.
- [pipeline](pipeline/) — collection, screening, archive and publication.
- [scripts](scripts/) — exploration, geography and release tools.
- [web](web/) — the installable browser app and its tests.

## Data, sources and licences

The official daily resource is [Current Daily Price of Various Commodities from Various Markets (Mandi)](https://www.data.gov.in/resource/current-daily-price-various-commodities-various-markets-mandi).
The [historical resource](https://api.data.gov.in/resource/35985678-0d79-46b4-9ed6-6f13308a1d24) is identified in the [two-feed decision](docs/adr/0010-two-feed-capture-and-schedule.md).
The app links the [Government Open Data Licence](https://www.data.gov.in/Godl); source data retains its own licence and provenance.

Geography includes © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), under the Open Database License, and [Wikidata](https://www.wikidata.org/wiki/Wikidata:Licensing) structured data under CC0.
See the [geography guide](scripts/geo/README.md) for provenance and derivative database terms.
Anek Devanagari and Noto Sans Devanagari use the SIL Open Font License; their texts are in [web/public/font-licenses](web/public/font-licenses/).
Code is available under the [MIT licence](LICENSE). Data keeps its own licences.

## Safety and privacy

Prices are reported observations, not offers to buy the farmer's lot.
Confirm the lot, current price, actual charges and market acceptance before travelling.
Distances and example costs can be estimates; field verification governs trip advice.
Settings and saved data stay on the device; the About screen offers a local data reset.
The browser's speech service may process audio if voice is used; hosting providers receive ordinary network requests.
For reporting a security issue, see [SECURITY.md](SECURITY.md).

## Limits

- The nationwide release and its cutover, rollback and mobile release gates remain to be completed.
- The pilot has no field-validated routes or alert eligibility; notification delivery is not active.
- Market acceptance, actual sale prices, route costs and farmer responses need field verification.
- Some fees and market locations are unknown; an unknown fee uses a labelled 0% example until the farmer enters the actual fee.
- District boundaries are not yet supplied for the pilot map, and some locations use approximate anchors.
- The nationwide geography settlement match rate and live import timing remain unverified.
- Automated mobile end-to-end and performance gates are pending.

See the [pipeline notes](pipeline/README.md), [geography guide](scripts/geo/README.md) and [launch gates](docs/03-nationwide-plan.md#launch-checklist).

## Credits

Built for the GeeksforGeeks and OpenAI “Build with Codex” challenge.
