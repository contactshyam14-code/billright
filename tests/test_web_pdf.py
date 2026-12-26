"""Reading PDFs in the browser (web/pdftext.js, web/pdfrows.js; added 2026-12-25, tests written first).

The browser has no AI. It reads the PDF text with the vendored pdf.js, finds rows with plain code,
and runs the same row check as the Python scan (extract.check_rows, gate G0) before the person
confirms. These tests require:
  - the row check gives exactly the Python results;
  - rows found in the sample PDFs and in harder generated PDFs (cells placed separately, out of
    order, two pages, US dates, thousands separators) give exactly the Python arithmetic results;
  - pdf.js is pinned, licensed and runs without workers, eval or network.
Dev cases only: the held-out set is never read.
"""
from __future__ import annotations

import hashlib
import json
import re
from decimal import Decimal
from pathlib import Path

import pytest

from billright import extract, reconcile, tools
from test_web import NODE, ROOT, WEB, js, needs_node

VENDOR = WEB / "vendor" / "pdfjs"
DEV = sorted((ROOT / "data" / "cases" / "dev").glob("*.json"))


# ---------------------------------------------------------------- a small PDF writer for test documents

def _esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def write_pdf(path: Path, pages: list[list[tuple[float, float, str]]]) -> Path:
    """Each page is a list of (x, y, text) cells, each drawn as its own text object in the order given."""
    objs: list[bytes] = [b"<< /Type /Catalog /Pages 2 0 R >>", b""]
    kids = []
    for cells in pages:
        ops = [f"BT /F1 9 Tf {x:.1f} {y:.1f} Td ({_esc(t)}) Tj ET" for x, y, t in cells]
        stream = "\n".join(ops).encode("latin-1")
        page_no = len(objs) + 1
        kids.append(f"{page_no} 0 R")
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 792 612] /Contents {page_no + 1} 0 R "
                    f"/Resources << /Font << /F1 FONT 0 R >> >> >>".encode())
        objs.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
    objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    font = len(objs)
    objs = [o.replace(b"FONT", str(font).encode()) for o in objs]
    objs[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>".encode()
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    out += b"".join(b"%010d 00000 n \n" % off for off in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    path.write_bytes(bytes(out))
    return path


def us_date(d: str) -> str:
    y, m, day = d.split("-")
    return f"{m}/{day}/{y}"


def dollars(v: str) -> str:
    return f"${Decimal(v):,.2f}"


def columnar_pdfs(case: dict, tmp: Path) -> tuple[Path, Path]:
    """Bill and EOB as columns, each cell placed separately and written right to left, split over two pages."""
    def table(header: list[tuple[float, str]], rows: list[list[tuple[float, str]]], title: str, footer: list[str]):
        pages, y, cells = [], 560.0, [(40, 580, title)] + [(x, 560, h) for x, h in header]
        half = max(1, len(rows) // 2)
        for n, row in enumerate(rows):
            if n == half:
                pages.append(cells)
                cells, y = [(x, 560, h) for x, h in header], 560.0
            y -= 14
            cells += [(x, y, t) for x, t in reversed(row)]
        for f in footer:
            y -= 18
            cells.append((40, y, f))
        pages.append(cells)
        return pages

    bill = case["bill"]
    bill_rows = [[(40, b["line_id"]), (70, us_date(b["date"])), (130, b["code"]), (200, b["description"]),
                  (380, str(b["units"])), (420, dollars(b["charge"])), (500, dollars(b["patient_amount_due"])),
                  (580, b.get("place_of_service", "").title())] for b in bill["lines"]]
    footer = [f"Amount due: {dollars(bill['stated_total_due'])}"] if bill.get("stated_total_due") not in (None, "") else []
    bill_pdf = write_pdf(tmp / "bill.pdf", table(
        [(40, "Line"), (70, "Date"), (130, "Code"), (200, "Description"), (380, "Units"), (420, "Charge"), (500, "Your share"), (580, "Place")],
        bill_rows, "ITEMIZED STATEMENT (synthetic)", footer))
    eob_rows = [[(40, e["line_id"]), (70, us_date(e["date"])), (130, e["code"]), (200, str(e["units"])),
                 (240, dollars(e["billed"])), (320, dollars(e["allowed"])),
                 (400, dollars(e.get("plan_paid") or str(Decimal(e["allowed"]) - Decimal(e["patient_responsibility"])))),
                 (480, dollars(e["patient_responsibility"])), (560, e.get("network", ""))] for e in case["eob"]["lines"]]
    eob_pdf = write_pdf(tmp / "eob.pdf", table(
        [(40, "Line"), (70, "Date"), (130, "Code"), (200, "Units"), (240, "Billed"), (320, "Allowed"), (400, "Plan paid"), (480, "You owe"), (560, "Network")],
        eob_rows, "EXPLANATION OF BENEFITS (synthetic) - THIS IS NOT A BILL", ["Total you may owe: $0.00"]))
    return bill_pdf, eob_pdf


def rows_to_case(settings, name: str, bill: dict, eob: dict) -> dict:
    rows = bill["rows"] + eob["rows"] + [{**{c: "" for c in tools.OWN_BILL_COLUMNS}, "source": "bill_total", "you_owe": bill["total"]}]
    settings.my_bills.mkdir(exist_ok=True)
    p = settings.my_bills / f"{name}.csv"
    p.write_text(extract.rows_to_csv(rows), encoding="utf-8")
    return tools.load_own_bill(p, settings)


def issues(case: dict) -> list[dict]:
    return [i.to_dict() for i in reconcile.reconcile(case)]


# ---------------------------------------------------------------- the G0 row check: same as Python

CHECK_TEXT = "Charge $1,234.50 you owe 15.46 allowed 306.40 paid 245.12 61.28 and 9.1 and 7"
CHECK_ROWS = [
    {"source": "bill", "date": "2026-03-19", "code": "X1", "units": "1", "amount_charged": "1234.50", "you_owe": "15.46", "place_of_service": "office"},
    {"source": "bill", "date": "03/19/2026", "code": "", "units": "1.5", "amount_charged": "abc", "you_owe": "", "place_of_service": ""},
    {"source": "eob", "date": "2026-03-19", "code": "X1", "units": "2", "amount_charged": "1,234.50", "allowed": "306.40",
     "plan_paid": "245.12", "you_owe": "61.28", "network": "in-network"},
    {"source": "eob", "date": "2026-03-19", "code": "X1", "units": "", "amount_charged": "9.10", "allowed": "20.00",
     "plan_paid": "5.00", "you_owe": "7", "network": "in network"},
    {"source": "bill_total", "you_owe": "99.99"},
    {"source": "receipt"},
    {"source": "BILL", "date": "2026-03-19", "code": "X1", "units": "", "amount_charged": "$15.46", "you_owe": "1e2", "place_of_service": "er"},
]


@needs_node
def test_row_check_matches_python():
    rows = [{c: r.get(c, "") for c in tools.OWN_BILL_COLUMNS} for r in CHECK_ROWS]
    got = js({"check_rows": [{"rows": rows, "text": CHECK_TEXT}, {"rows": rows, "text": ""}]})["check_rows"]
    assert got == [extract.check_rows(rows, CHECK_TEXT), extract.check_rows(rows, "")]
    problems = sorted({p for row in got[0] for p in row})
    assert js({"blocking": problems})["blocking"] == [extract.blocking(p) for p in problems]


@needs_node
def test_numbers_in_matches_python():
    texts = [CHECK_TEXT, "$ 60.00  $   15.46 (emergency)", "1,23 12,345,678.9 0.5 .75 1.234", ""]
    got = js({"numbers_in": texts})["numbers_in"]
    assert got == [sorted(f"{d:.2f}" for d in extract.numbers_in(t)) for t in texts]


# ---------------------------------------------------------------- rows from PDFs: same arithmetic as Python

@needs_node
def test_sample_pdfs_give_the_python_results(settings):
    bill, eob = js({"pdf": [{"path": str(ROOT / "data/samples/sample-bill.pdf"), "kind": "bill"},
                            {"path": str(ROOT / "data/samples/sample-eob.pdf"), "kind": "eob"}]})["pdf"]
    assert len(bill["rows"]) == 8 and len(eob["rows"]) == 7 and bill["total"] == "414.79"
    assert not bill["unread"] and not eob["unread"]
    found = rows_to_case(settings, "found", bill, eob)
    p = settings.my_bills / "sample.csv"
    p.write_text((ROOT / "data/samples/sample-own-bill.csv").read_text(encoding="utf-8"), encoding="utf-8")
    expected = tools.load_own_bill(p, settings)
    assert issues(found) == issues(expected)
    fields = ["source", "line_ref", "date", "code", "units", "amount_charged", "allowed", "plan_paid", "you_owe", "network"]
    exp_rows = [r for r in extract.template_rows((ROOT / "data/samples/sample-own-bill.csv").read_text(encoding="utf-8"))
                if r["source"] in ("bill", "eob")]
    assert [{f: r[f] for f in fields} for r in bill["rows"] + eob["rows"]] == [{f: r[f] for f in fields} for r in exp_rows]
    text = bill["text"] + "\n" + eob["text"]
    problems = extract.check_rows(bill["rows"] + eob["rows"], text)
    assert not any(extract.blocking(x) for row in problems for x in row), problems


@needs_node
@pytest.mark.parametrize("case_path", DEV, ids=lambda p: p.stem)
def test_generated_columnar_pdfs_give_the_python_results(case_path, settings, tmp_path):
    case = json.loads(case_path.read_text(encoding="utf-8"))
    bill_pdf, eob_pdf = columnar_pdfs(case, tmp_path)
    bill, eob = js({"pdf": [{"path": str(bill_pdf), "kind": "bill"}, {"path": str(eob_pdf), "kind": "eob"}]})["pdf"]
    assert len(bill["rows"]) == len(case["bill"]["lines"]) and len(eob["rows"]) == len(case["eob"]["lines"])
    assert not bill["unread"] and not eob["unread"]
    assert issues(rows_to_case(settings, case_path.stem, bill, eob)) == issues(case)


@needs_node
def test_pdf_without_text_is_refused_with_the_python_message(tmp_path):
    blank = write_pdf(tmp_path / "blank.pdf", [[]])
    got = js({"pdf": [{"path": str(blank), "kind": "bill"}]})["pdf"][0]
    assert got["error"] == ("this PDF has no readable text (it may be a scanned image). "
                            "Type the lines into the CSV template instead.")


@needs_node
def test_text_lines_with_dates_and_amounts_that_are_not_rows_are_reported(tmp_path):
    pdf = write_pdf(tmp_path / "odd.pdf", [[(40, 560, "Payment received 03/02/2026 thank you $50.00"),
                                            (40, 540, "B1 03/01/2026 SYN-0101 Office visit 1 $120.00 $24.00 Office"),
                                            (40, 520, "Amount due: $24.00")]])
    got = js({"pdf": [{"path": str(pdf), "kind": "bill"}]})["pdf"][0]
    assert len(got["rows"]) == 1 and got["total"] == "24.00"
    assert got["unread"] == ["Payment received 03/02/2026 thank you $50.00"]


# ---------------------------------------------------------------- pdf.js: pinned, licensed, contained

def test_pdfjs_is_pinned_and_licensed():
    readme = (VENDOR / "README.md").read_text(encoding="utf-8")
    assert "6.5.438" in readme and "Apache-2.0" in readme
    assert "Apache License" in (VENDOR / "LICENSE").read_text(encoding="utf-8")
    for name in ("pdf.min.mjs", "pdf.worker.min.mjs"):
        digest = hashlib.sha256((VENDOR / name).read_bytes()).hexdigest()
        assert f"`{name}`: `{digest}`" in readme, f"{name} changed without updating its recorded checksum"


def test_pdfjs_runs_in_the_main_thread_without_eval_or_network():
    text = (WEB / "pdftext.js").read_text(encoding="utf-8")
    assert "globalThis.pdfjsWorker" in text, "the parser must run in the page, where the CSP applies"
    assert "isEvalSupported: false" in text
    for banned in ("cMapUrl", "standardFontDataUrl", "wasmUrl", "new Worker", "workerSrc ="):
        assert banned not in text, banned
    html = (WEB / "index.html").read_text(encoding="utf-8")
    csp = re.search(r'Content-Security-Policy" content="([^"]+)"', html).group(1)
    assert "worker-src" not in csp and "default-src 'none'" in csp, "workers stay blocked by default-src 'none'"
    assert "wasm-unsafe-eval" not in csp


def test_embedded_sample_pdfs_match_the_files():
    import base64
    text = (WEB / "samples.js").read_text(encoding="utf-8")
    for name, var in (("sample-bill.pdf", "SAMPLE_BILL_PDF"), ("sample-eob.pdf", "SAMPLE_EOB_PDF")):
        b64 = re.search(var + r' = "([^"]+)"', text).group(1)
        assert base64.b64decode(b64) == (ROOT / "data" / "samples" / name).read_bytes(), name
