# In-browser checker

`index.html`, `app.js`, `core.js`, `labels.js` and `app.css` make the page published at `/check/` by
`scripts/build_static_demo.py`. It compares a bill with an EOB entirely in the browser tab.

**Privacy**
- No server: the page is static files.
- The Content-Security-Policy (`default-src 'none'; connect-src 'none'; form-action 'none'`) tells the browser to block
  every network request, including requests to the same site.
- No cookies, `localStorage`, `sessionStorage` or IndexedDB. Closing the tab discards everything. "Clear everything" discards it sooner.
- `tests/test_web.py` fails if the policy is weakened, or if the code gains `fetch`, `XMLHttpRequest`, `WebSocket`,
  `sendBeacon`, storage calls, `eval`, inline scripts or external resources.

**Same answers as Python**
`core.js` ports `reconcile.py` (money parsing with half-even rounding, the six rules, the total check),
`tools.load_own_bill` (the CSV template and its refusals), `letter.draft_letter` and `gate.render_view`.
`tests/test_web.py` runs `parity.mjs` with Node and compares the two on every dev and failure case, 16 CSV
edge cases, 33 money strings, every letter and approval-view hash, and the rule labels.
It deliberately breaks the port twice (rounding and rule precedence) to check that the tests catch it.
The held-out cases are never used.

**One difference.** The last line of the approval view says what approving does. The Python app writes to an
outbox folder. The browser offers a download, so its view ends with
"Approving lets you download this letter. It does not send it. You send it." The parity tests use the Python line.

**Limits.** Input is the CSV template or rows typed into the page; PDFs are not read here yet. Tested on
synthetic bills only, never on real bills. Not medical, legal or financial advice.

`parity.mjs` and `package.json` exist only for the tests and are not published.
