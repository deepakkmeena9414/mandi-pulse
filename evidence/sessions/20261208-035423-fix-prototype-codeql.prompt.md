FIX stage · continue on `feat/v10-ui` (PR #48). GitHub CodeQL failed the PR with 16 new high-severity alerts, all in the static design prototypes under `docs/design/v7..v10/prototype.html` (never shipped; Pages publishes only `web/dist`). They stay in the repo because `EVIDENCE.md` links them as design-iteration outcomes, so fix them rather than delete them:

- js/unvalidated-dynamic-method-call · docs/design/v9/prototype.html:1382 · Invocation of method with user-controlled name may dispatch to unexpected target and cause an exception.
- js/unvalidated-dynamic-method-call · docs/design/v8/prototype.html:1204 · Invocation of method with user-controlled name may dispatch to unexpected target and cause an exception.
- js/unvalidated-dynamic-method-call · docs/design/v7/prototype.html:735 · Invocation of method with user-controlled name may dispatch to unexpected target and cause an exception.
- js/unvalidated-dynamic-method-call · docs/design/v10/prototype.html:1281 · Invocation of method with user-controlled name may dispatch to unexpected target and cause an exception.
- js/xss-through-dom · docs/design/v10/prototype.html:1259 · DOM text is reinterpreted as HTML without escaping meta-characters.
- js/xss · docs/design/v9/prototype.html:1486 · Cross-site scripting vulnerability due to user-provided value.
- js/xss · docs/design/v9/prototype.html:1483 · Cross-site scripting vulnerability due to user-provided value.
- js/xss · docs/design/v9/prototype.html:1382 · Cross-site scripting vulnerability due to user-provided value.
- js/xss · docs/design/v8/prototype.html:1307 · Cross-site scripting vulnerability due to user-provided value.
- js/xss · docs/design/v8/prototype.html:1304 · Cross-site scripting vulnerability due to user-provided value.
- js/xss · docs/design/v8/prototype.html:1204 · Cross-site scripting vulnerability due to user-provided value.
- js/xss · docs/design/v10/prototype.html:1395 · Cross-site scripting vulnerability due to user-provided value.
- js/xss · docs/design/v10/prototype.html:1392 · Cross-site scripting vulnerability due to user-provided value.
- js/xss · docs/design/v7/prototype.html:793 · Cross-site scripting vulnerability due to user-provided value.
- js/xss · docs/design/v7/prototype.html:735 · Cross-site scripting vulnerability due to user-provided value.
- js/xss · docs/design/v10/prototype.html:1281 · Cross-site scripting vulnerability due to user-provided value.

For each prototype:
- **`js/xss` / `js/xss-through-dom`:** never build HTML from a value that can come from the URL hash, query, `location`, form fields, `localStorage` or DOM text. Use `textContent`, `createElement`, or an escaping helper for every interpolated value; keep only static, literal markup in `innerHTML`.
- **`js/unvalidated-dynamic-method-call`:** replace `obj[userValue]()` dispatch with an explicit allow-list (a `Map` or `switch` of known screen or action names) and ignore unknown names.
- Keep each prototype's look and behaviour the same (screens, language and theme switching, hash routing). Do not touch `web/`, `scripts/` or evidence transcripts.

Add a tiny Node test under `docs/design/` or `web/scripts/` (whichever the repo's test runner already discovers) that loads each prototype's script text and fails on `innerHTML` assignments containing template interpolation of non-literal values, or on bracket method dispatch, so these do not return. If that is impractical, say why and describe how you verified instead.

Gates: lint, typecheck and all web tests. No network, no git, no ledger writes, no absolute paths.

Evidence: this run is `gpt-6.2-sol` at `medium` effort, stage `fix-prototype-codeql`. Add one `EVIDENCE.md` Fix row keyed `Fix · 8 Dec 2026 · prototype CodeQL alerts` linking `evidence/sessions/<timestamp>-fix-prototype-codeql.md` with `see ledger`.

Finish with: each alert and the change that resolves it, and the test.
