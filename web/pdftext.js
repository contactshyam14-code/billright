// The text of a PDF, as lines, read in this tab with the vendored pdf.js (web/vendor/pdfjs).
// The parser runs in the page itself, not in a Web Worker: a worker would get its security
// policy from the host's headers instead of this page's, and this page's policy is what blocks
// every network request. No eval, no font or CMap downloads, no WebAssembly.
import * as pdfjs from "./vendor/pdfjs/pdf.min.mjs";
import * as pdfjsWorker from "./vendor/pdfjs/pdf.worker.min.mjs";

globalThis.pdfjsWorker = pdfjsWorker;  // pdf.js uses this in-page parser instead of starting a worker

export class PdfError extends Error {}

const NO_TEXT = "this PDF has no readable text (it may be a scanned image). Type the lines into the CSV template instead.";
export const MAX_PAGES = 30;

/** Items on one page grouped into lines, top to bottom, each line's items left to right. */
export function linesFromItems(items) {
  const parts = items.filter((i) => i.str && i.str.trim()).map((i) => {
    const [a, b, , , x, y] = i.transform;
    return { str: i.str, x, y, w: i.width || 0, size: Math.hypot(a, b) || 10 };
  });
  parts.sort((p, q) => q.y - p.y || p.x - q.x);
  const lines = [];
  for (const p of parts) {
    const line = lines[lines.length - 1];
    if (line && Math.abs(line.y - p.y) <= Math.max(2, p.size * 0.3)) line.parts.push(p);
    else lines.push({ y: p.y, parts: [p] });
  }
  return lines.map(({ parts: ps }) => {
    ps.sort((p, q) => p.x - q.x);
    let text = "";
    let end = null;
    for (const p of ps) {
      // pieces of one word touch (small gap, or slight kerning overlap); overlapping cells are separate
      const gap = end === null ? null : p.x - end;
      const touching = gap !== null && p.w > 0 && gap > -p.size * 0.1 && gap < p.size * 0.15;
      text += (text && !touching ? " " : "") + p.str;
      end = p.w > 0 ? p.x + p.w : null;
    }
    return text.trim();
  }).filter(Boolean);
}

/** All lines of text in the PDF. Throws PdfError for files without text or too many pages. */
export async function pdfLines(bytes) {
  let task, doc;
  try {
    task = pdfjs.getDocument({
      data: bytes, isEvalSupported: false, disableFontFace: true, useSystemFonts: false,
      useWorkerFetch: false, disableAutoFetch: true, disableStream: true, verbosity: 0,
    });
    doc = await task.promise;
  } catch (e) {
    if (task) await task.destroy();
    throw new PdfError(`could not read the PDF: ${e && e.name ? e.name : "error"}`);
  }
  try {
    if (doc.numPages > MAX_PAGES) throw new PdfError(`this PDF has ${doc.numPages} pages; BillRight reads up to ${MAX_PAGES}`);
    const lines = [];
    for (let n = 1; n <= doc.numPages; n++) {
      const page = await doc.getPage(n);
      lines.push(...linesFromItems((await page.getTextContent()).items));
    }
    if (lines.join("\n").trim().length < 20) throw new PdfError(NO_TEXT);
    return lines;
  } finally {
    await task.destroy();
  }
}
