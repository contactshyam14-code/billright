# In-browser checker

`index.html`, `app.js`, `core.js`, `labels.js`, `pdfrows.js`, `pdftext.js`, `samples.js`, `app.css` and `vendor/pdfjs/`
make the page published at `/check/` by `scripts/build_static_demo.py`. It compares a bill with an EOB entirely in the browser tab.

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

**Reading PDFs (added 2026-12-25).**
- `pdftext.js` reads the text with the vendored pdf.js (6.5.438, Apache-2.0, pinned by checksum; see `vendor/pdfjs/README.md`).
  The parser runs in the page's main thread, not in a Web Worker: a worker takes its security policy from the host's response
  headers rather than this page, so it would not be covered by the network block. The page's `default-src 'none'` keeps workers blocked.
- pdf.js loads only when someone opens a PDF. It runs without eval, font or CMap downloads, or WebAssembly.
- There is no AI in the browser. `pdfrows.js` finds rows by pattern: one service per text line, with an optional line number,
  a date, a code, a description, units, then amounts. Lines with a date and an amount that it cannot read are listed, so the person can add them by hand.
- Gate G0, as in the Python app: the ported `extract.check_rows` checks every row, including that each amount appears in the document.
  Blocking problems stop the check. Warnings can be accepted, but the person must tick "I compared every row with my paper bill and EOB".
  Editing any row clears that confirmation.
- Tests (`tests/test_web_pdf.py`):
  - The row check matches Python.
  - Rows read from the sample PDFs match the sample CSV.
  - For each of the 20 dev cases, a generated PDF gives exactly the Python arithmetic results. These PDFs place every cell separately and out of order, across two pages, with US dates and thousands separators.

**Limits.**
- Real bills come in many layouts, and the row finder has been tested only on synthetic PDFs.
- Scanned images and photos have no text to read.
- Tested on synthetic bills only, never on real bills.
- Not medical, legal or financial advice.

`parity.mjs` and `package.json` exist only for the tests and are not published. `vendor/pdfjs/LICENSE` and its README are published with pdf.js.
