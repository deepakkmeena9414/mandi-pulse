- The paint gate now uses Chromium’s `Network.requestWillBeSent` timestamps, aligned with the page’s clock. Node receipt time is the fallback when Chromium timing is unavailable.
- The audit now waits up to five seconds for the selected region’s manifest-listed artwork requests. This supports pre-depth `--build-dir --record` baselines without depending on the current layout.

The syntax check, offline manifest-wait checks, and all **448 web tests** passed. Added both evidence rows. The Chrome rerun remains with the maintainer.