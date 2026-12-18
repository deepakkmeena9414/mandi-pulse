# Codex review · regional depth round 3

`codex review --base e08de66` · gpt-6.2-sol · high · 13 Dec 2026 · feat/regional-depth at 679cf41

The audit can miss pre-paint artwork transfers and time out on supported baseline builds. The Python CI suite and targeted web tests passed; the browser waterfall could not run because the sandbox blocked the local fixture server.

Full review comments:

- [P2] Use browser request-start timestamps for the paint gate — web/scripts/measure-national-shell.mjs:221-225
  On a busy audit runner, Playwright can deliver a request event after the comparison paints even though Chromium started the request before paint. For example, a JPEG started 3 ms before paint but reported to Node 4 ms after it passes the deferral check and is left out of the foreground byte count. Capture Chromium’s `Network.requestWillBeSent` timestamp instead of the Node listener’s receipt time so the [mobile budget check](web/AGENTS.md#L3) still catches early transfers without waiting for response headers.

- [P3] Keep the artwork audit compatible with baseline builds — web/scripts/measure-national-shell.mjs:268-273
  The documented `--build-dir --record` path now times out when measuring a pre-depth build such as `69fcfb0` with the Ujjain fixture. Its manifest contains Madhya Pradesh, so `hasRegion` is true, but its Today screen renders `.regional-line`, not `.place-line`. Wait for a request tied to the selected manifest entry rather than requiring the current build’s DOM, so operators can still [record a pre-change baseline](web/evidence/national-shell-budget/README.md#L209).

