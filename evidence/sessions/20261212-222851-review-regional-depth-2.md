# Codex review · regional depth round 2

`codex review --base 56e0110` · gpt-6.2-sol · high · 12 Dec 2026 · feat/regional-depth at e08de66

An expired archive can block routine deployments and a valid rollback after a photo withdrawal. The Python CI suite and targeted web tests passed, but offline probes reproduced the archive and Welcome fallback failures; Chrome could not launch for the waterfall check.

Full review comments:

- [P1] Stop revalidating expired archives after a withdrawal is recorded — scripts/ci/releases.py:923-929
  Once a photo withdrawal is recorded, every Pages deployment re-downloads and validates every historical pair, including pairs outside the retention window. In an offline `BridgeTests` replay, truncating one expired ZIP after the withdrawal had already been recorded blocked both a fresh deployment and rollback to a different, intact pair. Persist the verified companion mappings so routine deployments and rollbacks do not depend on reopening already verified, unrelated archives. See the [rollback regression rule](AGENTS.md#L51-L52).

- [P2] Record optional request start times before response headers arrive — web/scripts/measure-national-shell.mjs:268-276
  In the manual cold audit, the new Welcome `networkidle` wait satisfies that load state for the same document, so the later wait does not wait for Today’s requests. If a JPEG starts after comparison paint but its response headers are delayed, Playwright still reports `request.timing().startTime` as `0`; the audit then rejects the correctly deferred request as premature. Capture the timestamp when the request starts so the [mobile budget check required by the web plan](web/AGENTS.md#L3) does not depend on response speed.

- [P3] Keep the Welcome place name when the optional chunk fails — web/src/components/Welcome.tsx:35-37
  If the regional manifest is cached but the lazy `RegionArt` chunk is unavailable offline, the manifest hit removes the built-in label and the lazy error boundary renders nothing. An offline render with a cached manifest and a rejected chunk import reproduced the disappearance of “Vedh Shala, Ujjain.” Keep the built-in label until the regional component renders a replacement, as required by the [offline and error-state rule](AGENTS.md#L45).

