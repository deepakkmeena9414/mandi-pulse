# Codex review · regional depth backdrop

`codex review --base origin/main` · gpt-6.2-sol · high · 12 Dec 2026 · feat/regional-depth at 56e0110

The mobile audit can pass while omitting Welcome downloads, and the release bridge can retain or restore a withdrawn photo’s companion. The web and Python suites passed, but Chrome could not launch for the live waterfall check.

Full review comments:

- [P1] Count Welcome artwork in the cold comparison budget — web/scripts/measure-national-shell.mjs:267-272
  On a cold 320 px visit, wait for the Madhya Pradesh backdrop on Welcome before continuing to Ujjain soybean. The audit now permits those requests before the first real comparison paints, but still excludes every regional response from its byte total. The compact JPEG alone adds 32,289 bytes, far more than the reported headroom. Count regional requests that start before comparison paint, then defer or trim those assets to stay within the [mobile transfer gate](docs/adr/0011-nationwide-registry-and-bundle.md#L60).

- [P2] Carry photo withdrawals across retained releases — scripts/ci/releases.py:898-905
  The bridge accepts a withdrawal containing only the compact JPEG’s hash, but blocks its full-size companion only within the same archive. In an offline replay that deployed `photo_pair(compact=False)` followed by `photo_pair(compact=True)`, withdrawing the compact hash left the original JPEG publicly available on redeploy and restored it on rollback. Resolve companion hashes across the verified archives before copying any shell so both variants stay withdrawn through [rollback](docs/regional-imagery.md#L70-L75).

