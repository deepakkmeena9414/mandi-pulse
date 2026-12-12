# Codex review · national refresh hardening · round 2

`codex review` · gpt-6.2-sol · high · base origin/main · head 0370434

Maintainer note: the real Chrome gate independently failed on the P1 (8 data requests; `latest.json` and `health.json` fetched twice on a cold manual visit).

All 444 existing web tests passed, but additional offline checks reproduced six regressions. The cold manual flow exceeds the first-comparison request gate, and refresh failures can leave farmers with stale choices or status presented as current.

Full review comments:
- [P1] Keep the first comparison within six data requests — ~/Desktop/mandi-pulse-worktrees/natrefresh/web/src/lib/v2-comparison.ts:399-402
  On a cold manual visit, choosing Madhya Pradesh → Ujjain → Soybean makes eight foreground data requests: `confirm()` fetches `latest.json` and stable `health.json` again before requesting the quote shard. Even the zero-quote test now expects seven requests. This exceeds ADR 0011’s six-request release gate and adds a network round trip after the farmer chooses a crop. Reuse the staged live check for the cold picker, while retaining revalidation for saved data and selections made during reconnect ([AGENTS.md:45](AGENTS.md#L45)).
- [P2] Refresh crop choices when reconnect rejects a removed crop — ~/Desktop/mandi-pulse-worktrees/natrefresh/web/src/components/NationalFlow.tsx:204-210
  In the reconnect fixture, selecting Wheat before the delayed pointer resolves correctly rejects the choice, but the selection supersedes the background refresh and `keepSaved()` leaves the predecessor’s crop list on screen. Wheat is still offered, Buckwheat is missing, and Retry submits Wheat again. Keep the last-good comparison parked, but update the picker to the validated successor so the farmer can choose an available crop ([AGENTS.md:44](AGENTS.md#L44)).
- [P2] Label cached health when the stable status check fails — ~/Desktop/mandi-pulse-worktrees/natrefresh/web/src/components/NationalHealth.tsx:46-49
  If stable `health.json` returns 503 while `latest.json` and the release coverage shard remain readable, `refreshed` still exists but `refreshed.health` is null. Data Health then shows the previous slot’s “Complete” under “Last update” and hides Retry. Track whether the status itself was validated independently of coverage, label the fallback as saved, and leave a way to retry the live check ([AGENTS.md:44](AGENTS.md#L44)).
- [P2] Revalidate Reported prices when connectivity returns — ~/Desktop/mandi-pulse-worktrees/natrefresh/web/src/components/GrossPrices.tsx:71-79
  Open `#/reported` directly while online, disconnect, publish the successor that renames Madhya Pradesh, and reconnect without leaving the screen. The memoized entry makes the refresh condition false, so the directory returns to the predecessor without checking `latest.json` or labeling it as cached. Revalidate on reconnect and use the dated fallback only if the check fails ([AGENTS.md:44](AGENTS.md#L44)).
- [P3] Restore keyboard focus after a successful GPS retry — ~/Desktop/mandi-pulse-worktrees/natrefresh/web/src/components/NationalFlow.tsx:487-489
  When a refresh invalidates a focused GPS shortlist, focus correctly moves to “Use my current location.” If the farmer activates it and the successor Ujjain lookup succeeds, the retry button disappears while the step remains `suggestions`, so focus falls to the document body. Move focus to the shortlist heading or first suggestion when it replaces the focused retry control ([AGENTS.md:45](AGENTS.md#L45)).
- [P3] Restore keyboard focus after retrying crop exclusions — ~/Desktop/mandi-pulse-worktrees/natrefresh/web/src/components/NationalFlow.tsx:511-514
  If `health/mp.json` first returns 503 and then succeeds on Retry, the exclusions panel removes the focused Retry button and drops focus to the document body. Move focus to the exclusions search field or disclosure trigger when the successful response replaces the error controls ([AGENTS.md:45](AGENTS.md#L45)).
