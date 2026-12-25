"""In-browser checker (web/, added 2026-12-25). Tests written before web/core.js.

The browser version must give exactly the same answers as the Python reference
(reconcile.py, tools.load_own_bill, letter.draft_letter, gate.render_view), and must not be able
to send a person's bill anywhere. Parity tests run web/parity.mjs with Node and skip if Node is
missing.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from billright import gate, letter, reconcile, tools
from billright.errors import Refusal

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node.js is not installed")

CASES = sorted((ROOT / "data" / "cases" / "dev").glob("*.json")) + sorted((ROOT / "data" / "cases" / "failures").glob("*.json"))

MONEY_INPUTS = ["12.34", "$1,234.5", "", "  7 ", "$ 12", "1.005", "1.015", "2.675", "-3.10", "1e2", ".5", "5.",
                "abc", "NaN", "Infinity", "1_000.25", "+4.444", "0.125", "0.135", "99999999999999999999999999.99",
                "999999999999999999999999999.99", "1e30", "12.3.4", "1,2,3", "--1", "1e-3", "7E1", "-0", "-0.001", "sNaN", "1e1000000", "1e-1000000", " -1_2.5_0 "]


def js(job: dict) -> dict:
    out = subprocess.run([NODE, str(WEB / "parity.mjs")], input=json.dumps(job), capture_output=True,
                         text=True, encoding="utf-8", check=True)
    return json.loads(out.stdout)


def py_money(value: str) -> dict:
    try:
        return {"ok": f"{reconcile.money(value):.2f}"}
    except ValueError as e:
        return {"error": str(e)}


def py_analyze(case: dict) -> dict:
    return {k: {"facts": v["facts"], "rule": v["rule"], "amount": f"{v['amount']:.2f}", "eob_line": v["eob_line"]}
            for k, v in reconcile.analyze(case).items()}


def py_letter(case: dict, tmp: Path) -> dict:
    try:
        d = letter.draft_letter(case, reconcile.reconcile(case), tmp)
    except ValueError as e:
        return {"error": str(e)}
    view = gate.render_view(d)
    return {"draft_id": d["draft_id"], "letter_text": d["letter_text"], "total": d["total"],
            "issues": d["issues"], "view": view, "view_hash": gate.view_hash(view)}


def py_csv(settings, name: str, text: str) -> dict:
    settings.my_bills.mkdir(exist_ok=True)
    p = settings.my_bills / f"{name}.csv"
    p.write_bytes(text.encode("utf-8"))
    try:
        return {"case": tools.load_own_bill(p, settings)}
    except Refusal as e:
        return {"error": {"code": e.exit, "message": e.reason}}


# ---------------------------------------------------------------- parity

@needs_node
def test_money_parsing_matches_python():
    assert js({"money": MONEY_INPUTS})["money"] == [py_money(v) for v in MONEY_INPUTS]


@needs_node
def test_every_dev_and_failure_case_matches_python():
    cases = [json.loads(p.read_text(encoding="utf-8")) for p in CASES]
    got = js({"analyze": cases})["analyze"]
    assert len(got) == len(cases) == len(CASES) >= 23
    for p, case, result in zip(CASES, cases, got):
        assert result == py_analyze(case), p.name


@needs_node
def test_letters_and_view_hashes_match_python(tmp_path):
    cases = [json.loads(p.read_text(encoding="utf-8")) for p in CASES]
    got = js({"letter": cases})["letter"]
    assert len(got) == len(cases)
    assert sum("view_hash" in r for r in got) >= 15, "most cases should produce a letter"
    for p, case, result in zip(CASES, cases, got):
        assert result == py_letter(case, tmp_path), p.name


CSV_HEADER = ",".join(tools.OWN_BILL_COLUMNS)
CSV_VARIANTS = {
    "sample": (ROOT / "data" / "samples" / "sample-own-bill.csv").read_text(encoding="utf-8"),
    "template-only": (ROOT / "templates" / "own-bill.csv").read_text(encoding="utf-8"),
    "bom-crlf": "\ufeff" + CSV_HEADER + "\r\nbill,B1,2026-01-02,X1,Visit,1,100,,,20.00,,office,\r\n"
                "eob,E1,2026-01-02,X1,Visit,1,100,80,60,20.00,in-network,,\r\nbill_total,,,,,,,,,20.00,,,\r\n",
    "quoted": CSV_HEADER + '\nbill,B1,2026-01-02,X1,"Visit, follow-up",1,"$1,100.00",,,"25.5",,"(Emergency  Department)","said ""hi"""\n'
              "eob,E1,2026-01-02,X1,Visit,1,1100,80,60,20.00,out-of-network,,\n",
    "wrong-columns": "source,line_ref,date\nbill,B1,2026-01-02\n",
    "no-bill": CSV_HEADER + "\neob,E1,2026-01-02,X1,Visit,1,100,80,60,20.00,in-network,,\n",
    "missing-you-owe": CSV_HEADER + "\nbill,B1,2026-01-02,X1,Visit,1,100,,,,,office,\n",
    "bad-source": CSV_HEADER + "\nreceipt,B1,2026-01-02,X1,Visit,1,100,,,1.00,,office,\n",
    "bad-amount": CSV_HEADER + "\nbill,B1,2026-01-02,X1,Visit,1,abc,,,1.00,,office,\n",
    "bad-units": CSV_HEADER + "\nbill,B1,2026-01-02,X1,Visit,two,100,,,1.00,,office,\n",
    "dup-bill": CSV_HEADER + "\nbill,B1,2026-01-02,X1,Visit,1,100,,,1.00,,office,\nbill,B1,2026-01-02,X1,Visit,1,100,,,1.00,,office,\n",
    "dup-eob": CSV_HEADER + "\nbill,B1,2026-01-02,X1,Visit,1,100,,,1.00,,office,\neob,E1,2026-01-02,X1,V,1,1,1,1,1,,,\neob,E1,2026-01-02,X1,V,1,1,1,1,1,,,\n",
    "two-totals": CSV_HEADER + "\nbill,B1,2026-01-02,X1,Visit,1,100,,,1.00,,office,\nbill_total,,,,,,,,,1.00,,,\nbill_total,,,,,,,,,1.00,,,\n",
    "total-id": CSV_HEADER + "\nbill,TOTAL,2026-01-02,X1,Visit,1,100,,,1.00,,office,\n",
    "blank-refs-comments": "# my notes\n" + CSV_HEADER + "\n\n  # skip me\nbill,,2026-01-02,X1,Visit,,100,,,1.00,,office,\n"
                           "eob,,2026-01-02,X1,Visit,,100,80,60,1.00,in-network,,\nbill_total,,,,,,,,,,,,\n",
    "short-row": CSV_HEADER + "\nbill,B1,2026-01-02,X1,Visit,1,100,,,1.00\n",
}


