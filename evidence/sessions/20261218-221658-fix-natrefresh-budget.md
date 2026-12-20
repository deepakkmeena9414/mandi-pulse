Fixed the cold comparison budget on `fix/national-refresh`.

| Farrukhabad common paddy | Before | After | Saved |
|---|---:|---:|---:|
| Hindi | 145,826 B | **144,067 B** | 1,759 B |
| English | 143,610 B | **141,851 B** | 1,759 B |

The largest offline projection leaves **933 B of headroom** against the 145,000 B gate. Cold manual comparison retains exactly six data requests.

The fix excludes unused pilot speech recognition and lazy registrations from national startup, narrows the comparison reader, and deduplicates refresh selection handling. GrossPrices remains lazy.

### Production entry gzip

| Build | JS | CSS |
|---|---:|---:|
| Pilot | 104,914 B | 7,935 B |
| National | 107,198 B | 8,461 B |

### Verification

- Lint, typecheck and all 504 web tests passed.
- Both production builds and both release-gate cases passed.
- All three CI Python suites passed with six existing skips.
- Required offline screen assets remain precached.

Added the requested Fix row to `EVIDENCE.md`, linked to `20261218-221658-fix-natrefresh-budget.md`. Tests and the known-issues document are unchanged.

The byte totals use the repository’s offline projection. The maintainer’s Chrome matrix remains pending.