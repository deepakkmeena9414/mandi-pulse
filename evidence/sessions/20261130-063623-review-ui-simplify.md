All 130 web tests, lint, type checking, and the production build passed. The patch still obscures example costs on the default comparison, and a failed picker download can blank the app, as reproduced in Chromium.

Full review comments:

- [P1] Label illustrative costs beside the displayed gain — ~/Desktop/mandi-pulse-worktrees/simplify/web/src/components/Today.tsx:370-372
  On the default Hoshiarpur radish comparison, the hero shows `+₹9,200` under `Estimate`, but the freight rate and fees are example inputs, not verified local costs. `Example distance` only qualifies the distance and disappears if the farmer overrides it; the remaining caveat is buried in the footer sheet. Keep the simplified layout by labeling the gain itself as an example whenever it uses illustrative costs, as required by [web/AGENTS.md:26](web/AGENTS.md#L26).

- [P2] Keep the comparison usable when a lazy chunk fails — ~/Desktop/mandi-pulse-worktrees/simplify/web/src/App.tsx:349-351
  In a production build without a warmed service worker, blocking only the new `Onboarding` chunk and tapping the district chip clears the entire React root. The picker used to be bundled with the entry, and the new `Suspense` fallback handles pending downloads but not rejected ones. Give the newly lazy picker and voice overlay an error fallback that lets users return to their saved comparison, preserving the offline behavior in [web/AGENTS.md:26](web/AGENTS.md#L26).

- [P2] Preserve per-quintal gains and freight in mandi detail — ~/Desktop/mandi-pulse-worktrees/simplify/web/src/components/Today.tsx:218-224
  Removing the row breakdowns and receipt notes leaves no signed gain per quintal anywhere, and the receipt shows freight per quintal only for the leading mandi. In the plan’s radish fixture, opening the farther mandi should still let a farmer verify the ₹420/q gain and ₹120/q freight without deriving them from trip totals. Move those computed values into the detail breakdown so the list stays compact without losing the [Today comparison fields](docs/02-plan.md#L36).

- [P2] Keep manual install instructions available in Settings — ~/Desktop/mandi-pulse-worktrees/simplify/web/src/App.tsx:320-326
  Safari on iOS does not fire `beforeinstallprompt`, so after the footer removal an iPhone user never sees any guidance for installing the app before going offline. The same gap affects users who dismiss the banner and later want to install. Keep the one-time banner, but move the existing manual instructions to Settings as required by the [install contract](docs/02-plan.md#L41).

- [P2] Distinguish nationwide source counts from published coverage — ~/Desktop/mandi-pulse-worktrees/simplify/web/src/components/Health.tsx:76-79
  The 29 November Data summary shows `609 mandis` without qualification, but that counts raw nationwide source records across 21 state and territory labels; the release actually publishes quotes for 237 distinct mandis in three states. An extension worker could reasonably read the summary as app coverage. Label the figure as the nationwide source count or show a deduplicated published total, preserving the distinction in the [public health contract](docs/02-plan.md#L40).

- [P3] Distinguish zero extra proceeds from missing alert inputs — ~/Desktop/mandi-pulse-worktrees/simplify/web/src/components/Alerts.tsx:31-34
  With the fresh 29 November radish fixture, a confirmed lot, a 1 q load and ₹20/vehicle-km, Today computes ₹0 extra because Tanda Urmur wins. Alerts instead says there is not enough information to work out the gain. Pass the comparison outcome separately from the positive-gain preview so the screen can explain that no alternative pays more, as opposed to quotes or costs being missing, per the [Alerts contract](docs/02-plan.md#L39).
