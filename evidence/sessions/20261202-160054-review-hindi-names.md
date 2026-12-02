The existing offline suites, lint, typecheck, and production build pass. The patch still makes a preview-only alert look active, breaks an existing Hindi voice lookup, and causes the new registry test to reject correctly named markets from later captures.

Full review comments:

- [P2] Tell farmers that the alert switch does not send notifications — ~/Desktop/mandi-pulse-worktrees/names/web/src/components/Alerts.tsx:71-73
  On `#/alerts`, removing the delivery disclaimer leaves a switch labelled “Notify only when it pays,” even though it only saves a local preference. A farmer who enables it can reasonably expect a notification and stop checking prices. Keep the Telegram card removed, but say next to the switch in both languages that this is a preview and no notifications are sent, consistent with [the web contract](web/AGENTS.md#L3) and its [alert trust boundary](docs/02-plan.md#L50).

- [P2] Keep the previous Hindi name as a voice-search alias — ~/Desktop/mandi-pulse-worktrees/names/config/geo/names.json:402-402
  In Hoshiarpur, `matchTranscript` used to resolve `टांडा उड़मुड़` to Tanda Urmur, but it returns no market after this registry entry changes the display name to `उड़मुड़ टांडा`. The matcher only checks the current names and the English source label, so a farmer saying the previous name now falls back to the picker. Keep the new display name and retain the previous spelling as a configured search alias ([AGENTS.md:37](AGENTS.md#L37)).

- [P2] Let the Hindi coverage test accept names from later captures — ~/Desktop/mandi-pulse-worktrees/names/pipeline/tests/test_names.py:62-62
  `build_names.py` scans every dated snapshot, but this assertion requires its complete registry to equal the markets and districts published on November 29 and 30. Adding a December 1 fixture with one new market tuple and rebuilding the registry correctly adds a name, yet fails CI because neither earlier release contains that market. Keep the per-release subset checks and leave whole-registry verification to the offline rebuild test.

- [P3] Preserve distinct lot labels when formatting separators — ~/Desktop/mandi-pulse-worktrees/names/web/src/lib/display-labels.ts:9-11
  Splitting both source fields before deduplication makes `Yellow ·FAQ` / `FAQ` and `Yellow` / `FAQ` appear as identical options in `Today` even though `lotKey` selects different quotes. A farmer cannot tell which exact lot they are confirming. Format separators at render time and apply the `Soyabeen` cleanup without deduplicating arbitrary pieces of a variety or grade ([AGENTS.md:47](AGENTS.md#L47)).

- [P3] Skip malformed commodity values when rebuilding names — ~/Desktop/mandi-pulse-worktrees/names/scripts/geo/build_names.py:53-55
  A dated capture with valid market labels and `"commodity": []` can be published because `pipeline.screen` quarantines the malformed identity, but `build_names.py` aborts on the unhashable list before it can rebuild any names. Validate that the commodity is a nonblank string before looking it up, so the offline rebuild follows the publisher’s exact-label rule ([AGENTS.md:37](AGENTS.md#L37)).
