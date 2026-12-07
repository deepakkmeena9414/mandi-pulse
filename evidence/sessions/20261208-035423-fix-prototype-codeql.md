Fixed the code paths behind all 16 reported CodeQL alerts in the v7–v10 prototypes. The hosted CodeQL result remains unverified.

| Prototype | Reported alerts and fixes |
|---|---|
| v7 | `js/unvalidated-dynamic-method-call` at 735 now uses a screen allow-list. `js/xss` at 735 and 793 now render DOM fragments from fixed labels and escaped values. |
| v8 | `js/unvalidated-dynamic-method-call` at 1204 now uses a screen allow-list. `js/xss` at 1204, 1304, and 1307 now render the screen and both trip reset paths from fixed labels and escaped values. |
| v9 | `js/unvalidated-dynamic-method-call` at 1382 now uses a screen allow-list. `js/xss` at 1382, 1483, and 1486 now render the screen and both trip reset paths from fixed labels and escaped values. |
| v10 | `js/unvalidated-dynamic-method-call` at 1281 now uses a screen allow-list. `js/xss` at 1281, 1392, and 1395 now render the screen and both trip reset paths from fixed labels and escaped values. `js/xss-through-dom` at 1259 now clones SVG nodes from inert templates. |

The standalone regression test rejects `innerHTML` and bracket method dispatch. It caught both patterns in all four original scripts and passed against the fixes. Run it with `node --test docs/design/prototype-security.test.mjs`.

Lint, typecheck, and all **423 web tests** passed. All **304** before-and-after screen DOM comparisons matched across Hindi, English, light, and dark. Offline checks also passed for hash routing, unknown routes, and trip reset. The requested Fix row is in [EVIDENCE.md](EVIDENCE.md).