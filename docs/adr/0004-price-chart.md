# ADR 0004 · Lazy-load uPlot on mandi detail

**Proposed · 29 Nov 2026**

**Context.** Thirty daily observations fit in a small table. Farmers also need to see the difference between a wide reported range and a run of missing days.

**Decision.** Load uPlot on the detail route only. Draw the modal over a min–max band, with breaks at missing dates. Include a dated HTML table, legend with units and a short text summary from the same observations. Render a single point for a one-day series. Display the seven-day outlook separately with coverage and as-of date. [uPlot project](https://github.com/leeoniya/uPlot)

**Alternatives.** A full dashboard chart suite provides unused chart types. Hand-drawn SVG can handle 30 points but requires custom touch, resize and axis behaviours.

**Consequence and revisit.** Canvas needs a separate accessible reading path. Verify the table with TalkBack, chart and legend in both themes, and deferred transfer on slow 3G. Revisit a small SVG if detail misses the performance budget.
