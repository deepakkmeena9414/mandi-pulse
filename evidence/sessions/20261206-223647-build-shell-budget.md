The national build meets the 145,000-byte target in both languages. The largest comparison, Farrukhabad common paddy, uses **141,165 bytes in English** and **143,367 bytes in Hindi**, leaving **6,633 bytes** of Hindi headroom against the 150,000-byte release gate.

### Cold first comparison

| Journey | English before | English after | Hindi before | Hindi after |
| --- | ---: | ---: | ---: | ---: |
| Ujjain soybean | 143,428 | 138,840 | 152,517 | 141,042 |
| Farrukhabad common paddy | 145,753 | 141,165 | 154,842 | 143,367 |

Both builds were measured against the same frozen audit replay. The reproduced baseline is slightly higher than the figures in the brief. Foreground requests fell from 18 to 13 in English and 12 in Hindi, including six data requests in each case.

### Foreground chunks and assets after the change

| Asset | English bytes | Hindi bytes |
| --- | ---: | ---: |
| Main JavaScript | 104,583 | 104,583 |
| English comparison copy | 2,790 | 0 |
| Hindi comparison copy | 0 | 3,708 |
| Stylesheet | 8,050 | 8,050 |
| Active fonts | 7,432 | 8,716 |
| HTML and favicon | 2,029 | 2,029 |
| **Total before data** | **124,884** | **127,086** |

The national shell loads the selected language’s comparison copy after the bilingual welcome and defers secondary screens and their copy. The installer precaches both languages and the deferred screens. The full per-module breakdown and repeatable measurement commands are in the [build report](web/evidence/national-shell-budget/README.md). The session is recorded in [EVIDENCE.md](EVIDENCE.md).

### Default pilot build

| Size | Before | After |
| --- | ---: | ---: |
| Raw distribution | 653,959 | 650,832 |
| Encoded distribution | 290,240 | 288,268 |

### Checks

- Web lint, typecheck, 338 tests, and both production builds passed.
- The real rolling Hindi gate passed with `V2_HINDI_COLD_SHELL_BYTES=127086`. The full pipeline suite had 313 passes and one optional skip for the missing 29 November daily receipt. CI, CloudFormation lint, geography, font, and workflow checks passed.
- All 16 throttled Chromium cases passed across both languages, both themes, and 320/430 px. The slowest comparison appeared 1.80 seconds after crop selection.
- Installed Chromium checks passed for offline reload, offline language switching, quote retry, keyboard focus and restoration, and the measured 48 px targets. Physical handset and TalkBack checks remain pending.