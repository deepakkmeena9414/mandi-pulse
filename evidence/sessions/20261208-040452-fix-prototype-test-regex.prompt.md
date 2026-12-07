FIX stage · continue on `feat/v10-ui`. After your prototype fixes, GitHub CodeQL reports one remaining high alert, `js/bad-tag-filter` at `docs/design/prototype-security.test.mjs:10`: the script-extraction regex `/<script\b[^>]*>([\s\S]*?)<\/script>/gi` does not match closing tags such as `</script >` or `</SCRIPT\t\n bar>`, so the test could silently skip script content.

Make the extraction robust without a hand-rolled HTML regex if practical. For example, accept any whitespace and attributes in the closing tag (`<\/script\b[^>]*>`), and also assert that the number of opening `<script` tags equals the number of extracted blocks, so nothing is skipped. Keep the four tests passing (`node --test docs/design/prototype-security.test.mjs`). Touch only that file and add nothing else.

Gates: that test, lint. No network, no git, no ledger writes, no absolute paths.

Evidence: this run is `gpt-6.2-sol` at `low` effort, stage `fix-prototype-test-regex`. Do not add an EVIDENCE.md row; the existing `Fix · 8 Dec 2026 · prototype CodeQL alerts` row covers it. Append " Follow-up: robust script-tag extraction (`fix-prototype-test-regex`)." to that row's outcome cell.
