# MP-46 national picker browser evidence

Headless Chromium 159.0.8154.6, using the production national build and only local v2 fixtures. The compact fixture's comparison and gross rows were used as-is. A test-only catalogue overlay supplied the 36 states and UTs from the checked-in registry and empty indices for unrepresented states. A separate run expanded the MP index to 250 crops. The browser clock was fixed to 6 December 2026, 15:30 IST.

Each directory shows one language, theme and CSS viewport width. The eight directories cover English and Hindi, light and dark, and 320 and 430 px.

| Image | What it shows |
| --- | --- |
| `01-language.png` | First open with Hindi and English. The heading changes after the language selection. |
| `02-state.png` | Dated availability, state search, optional location and reported-prices entry. |
| `03-district.png` | Manual district choice within Madhya Pradesh. |
| `04-crop.png` | Crop search, category selection and local availability ahead of popular crops. |
| `04b-loading.png` | The quote-shard loading state, in two representative runs. |
| `05-comparison.png` | Ujjain soybean with the exact lot, load, dated feed status and unavailable gain against the closest covered mandi. |
| `06-reported-state.png` | State selection for gross prices. |
| `07-reported-crop.png` | Gross-only crop selection without a district. |
| `08-reported-prices.png` | Full page with the gross, retail and unverified market labels and dated quotes. |
| `09-data-health.png` | Dated source coverage and feed checks. |
| `10-no-reports.png` | Selectable Lakshadweep with dated coverage and the change-state action. |
| `11-confirm-district.png` | The reviewed polygon result offered for confirmation. The fixture polygon is synthetic. |
| `12-nearby-districts.png` | Anchor-based suggestions offered for selection with access to the full list. |

Sizes use gzip level 6 for text and encoded bytes for font and image files. The matrix used 4× CPU throttling, delayed data responses and reduced motion. The 250-crop comparison additionally used a 400 kbps/400 ms browser throttle. Service-worker installation traffic was excluded from the foreground measurements. Its built shell inventory was checked separately for data paths.

| First comparison | Foreground requests | Data requests | Data gzip bytes | Total bytes | CLS |
| --- | ---: | ---: | ---: | ---: | ---: |
| Compact fixture, English | 19 | 6 | 3,469 | 139,569 | 0.000 |
| Compact fixture, Hindi | 19 | 6 | 3,469 | 146,550 | 0.000 |
| Synthetic 250 crops, English | 19 | 6 | 6,471 | 142,571 | 0.016 |
| Synthetic 250 crops, Hindi | 19 | 6 | 6,471 | 149,552 | 0.010 |

The saved selection revalidated with only the pointer and stable health request. The 250-crop comparison painted within 1 second of crop selection in both runs. The national service-worker manifest listed 53 shell files, 277,473 encoded bytes, with no price or geography files. The worker script added 5,385 gzip bytes.

With the switch off, all four sampled pilot Today PNGs matched the earlier pilot build byte for byte. Blocking the receipt chunk for 900 ms in the old shell reproduced a shift in the trip row and rankings. The national route shows the cost disclosure in the initial layout and loads history after a deliberate action.
