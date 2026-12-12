Today and Welcome now show the local backdrop at every width. Today uses the selected district’s state and waits for the comparison to paint. Welcome uses the saved or default state and waits for its sample to paint. I left onboarding out to keep state selection lightweight.

The band layers a scaled regional photo, state line art, and scrim-backed text above the elevated price card. Photos fade in after decoding. Scroll moves the photo and line art by up to 15 px and 7 px, respectively. Fine pointers tilt the artwork by up to about 3°. Reduced motion disables the fade, parallax, and tilt. Save-Data, 2G, and missing or failed photos use line art alone.

### Photo sizes

All 36 compact JPEGs were derived locally with `sips-316`. Both sizes are inventoried for on-demand loading and covered by the bilingual credits and withdrawal checks.

| JPEG width | Min | Median | Max |
|---|---:|---:|---:|
| 640 px | 25,494 B | 30,880.5 B | 35,736 B |
| 1,280 px | 80,339 B | 103,150 B | 117,770 B |

### Gzipped entry sizes

| Asset | Baseline | Build | Change |
|---|---:|---:|---:|
| Pilot JS | 105,110 B | 105,183 B | +73 B |
| Pilot CSS | 7,732 B | 7,781 B | +49 B |
| National JS | 108,110 B | 108,231 B | +121 B |
| National CSS | 8,255 B | 8,304 B | +49 B |

Lint, typecheck, 442 web tests, both production builds, and the requested offline suites passed with their existing skips. The largest national cold comparison projects to **143,312 B across 13 foreground requests**, including six data requests. The Chrome waterfall and zero layout shift during backdrop loading still need measurement.

For screenshots, check both languages and themes at **320, 430, and 1440 px**. Look for recognizable Ujjain framing, readable wrapping credits and focus rings, and the price card holding its position as the photo appears.