@needs_node
def test_csv_loading_matches_python(settings):
    names = list(CSV_VARIANTS)
    got = js({"csv": [{"name": n, "text": CSV_VARIANTS[n]} for n in names]})["csv"]
    assert len(got) == len(names)
    for name, result in zip(names, got):
        assert result == py_csv(settings, name, CSV_VARIANTS[name]), name


@needs_node
def test_own_bill_letter_matches_python(settings, tmp_path):
    case = py_csv(settings, "sample", CSV_VARIANTS["sample"])["case"]
    assert js({"letter": [case]})["letter"][0] == py_letter(case, tmp_path)


@needs_node
def test_labels_and_sample_match_the_python_app():
    from billright import ui
    got = js({"labels": True})["labels"]
    assert got["RULE_LABEL"] == ui.RULE_LABEL and got["RULE_EXPLAIN"] == ui.RULE_EXPLAIN
    assert got["NEXT_STEPS"] == ui.NEXT_STEPS and got["CMS_NSA"] == ui.CMS_NSA
    assert got["SAMPLE_CSV"] == (ROOT / "data" / "samples" / "sample-own-bill.csv").read_text(encoding="utf-8")


# ---------------------------------------------------------------- privacy

def web_text() -> dict[str, str]:
    return {p.name: p.read_text(encoding="utf-8") for p in WEB.iterdir()
            if p.suffix in (".html", ".js", ".css") and p.name != "parity.mjs"}


def test_page_forbids_all_network_requests():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    m = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]+)"', html)
    assert m, "the page must carry a Content-Security-Policy"
    csp = {d.split()[0]: d.split()[1:] for d in m.group(1).split(";") if d.strip()}
    assert csp["default-src"] == ["'none'"]
    assert csp["connect-src"] == ["'none'"]
    assert csp["form-action"] == ["'none'"]
    assert csp["script-src"] == ["'self'"]
    assert "'unsafe-inline'" not in m.group(1) and "'unsafe-eval'" not in m.group(1)


def test_code_has_no_way_to_send_or_store_data():
    banned = ["fetch(", "XMLHttpRequest", "WebSocket", "sendBeacon", "EventSource", "localStorage",
              "sessionStorage", "indexedDB", "document.cookie", "navigator.serviceWorker", "eval(", "new Function"]
    for name, text in web_text().items():
        for word in banned:
            assert word not in text, f"{name} contains {word}"


def test_no_external_resources_or_inline_script():
    for name, text in web_text().items():
        assert not re.search(r'(src|href)="https?://(?!www\.cms\.gov/)', text), name
        if name.endswith(".html"):
            assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", text), f"{name} has an inline script"
            assert not re.search(r"<[^>]+\son[a-z]+\s*=", text), f"{name} has an inline event handler"


def test_page_states_privacy_and_limits():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    for phrase in ("never leaves this device", "not been tested on real bills", "not medical, legal or financial advice"):
        assert phrase in html, phrase
