National refreshes now swap one immutable displayed-release snapshot. Coverage dates, picker options, availability and comparison data advance together. Navigation, search, focus and open panels stay under the farmer’s control.

1. Selecting from a saved fallback revalidates `latest.json`. The saved warning stays visible until the live selection is confirmed.
2. Use my location opens a picker for the displayed release. If a refresh lands during lookup, the pending request resolves against the successor. A completed shortlist from the predecessor offers a fresh location check on the same screen.
3. A removed crop category resets to All categories and preserves the search text.
4. When a focused option or Show more disappears, focus returns to search.

The offline race harness delays `latest.json` and serves a successor that removes a crop, a category and enough options to eliminate Show more.

| Screen | Verified |
|---|---|
| Today | Capture and district advance while the route, trip editor and focus stay in place. |
| State picker | Hindi search and focus survive the refresh in dark mode. |
| Crop picker | Search and the open exclusions panel survive. Category and focus recover, and selection uses successor quotes. |
| District picker | Search and focus stay in place as district data advances. Location works afterward. |
| GPS prompt and lookup | Both resolve against successor geography. |
| Data Health | The old coverage count clears when the new capture appears. Route and focus stay in place. |
| Reported prices | The directory advances with search and focus intact. |
| Saved fallback | The saved warning persists through revalidation, then the successor quote opens. |

Lint, typecheck, all **434 web tests**, both production builds, all three CI Python suites and both release-gate cases passed.

| National entry | Gzip | Change from PR #48 |
|---|---:|---:|
| JavaScript | 108,410 B | +300 B |
| CSS | 8,255 B | 0 B |

Both assets are within the +600 B limit. The Fix row links to the [session evidence](evidence/sessions/20261208-041155-fix-national-refresh.md).