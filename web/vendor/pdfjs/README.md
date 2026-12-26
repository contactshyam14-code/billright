# pdf.js (vendored)

- **What:** Mozilla pdf.js, `pdfjs-dist` **6.5.438**, legacy build: `pdf.min.mjs` and `pdf.worker.min.mjs`, unmodified.
- **License:** Apache-2.0. The full text is in [LICENSE](LICENSE).
- **Source:** https://registry.npmjs.org/pdfjs-dist/-/pdfjs-dist-6.5.438.tgz, downloaded 2026-12-25.
  npm integrity `sha512-vg8Pw1x+AFKy4AMDvhuWl5cOYV8d698UoEANoFFhc79hqXDnZQqnOXoxw3HG907WHOg1JYOvLhP756boddFxpA==` (checked).
- **Why the legacy build:** the same files run in browsers and in Node, so `tests/test_web_pdf.py` tests exactly what the page runs.
- **How it is used:** only to read the text of a PDF the person opens (`web/pdftext.js`). The parser runs in the page's main thread
  (`globalThis.pdfjsWorker`), not in a Web Worker, so the page's Content-Security-Policy, which blocks all network requests,
  covers it too. Eval, font loading, CMaps and WebAssembly are not used or allowed.
- SHA-256 of `pdf.min.mjs`: `522ad2c83bc8a0010e7f0cc60d0892b77c8d2bf2c9702dc12288311d94270f42`
- SHA-256 of `pdf.worker.min.mjs`: `b4c8353ded0d88d2e2009574a29eb4e0c3ff7e942ecdf51ef5f71566a9667f31`
