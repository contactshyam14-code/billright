"""Local web UI: `billright ui`. Runs on 127.0.0.1 only, uses the same loop, policy, arithmetic
check and gates as the command line. Standard library only, no external assets.

Gate G1 in the browser: the approval page shows the exact view text whose SHA-256 the decision
is bound to. The form carries that hash back; if the draft changed in between, the decision is
recorded as defer and nothing is written to the outbox.
"""
from __future__ import annotations

import html
import json
import re
import secrets
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

from . import extract, gate, letter, loop, privacy, tools, viewer
from .config import LOCAL_MODEL_ID, Settings
from .deciders import LocalDecider, RuleDecider
from .errors import Refusal
from .llm import LLMClient, ollama_transport

SAFE_ID = re.compile(r"^[A-Za-z0-9_.-]{1,120}$")
MODES = ("eval", "own")

RULE_LABEL = {
    "duplicate_charge": "Billed twice", "not_on_eob": "Not on your EOB", "units_mismatch": "Extra units",
    "possible_surprise_bill": "Possible surprise bill", "balance_billing": "Billed above your share",
    "total_mismatch": "Total doesn't add up",
}
NEXT_STEPS = {
    "duplicate_charge": "Call the provider's billing office, give them the line number, and ask them to remove the repeated charge.",
    "not_on_eob": "Ask the provider whether they billed your insurer for this service, and ask your insurer whether they received the claim.",
    "units_mismatch": "Ask the billing office for the record showing how many units you received, and to correct the bill to match your EOB.",
    "possible_surprise_bill": "Ask your insurer whether federal surprise-billing protections apply to this emergency charge.",
    "balance_billing": "Ask the billing office why you are asked to pay more than the patient responsibility on your EOB, and to correct it if it's an error.",
    "total_mismatch": "Ask for a corrected statement whose total equals the sum of its lines.",
}
RULE_EXPLAIN = {
    "duplicate_charge": "The same service appears twice on the bill.",
    "not_on_eob": "There is no matching service on the EOB.",
    "units_mismatch": "The bill lists more units than the EOB.",
    "possible_surprise_bill": "An emergency charge exceeds your out-of-network EOB share.",
    "balance_billing": "The bill asks you to pay more than your share on the EOB.",
    "total_mismatch": "The printed total exceeds the sum of the line amounts.",
}
CMS_NSA = "https://www.cms.gov/nosurprises/consumer-protections/what-are-the-new-protections"

EXIT_TEXT = {
    "complete": ("Check finished", "ok", "The submitted lines and stated total were checked."),
    "missing_eob": ("EOB missing", "flag", "Add the insurer’s Explanation of Benefits before comparing charges."),
    "reconciliation_mismatch": ("Stopped by the arithmetic check", "bad",
                                "The AI claimed something the numbers don't support, so BillRight stopped before any letter."),
    "loop_detected": ("Stopped: no progress", "bad", "The decider kept repeating itself, so the loop stopped it."),
    "budget_steps": ("Stopped: step budget", "flag", "The run used its 40-step budget."),
    "budget_tokens": ("Stopped: token budget", "flag", "The run used its token budget."),
    "budget_time": ("Stopped: time budget", "flag", "The run used its 120-second budget."),
    "refused_not_synthetic": ("Refused: not synthetic", "bad", "Evaluation input must be marked synthetic."),
    "refused_path": ("Refused: file location", "bad", "That file is outside the allowed folder."),
    "refused_bad_template": ("Refused: template", "bad", "The CSV doesn't match the template."),
    "refused_out_of_scope": ("Refused: out of scope", "bad", "Disputes about whether care was needed are out of scope."),
    "no_recording": ("Stopped: no recording", "flag", "No recorded model answer for this step."),
    "model_error": ("Stopped: AI not responding", "flag", "The local AI didn't answer in time, so this check stopped safely."),
}

CSS = viewer.CSS + """
header{display:flex;align-items:center;justify-content:space-between;gap:16px;flex-wrap:wrap}
header a{color:#fff;text-decoration:none}nav a{color:#fff;opacity:.9;margin-left:18px;font-weight:500}
nav a:hover,nav a:focus{opacity:1;text-decoration:underline}
.brand{font-size:22px;font-weight:700;letter-spacing:.2px}.brand small{font-weight:400;opacity:.85;margin-left:8px;font-size:14px}
.hero{background:#fff;border:1px solid var(--line);border-radius:12px;padding:22px 24px;margin-bottom:20px}
.hero h1{margin:0 0 6px;font-size:24px}.hero p{margin:0;color:var(--muted);max-width:760px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:16px}
.panel{background:#fff;border:1px solid var(--line);border-radius:12px;padding:18px 20px}
.panel h2{margin:0 0 4px;color:var(--ink);font-size:18px}.panel p.sub{margin:0 0 14px;color:var(--muted);font-size:14px}
label{display:block;font-weight:600;font-size:14px;margin:12px 0 6px}
select,textarea{width:100%;font:inherit;padding:9px 10px;border:1px solid #CBD5E1;border-radius:8px;background:#fff;color:var(--ink)}
select:focus,textarea:focus,button:focus,a.btn:focus{outline:3px solid #99F6E4;outline-offset:1px}
.choices{display:grid;gap:8px}.choice{display:flex;gap:10px;align-items:flex-start;border:1px solid var(--line);border-radius:10px;padding:10px 12px;cursor:pointer}
.choice .pill{color:#fff}.choice input{margin-top:4px}.choice b{display:block}.choice span{color:var(--muted);font-size:13px}
.choice:has(input:checked){border-color:var(--teal);background:#F0FDFA}
button,a.btn{display:inline-block;border:0;border-radius:8px;padding:10px 16px;font:600 15px system-ui,sans-serif;cursor:pointer;text-decoration:none}
.primary{background:var(--teal);color:#fff}.primary:hover{background:#115E59}
.secondary{background:#fff;color:var(--teal);border:1px solid var(--teal)!important}
.approve{background:var(--green);color:#fff}.danger{background:var(--red);color:#fff}
.actions{display:flex;gap:10px;flex-wrap:wrap;margin-top:16px;align-items:center}
.status{display:flex;align-items:center;gap:8px;font-size:13px;color:var(--muted)}
.issue{border:1px solid var(--line);border-left:5px solid var(--amber);border-radius:10px;padding:12px 14px;margin-bottom:10px;background:#fff}
.issue .amt{float:right;font-weight:700;font-size:18px}.issue h3{margin:0 0 4px;font-size:16px}.issue p{margin:0;color:var(--muted);font-size:14px}
.total{display:flex;justify-content:space-between;font-weight:700;font-size:18px;padding:12px 14px;border-radius:10px;background:#FFFBEB;border:1px solid #FDE68A}
pre.view{background:#0F172A;color:#E2E8F0;border-radius:10px;padding:16px;overflow:auto;font:13px/1.5 ui-monospace,Consolas,monospace;max-height:520px}
.hash{font:12px ui-monospace,Consolas,monospace;color:var(--muted);word-break:break-all}
.banner{border-radius:10px;padding:12px 14px;margin:0 0 16px;border:1px solid}
.banner.ok{background:#F0FDF4;border-color:#BBF7D0}.banner.bad{background:#FEF2F2;border-color:#FECACA}.banner.flag{background:#FFFBEB;border-color:#FDE68A}
.banner.info{background:#EEF2FF;border-color:#C7D2FE}
.bar{height:12px;border-radius:999px;background:#E2E8F0;overflow:hidden}.bar>span{display:block;height:100%}
.spinner{display:none;width:16px;height:16px;border:3px solid #CCFBF1;border-top-color:var(--teal);border-radius:50%;animation:s 1s linear infinite}
@keyframes s{to{transform:rotate(360deg)}}form.busy .spinner{display:inline-block}form.busy button[type=submit]{opacity:.6;pointer-events:none}
.sr{position:absolute;left:-9999px}footer{max-width:1100px;margin:0 auto;padding:8px 28px 28px;color:var(--muted);font-size:13px}
@media (prefers-reduced-motion: reduce){.spinner{animation:none}}
body{font-size:16px}main{max-width:1080px}
.hero2{background:linear-gradient(135deg,#0F766E 0%,#115E59 55%,#134E4A 100%);color:#fff;border-radius:18px;padding:36px 34px 30px;
margin-bottom:18px;box-shadow:0 10px 30px rgba(15,118,110,.25)}
.hero2 h1{font-size:36px;line-height:1.15;margin:6px 0 10px;letter-spacing:-.3px}
.eyebrow{text-transform:uppercase;letter-spacing:1.2px;font-size:12px;font-weight:600;opacity:.9;margin:0}
.lead{font-size:17px;max-width:720px;margin:0;opacity:.96}
a.btn.light{background:#fff;color:#0F766E}a.btn.light:hover{background:#F0FDFA}
a.btn.ghost{color:#fff;border:1px solid rgba(255,255,255,.7)}a.btn.ghost:hover{background:rgba(255,255,255,.12)}
.trust{list-style:none;display:flex;flex-wrap:wrap;gap:8px;padding:0;margin:20px 0 0}
.trust li{background:rgba(255,255,255,.14);border:1px solid rgba(255,255,255,.3);padding:6px 12px 6px 30px;border-radius:999px;
font-size:14px;position:relative}
.trust li::before{content:"";position:absolute;left:12px;top:50%;width:10px;height:6px;border-left:2px solid #fff;
border-bottom:2px solid #fff;transform:translateY(-70%) rotate(-45deg)}
.steps{list-style:none;display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;padding:0;margin:0 0 20px}
.steps li{background:#fff;border:1px solid var(--line);border-radius:14px;padding:14px;display:flex;gap:12px;align-items:flex-start}
.steps .n{flex:none;width:30px;height:30px;border-radius:50%;background:#CCFBF1;color:#115E59;font-weight:700;display:grid;place-items:center}
.steps b{display:block}.steps span:not(.n){color:var(--muted);font-size:13px}
.panel{border-radius:14px;box-shadow:0 1px 2px rgba(15,23,42,.04),0 6px 18px rgba(15,23,42,.05)}
.panel.feature{border:2px solid #5EEAD4;padding:22px 24px}
.drop{border:2px dashed #CBD5E1;border-radius:12px;padding:12px 14px;background:#F8FAFC}.drop:hover{border-color:#14B8A6}
.drop label{margin-top:0}input[type=file]{font:inherit;max-width:100%}
h2.section{font-size:19px;color:var(--ink);margin:28px 0 12px}
nav{display:flex;align-items:center;gap:18px;flex-wrap:wrap}nav a{margin:0}
.grid>*{min-width:0}.grid{grid-template-columns:repeat(auto-fit,minmax(min(100%,320px),1fr))}
.review-grid{grid-template-columns:minmax(280px,1fr) minmax(320px,1.4fr)}
.report-title{margin:10px 0 2px;letter-spacing:-.4px;font-size:28px;overflow-wrap:anywhere}
.report-head,.split{display:flex;align-items:center;justify-content:space-between;gap:14px;flex-wrap:wrap}
.report-head{margin-bottom:18px}.report-head p{margin:4px 0;color:var(--muted);font-size:14px}
.report-head .figure{font-size:30px;font-weight:700;line-height:1.2;color:#115e59}
.report-head .figure span{display:block;font-weight:500;font-size:14px}
.scroll{overflow:auto}.scroll:focus-visible{outline:2px solid var(--teal)}
.comparison{font-variant-numeric:tabular-nums}.comparison td,.comparison th{white-space:nowrap;text-align:right;vertical-align:middle}
.comparison th:first-child,.comparison td:first-child{text-align:left}
.comparison tbody th{background:inherit}.comparison small{font-weight:400;color:var(--muted)}
.comparison .attention{background:#fffbeb}.comparison .attention td:last-child{color:#92400e;font-weight:700}
.comparison tfoot td,.comparison tfoot th{background:#f1f5f9;font-weight:600}
.report{margin-top:16px}.report h2{margin-top:0}.report .issue:last-child{margin-bottom:0}
.summary-note{color:var(--muted);font-size:14px;margin:12px 0 0}
.alias{font-size:12px;border-radius:5px;background:#ccfbf1;color:#115e59;padding:3px 6px;margin-left:6px}
.alias.experimental{background:#fef3c7;color:#92400e}
.choice .alias{color:#115e59}.choice .experimental{color:#92400e}
input.total-entry{font:inherit;border:1px solid #94a3b8;border-radius:7px;padding:8px;width:180px;max-width:100%}
textarea,pre.view{white-space:pre-wrap;overflow-wrap:anywhere}
@media(max-width:780px){.review-grid{grid-template-columns:minmax(0,1fr)}.grid{grid-template-columns:minmax(0,1fr)}
header,main,footer{padding:16px}nav{gap:12px;font-size:14px}.panel,.panel.feature{padding:15px}
.report-head .figure{font-size:26px}.brand small{display:none}.steps{grid-template-columns:1fr 1fr}
.steps li{padding:10px;gap:6px}.steps .n{width:23px;height:23px}.steps b{font-size:14px}
.steps span:not(.n){display:none}.hero2{padding:24px 18px}.hero2 h1{font-size:28px}.hero2 .lead{font-size:16px}
.comparison th,.comparison td{padding:7px 6px;font-size:13px}.choice,fieldset{min-width:0}
.drop input{font-size:14px}.hero2 .trust{display:none}}
"""

JS = """
document.querySelectorAll('form[data-busy]').forEach(f=>f.addEventListener('submit',()=>{f.classList.add('busy');
const m=f.querySelector('.busy-msg'); if(m){m.textContent=m.dataset.msg;}}));
document.querySelectorAll('form[data-decide]').forEach(f=>{const r=f.querySelector('textarea');
const upd=()=>{const v=(f.querySelector('input[name=decision]:checked')||{}).value; r.required=(v!=='approve');
f.querySelector('.reason-hint').textContent = v==='approve' ? 'Optional.' : 'Required when you refuse or defer.';};
f.querySelectorAll('input[name=decision]').forEach(i=>i.addEventListener('change',upd)); upd();});
"""


def esc(x) -> str:
    return html.escape(str(x))


def money(x) -> str:
    return f"${Decimal(str(x)):,.2f}"


def comparison_table(end: dict) -> str:
    """Use the immutable arithmetic recorded for this run, never a later upload."""
    rows = []
    total = ""
    attention = {line for issue in end.get("issues", []) for line in issue["bill_lines"]}
    attention.update(x["line"] for x in end.get("disagreements", []))
    for facts in end.get("comparisons", []):
        line = facts["line_id"]
        if line == "TOTAL":
            stated = facts.get("stated_total_due")
            summary = f'Line amounts add up to <b>{money(facts["sum_of_line_amounts_due"])}</b>.'
            if end.get("total_checked") and stated is not None:
                summary += f' Printed total <b>{money(stated)}</b>. Difference <b>{money(facts["difference"])}</b>.'
            else:
                summary += " Printed total unavailable."
            total = f'<p class="summary-note">{summary}</p>'
            continue
        match = facts.get("eob_match")
        if match:
            share = money(match["patient_responsibility"])
            diff = money(facts["difference_bill_minus_eob"])
            source = esc(match["line_id"])
        else:
            share, diff = "No EOB match", "—"
            source = "—"
        cls = ' class="attention"' if line in attention else ""
        rows.append(f'<tr{cls}><th scope="row">{esc(line)} <small>· {esc(facts["code"])}</small></th>'
                    f'<td>{esc(facts["date"])}</td><td>{source}</td><td>{money(facts["you_owe_per_bill"])}</td>'
                    f'<td>{share}</td><td>{diff}</td></tr>')
    if not rows and not total:
        return ""
    return f"""<section class="panel report"><h2>Compare your share</h2>
<p class="sub">Difference is what the bill asks you to pay minus your share on the EOB.
A missing match leaves the difference unknown.</p>
<div class="scroll" tabindex="0" role="region" aria-label="Amounts by bill line">
<table class="comparison"><thead><tr><th scope="col">Bill line · Code</th><th scope="col">Service date</th>
<th scope="col">EOB line</th><th scope="col">Bill asks</th><th scope="col">EOB share</th><th scope="col">Difference</th>
</tr></thead><tbody>{''.join(rows)}</tbody></table></div>{total}</section>"""


def issue_details(issues: list) -> str:
    cards = []
    for i in issues:
        rule = i["rule"]
        where = "Line " + ", ".join(i["bill_lines"]) if i["bill_lines"] else "Statement"
        extra = ""
        if rule == "not_on_eob":
            extra = " The full charge needs verification."
        if rule == "duplicate_charge":
            extra = " The EOB match belongs to an earlier line."
        cards.append(f'<div class="issue"><span class="amt">{money(i["amount"])}</span>'
                     f'<h3>{esc(where)} · {esc(RULE_LABEL[rule])}</h3>'
                     f'<p>{esc(RULE_EXPLAIN[rule])}{extra}</p></div>')
    return "".join(cards)


def next_steps(issues: list) -> str:
    tips = []
    for rule in dict.fromkeys(i["rule"] for i in issues):
        link = (f' <a href="{CMS_NSA}" target="_blank" rel="noopener">CMS guidance</a>'
                if rule == "possible_surprise_bill" else "")
        tips.append(f"<li>{esc(NEXT_STEPS[rule])}{link}</li>")
    return f'<section class="panel"><h2>Questions to ask</h2><ol>{"".join(tips)}</ol></section>'


class App:
    def __init__(self, settings: Settings, ollama_host: str = "http://127.0.0.1:11434", local_transport=None):
        self.s = settings
        self.ollama_host = ollama_host
        self.local_transport = local_transport
        self.token = secrets.token_urlsafe(16)  # simple same-origin check for POST forms

    # ------------------------------------------------------------ helpers
    def page(self, title: str, body: str, status: int = 200):
        doc = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(title)} · BillRight</title>
<style>{CSS}</style></head><body>
<header><a class="brand" href="/">BillRight<small>check your medical bill against your EOB</small></a>
<nav aria-label="Main"><a href="/">Check a bill</a><a href="/results">Results</a><a href="/how">How it works</a><a href="/privacy">Saved files</a></nav></header>
<main id="main">{body}</main>
<footer>Runs only on this computer. Flags are possible issues worth asking about, not medical, legal or financial advice.
BillRight never sends anything: approved letters go to a folder for you to send.</footer>
<script>{JS}</script></body></html>"""
        return status, {"Content-Type": "text/html; charset=utf-8"}, doc.encode("utf-8")

    def redirect(self, to: str):
        return 303, {"Location": to}, b""

    def error(self, status: int, msg: str):
        return self.page("Problem", f'<div class="banner bad"><b>{esc(msg)}</b></div><a class="btn secondary" href="/">Back</a>', status)

    def csrf(self) -> str:
        return f'<input type="hidden" name="token" value="{esc(self.token)}">'

    def case_files(self) -> list[Path]:
        files = sorted((self.s.cases_dir / "dev").glob("*.json")) + sorted((self.s.cases_dir / "failures").glob("*.json"))
        return files  # the held-out set is never offered here: it is sealed for one reported run

    def own_files(self) -> list[Path]:
        return sorted(p for p in self.s.my_bills.glob("*.csv") if p.is_file() and not p.is_symlink())

    def rel(self, p: Path) -> str:
        return p.resolve().relative_to(self.s.root).as_posix()

    def local_ready(self) -> bool:
        if self.local_transport is not None:
            return True
        try:
            from urllib.request import urlopen
            with urlopen(self.ollama_host + "/api/tags", timeout=1.5) as r:  # noqa: S310 - local host
                return any(m.get("name", "").startswith(LOCAL_MODEL_ID) for m in json.loads(r.read()).get("models", []))
        except Exception:
            return False

    def run_dir(self, mode: str, run_id: str) -> Path | None:
        if mode not in MODES or not SAFE_ID.match(run_id):
            return None
        d = (self.s.out(mode) / "runs" / run_id).resolve()
        base = (self.s.out(mode) / "runs").resolve()
        return d if d.parent == base and (d / "trace.jsonl").exists() else None

    @staticmethod
    def events(run_dir: Path) -> list[dict]:
        return [json.loads(l) for l in (run_dir / "trace.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]

    # ------------------------------------------------------------ pages
    def deciders(self, ready: bool) -> str:
        status = viewer._pill("ready" if ready else "offline", "ok" if ready else "neutral")
        return f"""<fieldset class="choices" style="border:0;padding:0;margin:0"><legend><b>Audit method</b></legend>
<label class="choice"><input type="radio" name="decider" value="rules" checked>
<div><b>Rules <span class="alias">Recommended</span></b><span>Checks each amount offline. No model required.</span></div></label>
<label class="choice"><input type="radio" name="decider" value="local" {'' if ready else 'disabled'}>
<div><b>Local AI <span class="alias experimental">Experimental</span> {status}</b>
<span>{esc(LOCAL_MODEL_ID)} finished 0 of 10 held-out sample bills. Use for comparisons only.</span></div></label>
</fieldset>"""

    def home(self, notice: str = ""):
        ready = self.local_ready()
        cases = "".join(f'<option value="{esc(self.rel(p))}"{" selected" if p.stem == "case-dev-011" else ""}>'
                        f'{esc(p.parent.name)} / {esc(p.stem)}</option>'
                        for p in self.case_files())
        own = self.own_files()
        own_opts = "".join(f'<option value="{esc(self.rel(p))}">{esc(p.name)}</option>' for p in own)
        own_panel = (f"""<label for="own">Your bill file in <code>my-bills/</code></label><select id="own" name="path">{own_opts}</select>
{self.deciders(ready)}<div class="actions"><button class="primary" type="submit">Check my bill</button>
<span class="spinner" aria-hidden="true"></span><span class="busy-msg status" data-msg="Checking… keep this tab open."></span></div>"""
                     if own else """<div class="banner info">No bill files yet. Copy the template into <code>my-bills/</code>,
fill it in from your paper bill and EOB (see the guide in <code>templates/OWN-BILL-GUIDE.md</code>), then reload this page.</div>""")
        notice_html = f'<div class="banner ok">{esc(notice)}</div>' if notice else ""
        body = f"""{notice_html}<section class="hero2">
<p class="eyebrow">Private · runs on this computer · free</p>
<h1>Is your medical bill right?</h1>
<p class="lead">Compare the amount you owe with your insurer’s Explanation of Benefits (EOB). See where they differ and decide whether to ask for a review.</p>
<div class="actions"><a class="btn light" href="#try">Try a sample bill</a><a class="btn ghost" href="#upload">Upload my bill</a></div>
<ul class="trust"><li>Local processing</li><li>Line-by-line arithmetic</li><li>Letters stay in your hands</li></ul>
</section>
<ol class="steps" aria-label="How it works">
<li><span class="n">1</span><div><b>Upload</b><span>Your bill and EOB, as text PDFs</span></div></li>
<li><span class="n">2</span><div><b>Read rows</b><span>Local AI for PDFs or a template CSV</span></div></li>
<li><span class="n">3</span><div><b>You confirm</b><span>Check every number against your paper</span></div></li>
<li><span class="n">4</span><div><b>Review</b><span>Compare charges and decide on a letter</span></div></li>
</ol>
<form id="upload" class="panel feature" method="post" action="/upload" enctype="multipart/form-data" data-busy>
<h2>Upload your bill and EOB</h2><p class="sub">Use text PDFs, .txt or the template CSV. Photos and scanned images are unsupported.
BillRight saves copies on this computer. <a href="/privacy">Review or delete saved files</a>.</p>
{self.csrf()}<div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(240px,1fr))">
<div class="drop"><label for="bill">Itemized bill</label><input id="bill" type="file" name="bill" accept=".pdf,.txt,.csv" required></div>
<div class="drop"><label for="eob">Explanation of Benefits <span class="note">(optional if in the same file)</span></label><input id="eob" type="file" name="eob" accept=".pdf,.txt,.csv"></div></div>
<div class="actions"><button class="primary" type="submit" {'' if ready else 'disabled'}>Scan with the local AI</button>
<span class="spinner" aria-hidden="true"></span><span class="busy-msg status" data-msg="Reading your documents… this can take a minute."></span>
<span class="status">{'Local scanning available' if ready else 'Start Ollama with ' + esc(LOCAL_MODEL_ID) + ' to scan PDFs.'}</span></div>
<div class="actions"><button class="secondary" type="submit" formaction="/upload?csv_only=1">Read a template CSV without AI</button></div></form>
<h2 class="section" id="try">Or try it without your own documents</h2>
<div class="grid">
<form class="panel" method="post" action="/run" data-busy><h2>Try a sample bill</h2>
<p class="sub">Fictional records with planted errors. Start with case 011 to compare two charges.</p>{self.csrf()}<input type="hidden" name="source" value="case">
<label for="case">Sample case</label><select id="case" name="path">{cases}</select>{self.deciders(ready)}
<div class="actions"><button class="primary" type="submit">Check this bill</button><span class="spinner" aria-hidden="true"></span>
<span class="busy-msg status" data-msg="Checking… the local AI can take about a minute."></span></div></form>
<form class="panel" method="post" action="/run" data-busy><h2>Check a bill you typed in</h2>
<p class="sub">A filled-in template .csv in <code>my-bills/</code>. Never committed or uploaded.</p>
{self.csrf()}<input type="hidden" name="source" value="mine">{own_panel}</form>
</div>
<form method="post" action="/mine/sample" style="margin-top:12px">{self.csrf()}
<button class="secondary" type="submit">Put a synthetic sample into my-bills/ to try this</button></form>
{self.recent_runs()}"""
        return self.page("Check a bill", body)

    def recent_runs(self) -> str:
        rows = []
        for mode in MODES:
            base = self.s.out(mode) / "runs"
            if base.exists():
                for d in base.iterdir():
                    if (d / "trace.jsonl").exists():
                        rows.append((d.stat().st_mtime, mode, d))
        rows.sort(reverse=True)
        if not rows:
            return ""
        out = ['<h2>Recent checks</h2><div class="scroll"><table><tr><th>When</th><th>Bill</th><th>Method</th><th>Result</th><th></th></tr>']
        for _, mode, d in rows[:8]:
            ev = self.events(d)
            end = next((e for e in reversed(ev) if e["kind"] == "exit"), {})
            start = next((e for e in ev if e["kind"] == "start"), {})
            label, cls, _ = EXIT_TEXT.get(end.get("exit", ""), (end.get("exit", "?"), "neutral", ""))
            if viewer.review_reasons(end):
                label, cls = "Review required", "flag"
            when = d.name[:15].replace("T", " ")
            out.append(f"<tr><td>{esc(when[:4]+'-'+when[4:6]+'-'+when[6:8]+' '+when[9:11]+':'+when[11:13])} UTC</td>"
                       f"<td>{esc(start.get('input', '?'))}{' (yours)' if mode == 'own' else ''}</td>"
                       f"<td>{esc(end.get('decider', start.get('decider', '?')))}</td><td>{viewer._pill(label, cls)}</td>"
                       f'<td><a href="/runs/{mode}/{quote(d.name)}">Open</a></td></tr>')
        out.append("</table></div>")
        return "".join(out)

    def do_run(self, form: dict):
        source, path, decider_name = form.get("source"), form.get("path", ""), form.get("decider", "rules")
        mode = "own" if source == "mine" else "eval"
        allowed = {self.rel(p): p for p in (self.own_files() if mode == "own" else self.case_files())}
        if path not in allowed:
            return self.error(400, "Please choose a file from the list.")
        if decider_name not in ("rules", "local"):
            return self.error(400, "Choose Rules or Local AI.")
        if decider_name == "local":
            if not self.local_ready():
                return self.error(503, "The local AI isn't running. Start Ollama, or choose Rules.")
            decider = LocalDecider(LLMClient("live", transport=self.local_transport or ollama_transport(self.ollama_host)), self.s)
        else:
            decider = RuleDecider()
        r = loop.run(allowed[path], decider, mode=mode, settings=self.s, fallback=RuleDecider())
        (r.run_dir / "run.json").write_text(json.dumps({"input": path, "mode": mode, "decider": decider_name}), encoding="utf-8")
        (r.run_dir / "report.txt").write_text(loop_report(r) + "\n", encoding="utf-8")
        return self.redirect(f"/runs/{mode}/{quote(r.run_dir.name)}")

    def show_run(self, mode: str, run_id: str):
        d = self.run_dir(mode, run_id)
        if not d:
            return self.error(404, "No such check.")
        ev = self.events(d)
        end = next((e for e in reversed(ev) if e["kind"] == "exit"), {})
        start = next((e for e in ev if e["kind"] == "start"), {})
        exit_ = end.get("exit", "unfinished")
        issues = end.get("issues", [])
        reasons = viewer.review_reasons(end)
        ready = exit_ == "complete" and not reasons
        label, cls, explanation = EXIT_TEXT.get(exit_, ("Check incomplete", "flag", "No final result is available."))
        if reasons:
            label, cls, explanation = "Review required", "flag", " ".join(reasons)
        elif not ready:
            explanation += " " + end.get("reason", "")
        elif not issues:
            explanation += " No discrepancies were flagged by these checks."
        banner = f'<div class="banner {cls}" role="status"><b>{esc(label)}.</b> {esc(explanation)}</div>'
        disputed = "".join(
            f'<div class="issue"><span class="amt">{money(x["arithmetic_amount"])}</span>'
            f'<h3>Recheck {esc(x["line"])}</h3><p>Arithmetic suggests '
            f'{esc(RULE_LABEL[x["arithmetic_rule"]].lower())}. The decision did not flag it.</p></div>'
            for x in end.get("disagreements", []))
        action = ""
        if ready and issues:
            action = f"""<form method="post" action="/runs/{mode}/{quote(run_id)}/draft">{self.csrf()}
<button class="primary" type="submit">Review the dispute letter</button></form>"""
        elif not ready:
            action = '<p class="summary-note">Letter unavailable until a new check resolves these questions.</p>'
            if (d / "run.json").exists():
                meta = json.loads((d / "run.json").read_text(encoding="utf-8"))
                if mode == "own" and meta.get("scan") and self.load_scan(meta["scan"]):
                    action += f'<a class="btn secondary" href="/scans/{quote(meta["scan"])}">Review original scan</a>'
                if meta.get("input"):
                    source = "mine" if mode == "own" else "case"
                    action += f"""<form method="post" action="/run">{self.csrf()}
<input type="hidden" name="source" value="{source}"><input type="hidden" name="path" value="{esc(meta['input'])}">
<input type="hidden" name="decider" value="rules"><button class="primary">Run again with rules</button></form>"""
        figure = ""
        if ready and issues:
            total = sum(Decimal(i["amount"]) for i in issues)
            figure = f'<div class="figure"><span>Amount to ask about</span>{money(total)}</div>'
        details = ""
        if disputed or issues:
            heading = "Charges to verify" if ready else "Preliminary findings"
            tips = next_steps(issues) if ready else ""
            details = f"""<div class="grid report"><section><h2>{heading}</h2>
{disputed}{issue_details(issues)}</section>{tips}</div>"""
        body = f"""<a href="/">&larr; Check another bill</a>
<div class="report-head"><div><h1 class="report-title">{esc(start.get('input', run_id))}</h1>
<p>{'Your bill' if mode == 'own' else 'Synthetic case'} · {esc(end.get('decider', '?'))} · {esc(end.get('steps', 0))} steps</p></div>{figure}</div>
{banner}{comparison_table(end)}{details}
<div class="actions">{action}<a class="btn secondary" href="/runs/{mode}/{quote(run_id)}/trace">See every step of the agent</a></div>
<p class="summary-note">These checks depend on the rows supplied. A flagged amount is a question for the provider or insurer, not a guaranteed refund.</p>"""
        return self.page("Result", body)

    def show_trace(self, mode: str, run_id: str):
        d = self.run_dir(mode, run_id)
        if not d:
            return self.error(404, "No such check.")
        target = viewer.render(d)
        return 200, {"Content-Type": "text/html; charset=utf-8"}, target.read_bytes()

    def checked_input(self, mode: str, d: Path) -> tuple[dict, dict]:
        """Do not reuse a successful label from a legacy run or a replaced CSV."""
        if not (d / "run.json").is_file():
            raise ValueError("Run again to verify the original input.")
        meta = json.loads((d / "run.json").read_text(encoding="utf-8"))
        end = next((e for e in reversed(self.events(d)) if e["kind"] == "exit"), {})
        if end.get("exit") != "complete" or not end.get("issues") or viewer.review_reasons(end):
            raise ValueError("A letter requires a finished check with verified issues and no unresolved comparisons.")
        path = self.s.root / meta["input"]
        try:
            case = tools.load_own_bill(path, self.s) if mode == "own" else tools.load_case(path, self.s)
        except (Refusal, OSError, ValueError) as e:
            raise ValueError("The original input is unavailable. Run the check again.") from e
        if loop.case_hash(case) != end["case_hash"]:
            raise ValueError("The bill changed after this check. Run it again before preparing a letter.")
        return case, end

    def make_draft(self, mode: str, run_id: str):
        d = self.run_dir(mode, run_id)
        if not d:
            return self.error(404, "No such check.")
        from .reconcile import Issue
        try:
            case, end = self.checked_input(mode, d)
            issues = [Issue(i["rule"], tuple(i["bill_lines"]), tuple(i["eob_lines"]), Decimal(i["amount"]))
                      for i in end["issues"]]
            draft = letter.draft_letter(case, issues, self.s.out(mode) / "drafts", run_id=run_id)
        except ValueError as e:
            return self.error(409, str(e))
        (self.s.out(mode) / "drafts" / f"{draft['draft_id']}.run").write_text(run_id, encoding="utf-8")
        return self.redirect(f"/drafts/{mode}/{quote(draft['draft_id'])}")

    def load_draft(self, mode: str, draft_id: str) -> dict | None:
        if mode not in MODES or not SAFE_ID.match(draft_id):
            return None
        try:
            return letter.load_draft(self.s.out(mode) / "drafts", draft_id)
        except FileNotFoundError:
            return None

    def show_draft(self, mode: str, draft_id: str):
        draft = self.load_draft(mode, draft_id)
        if not draft:
            return self.error(404, "No such draft.")
        if draft.get("coverage_verified") is not True:
            return self.error(409, "This draft predates the current checks. Run the bill again.")
        view = gate.render_view(draft)
        h = gate.view_hash(view)
        prior = gate.load_approval(self.s.out(mode) / "approvals", draft_id)
        prior_html = ""
        if prior:
            prior_html = f'<div class="banner info">Earlier decision: <b>{esc(prior["decision"])}</b>{" (" + esc(prior["reason"]) + ")" if prior.get("reason") else ""}. You can decide again below.</div>'
            if prior.get("used"):
                return self.decided(mode, draft_id)
        cards = "".join(f'<div class="issue"><span class="amt">{money(i["amount"])}</span><h3>{esc(RULE_LABEL.get(i["rule"], i["rule"]))}</h3>'
                        f'<p>{"Line " + esc(", ".join(i["bill_lines"])) if i["bill_lines"] else "The bill total"}; '
                        f'EOB line {esc(", ".join(i["eob_lines"]) or "none")}</p></div>' for i in draft["issues"])
        body = f"""<a href="/">&larr; Home</a><h1 style="margin:10px 0 4px">Approve this dispute letter?</h1>
<p class="note">Gate G1. Your decision is bound to the exact text in the dark box. If anything in it changes, the approval no longer counts.</p>
{prior_html}<div class="grid review-grid">
<section><h2>In short</h2>{cards}<div class="total"><span>Total in question</span><span>{money(draft['total'])}</span></div>
<form class="panel" style="margin-top:16px" method="post" action="/drafts/{mode}/{quote(draft_id)}/decide" data-decide>
{self.csrf()}<input type="hidden" name="view_hash" value="{esc(h)}">
<fieldset class="choices" style="border:0;padding:0;margin:0"><legend><b>Your decision</b></legend>
<label class="choice"><input type="radio" name="decision" value="approve"><div><b>Approve</b><span>Write the letter to the outbox folder. You send it yourself.</span></div></label>
<label class="choice"><input type="radio" name="decision" value="refuse"><div><b>Refuse</b><span>Nothing is written. Tell BillRight why.</span></div></label>
<label class="choice"><input type="radio" name="decision" value="defer" checked><div><b>Defer</b><span>Decide later, for example after calling your insurer.</span></div></label>
</fieldset><label for="reason">Reason <span class="note reason-hint"></span></label>
<textarea id="reason" name="reason" rows="2" maxlength="500"></textarea>
<div class="actions"><button class="primary" type="submit">Record my decision</button></div></form></section>
<section><h2>Exactly what you are approving</h2><pre class="view" tabindex="0" aria-label="Text being approved">{esc(view)}</pre>
<p class="hash">SHA-256 of this text: {esc(h)}</p></section></div>"""
        return self.page("Approve letter", body)

    def decide(self, mode: str, draft_id: str, form: dict):
        draft = self.load_draft(mode, draft_id)
        if not draft:
            return self.error(404, "No such draft.")
        decision = form.get("decision", "defer")
        reason = form.get("reason", "").strip()[:500]
        run_id_file = self.s.out(mode) / "drafts" / f"{draft_id}.run"
        run_dir = self.run_dir(mode, run_id_file.read_text(encoding="utf-8").strip()) if run_id_file.exists() else None
        prior = gate.load_approval(self.s.out(mode) / "approvals", draft_id)
        if prior and prior.get("used"):
            return self.error(409, "This approval has already been used.")
        if decision == "approve":
            if not run_dir or draft.get("coverage_verified") is not True:
                return self.error(409, "Run the check again before approving this letter.")
            try:
                self.checked_input(mode, run_dir)
            except ValueError as e:
                return self.error(409, str(e))
        rec = gate.record_g1(draft, self.s.out(mode) / "approvals", decision, reason, form.get("view_hash", ""),
                             channel="web")
        if run_dir:
            from .trace import Trace
            t = Trace(run_dir)
            t.event("gate", gate="G1", channel="web", draft_id=draft_id, decision=rec["decision"],
                    reason=rec["reason"], view_hash=rec["view_hash"])
        if rec["decision"] == "approve":
            d = tools.submit_letter(draft_id, self.s, mode)
            if run_dir:
                Trace(run_dir).event("submit", draft_id=draft_id, allowed=d.allowed, reason=d.reason)
            if not d.allowed:
                return self.error(409, d.reason)
        return self.redirect(f"/drafts/{mode}/{quote(draft_id)}/done")

    def decided(self, mode: str, draft_id: str):
        draft = self.load_draft(mode, draft_id)
        rec = gate.load_approval(self.s.out(mode) / "approvals", draft_id) if draft else None
        if not draft or not rec:
            return self.error(404, "No decision recorded.")
        outbox = self.s.out(mode) / "outbox" / f"{draft_id}.txt"
        if rec["decision"] == "approve" and outbox.exists():
            body = f"""<div class="banner ok"><b>Approved.</b> The letter was written to <code>{esc(outbox.relative_to(self.s.root).as_posix())}</code>.
BillRight did not send it: print or email it yourself.</div>
<div class="actions" style="margin-bottom:12px"><a class="btn primary" href="/drafts/{mode}/{quote(draft_id)}/letter.txt" download>Download the letter (.txt)</a>
<a class="btn secondary" href="/">Check another bill</a></div><pre class="view">{esc(draft['letter_text'])}</pre>"""
        else:
            cls = "bad" if rec["decision"] == "refuse" else "flag"
            body = f"""<div class="banner {cls}"><b>Recorded: {esc(rec['decision'])}.</b> {esc(rec.get('reason', ''))} Nothing was written to the outbox.</div>
<div class="actions"><a class="btn secondary" href="/drafts/{mode}/{quote(draft_id)}">Review again</a><a class="btn secondary" href="/">Home</a></div>"""
        return self.page("Decision", body)

    def letter_txt(self, mode: str, draft_id: str):
        if mode not in MODES or not SAFE_ID.match(draft_id):
            return self.error(404, "No such letter.")
        p = self.s.out(mode) / "outbox" / f"{draft_id}.txt"
        draft = self.load_draft(mode, draft_id)
        approval = gate.load_approval(self.s.out(mode) / "approvals", draft_id)
        if not p.is_file() or not draft or not approval or not approval.get("used"):
            return self.error(404, "This letter was not approved.")
        if (approval["decision"] != "approve" or not draft.get("coverage_verified")
                or gate.view_hash(gate.render_view(draft)) != approval.get("view_hash")
                or p.read_text(encoding="utf-8") != draft["letter_text"] + "\n"):
            return self.error(409, "This file could not be verified. Run a fresh check before using it.")
        return 200, {"Content-Type": "text/plain; charset=utf-8",
                     "Content-Disposition": f'attachment; filename="{draft_id}.txt"'}, (draft["letter_text"] + "\n").encode()

    def copy_sample(self):
        # Writes one synthetic file into my-bills/ at the user's request, to try the own-bill flow.
        self.s.my_bills.mkdir(exist_ok=True)
        src = self.s.data / "samples" / "sample-own-bill.csv"
        dst = self.s.my_bills / "sample-own-bill.csv"
        try:
            with dst.open("xb") as f:
                f.write(src.read_bytes())
        except FileExistsError:
            return self.home("A sample CSV already exists. Your existing file has been kept.")
        return self.home("Copied a synthetic sample to my-bills/sample-own-bill.csv. Choose it under 'Check my own bill'.")

    def results(self):
        live, replay = {}, {}
        for p in sorted((self.s.evidence_dir / "eval").glob("eval-*.json")):
            r = json.loads(p.read_text(encoding="utf-8"))
            (replay if r.get("mode", "").startswith("replay") else live)[(r["split"], r["decider"])] = (p, r)
        # a live report wins; a replay is shown only when no live report exists (e.g. an interrupted live run)
        reports = {**replay, **live}
        if not reports:
            return self.page("Results", '<div class="banner info">No evaluation has been saved yet. Run <code>billright eval --split dev</code>.</div>')
        out = ['<h1 style="margin:0 0 6px">How well does it work?</h1><p class="note">Synthetic cases with planted errors. '
               'The rules apply the same logic the cases were built with, so they are the baseline the AI has to beat. '
               'Nothing here says how BillRight does on real bills.</p>']
        for (split, dec), (p, r) in sorted(reports.items()):
            rec = r["recall"]
            comp = r["complete"]
            refused = r.get("claims_refused_by_arithmetic", {}).get("cases", 0)

            def bar(k, n, color):
                pct = 0 if not n else round(100 * k / n)
                return f'<div class="bar" role="img" aria-label="{k} of {n}"><span style="width:{pct}%;background:{color}"></span></div>'
            ci = rec.get("wilson_95")
            out.append(f"""<section class="panel" style="margin:14px 0"><h2>{esc(split)} set · {esc(dec)}
<span class="note" style="font-weight:400">({esc(r.get('model') or 'no model')}, {esc(r['run_at'][:10])}{', replay of recorded run' if r.get('mode', '').startswith('replay') else ''})</span></h2>
<p class="sub">{esc(r['cases'])} cases · <a href="/evidence/{esc(p.name)}">raw JSON</a></p>
<label>Planted issues found: {rec['found']}/{rec['planted']}{f" (95% CI {ci[0]*100:.0f}–{ci[1]*100:.0f}%)" if ci else ''}</label>{bar(rec['found'], rec['planted'], 'var(--teal)')}
<label>Cases finished: {comp['cases']}/{comp['of']}</label>{bar(comp['cases'], comp['of'], 'var(--green)')}
<label>Cases stopped because the AI claimed something the arithmetic didn't support: {refused}/{r['cases']}</label>{bar(refused, r['cases'], 'var(--red)')}
</section>""")
        return self.page("Results", "".join(out))

    def evidence_json(self, name: str):
        if not SAFE_ID.match(name) or not name.endswith(".json"):
            return self.error(404, "Not found.")
        p = self.s.evidence_dir / "eval" / name
        if not p.exists():
            return self.error(404, "Not found.")
        return 200, {"Content-Type": "application/json; charset=utf-8"}, p.read_bytes()

    def how(self):
        steps = [("Observe", "Load the bill and EOB. Refuse anything outside the allowed folder or not in the template."),
                 ("Decide", "The decider (rules or the local AI) proposes one tool call."),
                 ("Act", "Code checks the permission policy, runs the tool, and recomputes every claimed amount."),
                 ("Record", "Every step, refusal and check goes into the trace."),
                 ("Stop", "Code decides: all lines done, a budget used, no progress, or a claim the arithmetic rejects."),
                 ("You approve", "A letter is only written to the outbox after you approve the exact text, bound by its SHA-256.")]
        lis = "".join(f'<div class="issue" style="border-left-color:var(--teal)"><h3>{i}. {esc(a)}</h3><p>{esc(b)}</p></div>'
                      for i, (a, b) in enumerate(steps, 1))
        return self.page("How it works", f'<h1 style="margin:0 0 12px">How BillRight works</h1>{lis}')

    # ------------------------------------------------------------ upload and scan (gate G0)
    def scans_dir(self) -> Path:
        return self.s.out("own") / "scans"

    def load_scan(self, scan_id: str) -> dict | None:
        if not SAFE_ID.match(scan_id):
            return None
        p = self.scans_dir() / f"{scan_id}.json"
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    @staticmethod
    def rows_hash(rows: list[dict]) -> str:
        return gate.sha256(json.dumps(rows, sort_keys=True, ensure_ascii=False))

    def upload(self, form: dict, files: dict, csv_only: bool = False):
        from datetime import datetime, timezone
        got = [(k, files[k]) for k in ("bill", "eob") if k in files and files[k][1]]
        if not got:
            return self.error(400, "Choose at least one file.")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        scan_id = f"scan-{stamp}-{secrets.token_hex(3)}"
        uploads = self.s.my_bills / "uploads"
        texts, names = [], []
        for field, (filename, data) in got:
            safe = re.sub(r"[^A-Za-z0-9_.-]", "_", Path(filename or field).name)[:80] or field
            try:
                texts.append(f"=== {field.upper()}: {safe} ===\n" + extract.document_text(safe, data))
            except extract.ScanError as e:
                return self.error(400, f"{safe}: {e}")
            names.append(safe)
        text = "\n\n".join(texts)
        rows = extract.template_rows(texts[0].split("\n", 1)[1]) if len(texts) == 1 else None
        method, tokens = "template", 0
        if rows is None:
            if csv_only:
                return self.error(400, "Upload a single filled template CSV with both bill and EOB rows.")
            if not self.local_ready():
                return self.error(400, "That file isn't in the template format, and the local AI isn't running to read it.")
            # reading a document is not an audit step, so it gets its own, longer timeout
            client = LLMClient("live", transport=self.local_transport or ollama_transport(self.ollama_host, timeout=600))
            try:
                rows, usage = extract.ai_rows(text, client)
            except extract.ScanError as e:
                return self.error(422, str(e))
            except (OSError, ValueError):
                return self.error(503, "Local scanning failed. Check Ollama or use a template CSV.")
            method, tokens = f"local AI ({LOCAL_MODEL_ID})", usage["tokens"]
        if not rows or len(rows) > 500:
            return self.error(422, "Provide between 1 and 500 rows for review. No partial scan was saved.")
        uploads.mkdir(parents=True, exist_ok=True)
        for (field, (_, data)), safe in zip(got, names):
            (uploads / f"{scan_id}-{field}-{safe}").write_bytes(data)
        scan = {"scan_id": scan_id, "files": names, "method": method, "tokens": tokens, "text": text, "rows": rows,
                "created": stamp}
        self.scans_dir().mkdir(parents=True, exist_ok=True)
        (self.scans_dir() / f"{scan_id}.json").write_text(json.dumps(scan, indent=1), encoding="utf-8")
        return self.redirect(f"/scans/{scan_id}")

    def show_scan(self, scan_id: str, rows: list[dict] | None = None, errors: str = "", status: int = 200):
        scan = self.load_scan(scan_id)
        if not scan:
            return self.error(404, "No such scan.")
        rows = rows if rows is not None else scan["rows"]
        problems = extract.check_rows(rows, scan["text"])
        n_block = sum(1 for ps in problems for x in ps if extract.blocking(x))
        n_warn = sum(1 for ps in problems for x in ps if not extract.blocking(x))
        cols = [c for c in tools.OWN_BILL_COLUMNS if c not in ("note", "description")]
        head = "".join(f"<th>{esc(c.replace('_', ' '))}</th>" for c in cols) + "<th>Remove</th><th>Checks</th>"
        body_rows = []
        for i, (r, ps) in enumerate(zip(rows, problems)):
            style = ' style="background:#FEF2F2"' if any(extract.blocking(x) for x in ps) else (' style="background:#FFFBEB"' if ps else "")
            cells = "".join(f'<td><input aria-label="row {i + 1} {esc(c)}" name="r{i}_{c}" value="{esc(r.get(c, ""))}" '
                            f'style="width:100%;min-width:{"110px" if c in ("date", "network", "place_of_service") else "70px"};font:13px ui-monospace,Consolas,monospace;border:1px solid #CBD5E1;border-radius:6px;padding:4px"></td>'
                            for c in cols)
            hidden = f'<input type="hidden" name="r{i}_description" value="{esc(r.get("description", ""))}">'
            msg = "<br>".join(esc(x) for x in ps) or viewer._pill("ok", "ok")
            body_rows.append(f'<tr{style}>{cells}<td>{hidden}<input type="checkbox" name="r{i}_delete" aria-label="remove row {i + 1}"></td>'
                             f'<td class="note" style="min-width:180px">{msg}</td></tr>')
        err = f'<div class="banner bad">{esc(errors)}</div>' if errors else ""
        total_input = ""
        if not any(r.get("source", "").lower() == "bill_total" for r in rows):
            err += ('<div class="banner flag"><b>No bill total was read.</b> Enter the amount printed on the bill below. '
                    'If you skip it, the check will be partial and a letter will be unavailable.</div>')
            total_input = ('<label for="add_total">Printed total due (optional)</label>'
                           '<input id="add_total" name="add_total" class="total-entry" inputmode="decimal" placeholder="0.00">')
        if not any(r.get("source", "").lower() == "eob" for r in rows):
            err += '<div class="banner flag"><b>EOB missing.</b> Include the EOB to compare charges.</div>'
        summary = (f'<div class="banner {"bad" if n_block else ("flag" if n_warn else "ok")}">'
                   f'<b>{len(rows)} rows read by {esc(scan["method"])}.</b> '
                   + (f"{n_block} problem(s) must be fixed before the audit. " if n_block else "")
                   + (f"{n_warn} warning(s): a number not found in your document, or EOB arithmetic that doesn't add up. Check those against your paper. " if n_warn else "")
                   + ("" if (n_block or n_warn) else "No format warnings. Check every row against the original.") + "</div>")
        ready = self.local_ready()
        body = f"""<a href="/">&larr; Home</a><h1 style="margin:10px 0 4px">Check what was read from your documents</h1>
<p class="note">Gate G0. The AI can misread or invent numbers, so nothing is audited until you confirm these rows.
Edit any cell, remove rows that aren't service lines, then confirm.</p>{err}{summary}
<form method="post" action="/scans/{esc(scan_id)}/confirm" data-busy>{self.csrf()}
<input type="hidden" name="n" value="{len(rows)}"><input type="hidden" name="shown_hash" value="{esc(self.rows_hash(rows))}">
<input type="hidden" name="source_hash" value="{esc(self.rows_hash(scan['rows']))}">
<div style="overflow:auto"><table><tr>{head}</tr>{''.join(body_rows)}</table></div>{total_input}
<div class="grid" style="margin-top:16px">
<div class="panel">{self.deciders(ready)}
<label class="choice" style="margin-top:12px"><input type="checkbox" name="confirmed" value="yes" required>
<div><b>I compared these rows with my paper bill and EOB.</b><span>Your confirmation is recorded with a hash of the rows.</span></div></label>
<div class="actions"><button class="primary" type="submit">Confirm and check my bill</button><span class="spinner" aria-hidden="true"></span>
<span class="busy-msg status" data-msg="Checking…"></span></div></div>
<div class="panel"><h2>Text read from your files</h2><pre class="view" style="max-height:320px" tabindex="0">{esc(scan['text'])}</pre></div></div></form>"""
        return self.page("Check the scan", body, status)

    def confirm_scan(self, scan_id: str, form: dict):
        scan = self.load_scan(scan_id)
        if not scan:
            return self.error(404, "No such scan.")
        try:
            n = int(form.get("n", "0"))
        except ValueError:
            return self.error(400, "Bad form.")
        if form.get("source_hash", form.get("shown_hash")) != self.rows_hash(scan["rows"]):
            return self.error(409, "The scan changed. Reload it and review the rows again.")
        if not 1 <= n <= 500:
            return self.error(400, "Review between 1 and 500 rows. Upload the document again.")
        rows = []
        for i in range(n):
            if form.get(f"r{i}_delete"):
                continue
            rows.append({c: form.get(f"r{i}_{c}", "").strip() for c in tools.OWN_BILL_COLUMNS})
        added = form.get("add_total", "").strip()
        if added:
            total = dict.fromkeys(tools.OWN_BILL_COLUMNS, "")
            total.update(source="bill_total", you_owe=added)
            rows.append(total)
        if len(rows) > 500 or sum(r["source"].lower() == "bill_total" for r in rows) > 1:
            return self.error(400, "Include only one printed total and no more than 500 rows.")
        if form.get("confirmed") != "yes":
            return self.show_scan(scan_id, rows, "Tick the box to confirm you checked the rows against your documents.", 400)
        problems = extract.check_rows(rows, scan["text"])
        blockers = [f"row {i + 1}: {x}" for i, ps in enumerate(problems) for x in ps if extract.blocking(x)]
        if blockers:
            return self.show_scan(scan_id, rows, "Fix these first: " + "; ".join(blockers[:6]), 400)
        if not any(r["source"].lower() == "bill" for r in rows):
            return self.show_scan(scan_id, rows, "At least one bill row is needed.", 400)
        method = form.get("decider", "rules")
        if method not in ("rules", "local"):
            return self.error(400, "Choose Rules or Local AI.")
        if method == "local" and not self.local_ready():
            return self.show_scan(scan_id, rows, "Local AI is unavailable. Choose Rules or restart Ollama.", 503)
        csv_path = self.s.my_bills / f"{scan_id}.csv"
        csv_path.write_text("# Confirmed by you in BillRight (gate G0)\n" + extract.rows_to_csv(rows), encoding="utf-8")
        edits = sum(1 for a, b in zip(scan["rows"], rows) for c in tools.OWN_BILL_COLUMNS if (a.get(c, "") or "") != (b.get(c, "") or ""))
        warnings = [f"row {i + 1}: {x}" for i, ps in enumerate(problems) for x in ps]
        g0 = {"gate": "G0", "scan_id": scan_id, "shown_hash": form.get("shown_hash", ""), "confirmed_hash": self.rows_hash(rows),
              "rows": len(rows), "cells_changed_from_scan": edits, "printed_total_added": bool(added),
              "warnings_accepted": warnings, "method": scan["method"],
              "decided_at": gate.now()}
        (self.s.out("own") / "approvals").mkdir(parents=True, exist_ok=True)
        (self.s.out("own") / "approvals" / f"{scan_id}.json").write_text(json.dumps(g0, indent=2), encoding="utf-8")
        decider = (LocalDecider(LLMClient("live", transport=self.local_transport or ollama_transport(self.ollama_host)), self.s)
                   if method == "local" else RuleDecider())
        r = loop.run(csv_path, decider, mode="own", settings=self.s, fallback=RuleDecider())
        from .trace import Trace
        Trace(r.run_dir).event("gate", gate="G0", decision="confirmed", reason=f"{len(rows)} rows, {edits} cell(s) edited, "
                               f"{len(warnings)} warning(s) accepted", view_hash=g0["confirmed_hash"])
        (r.run_dir / "run.json").write_text(json.dumps({"input": self.rel(csv_path), "mode": "own",
                                                        "decider": getattr(decider, "name", "?"), "scan": scan_id}), encoding="utf-8")
        (r.run_dir / "report.txt").write_text(loop_report(r) + "\n", encoding="utf-8")
        return self.redirect(f"/runs/own/{quote(r.run_dir.name)}")

    # ------------------------------------------------------------ router
    def handle(self, method: str, raw_path: str, form: dict | None = None, files: dict | None = None):
        parsed = urlparse(raw_path)
        path = parsed.path.rstrip("/") or "/"
        parts = [p for p in path.split("/") if p]
        form = form or {}
        if method == "POST" and form.get("token") != self.token:
            return self.error(403, "This form has expired. Reload the page and try again.")
        try:
            if path in ("/privacy", "/privacy/review", "/privacy/delete"):
                return privacy.handle(self, method, path, form)
            if method == "GET" and path == "/":
                return self.home()
            if method == "GET" and path == "/results":
                return self.results()
            if method == "GET" and path == "/how":
                return self.how()
            if method == "GET" and len(parts) == 2 and parts[0] == "evidence":
                return self.evidence_json(parts[1])
            if method == "POST" and path == "/run":
                return self.do_run(form)
            if method == "POST" and path == "/upload":
                return self.upload(form, files or {}, csv_only="csv_only=1" in parsed.query)
            if len(parts) >= 2 and parts[0] == "scans":
                if method == "GET" and len(parts) == 2:
                    return self.show_scan(parts[1])
                if method == "POST" and parts[2:] == ["confirm"]:
                    return self.confirm_scan(parts[1], form)
            if method == "POST" and path == "/mine/sample":
                return self.copy_sample()
            if len(parts) >= 3 and parts[0] == "runs":
                mode, rid = parts[1], parts[2]
                if method == "GET" and len(parts) == 3:
                    return self.show_run(mode, rid)
                if method == "GET" and parts[3:] == ["trace"]:
                    return self.show_trace(mode, rid)
                if method == "POST" and parts[3:] == ["draft"]:
                    return self.make_draft(mode, rid)
            if len(parts) >= 3 and parts[0] == "drafts":
                mode, did = parts[1], parts[2]
                if method == "GET" and len(parts) == 3:
                    return self.show_draft(mode, did)
                if method == "POST" and parts[3:] == ["decide"]:
                    return self.decide(mode, did, form)
                if method == "GET" and parts[3:] == ["done"]:
                    return self.decided(mode, did)
                if method == "GET" and parts[3:] == ["letter.txt"]:
                    return self.letter_txt(mode, did)
        except Exception as e:  # show a readable error instead of a dropped connection
            return self.error(500, f"Something went wrong: {type(e).__name__}: {e}")
        return self.error(404, "Page not found.")


def loop_report(r) -> str:
    from .cli import _report
    return _report(r)


def make_server(app: App, port: int = 8765) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def _send(self, result):
            status, headers, body = result
            self.send_response(status)
            headers = {"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; "
                                                  "script-src 'unsafe-inline'; form-action 'self'; img-src 'self'",
                       "Cache-Control": "no-store", "X-Frame-Options": "DENY",
                       "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", **headers}
            for k, v in headers.items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self._send(app.handle("GET", self.path))

        def do_POST(self):
            ctype = self.headers.get("Content-Type") or ""
            length = int(self.headers.get("Content-Length") or 0)
            if ctype.startswith("multipart/form-data"):
                if length > 10_000_000:
                    self._send(app.error(413, "Files are too large (10 MB limit)."))
                    return
                form, files = parse_multipart(ctype, self.rfile.read(length))
                self._send(app.handle("POST", self.path, form, files))
                return
            if not 0 < length <= 2_000_000:
                self._send(app.error(413, "The form is empty or too large. No partial rows were processed."))
                return
            data = parse_qs(self.rfile.read(length).decode("utf-8", "replace"))
            self._send(app.handle("POST", self.path, {k: v[0] for k, v in data.items()}))

        def log_message(self, fmt, *args):
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def parse_multipart(content_type: str, body: bytes) -> tuple[dict, dict]:
    """Parse a multipart/form-data body with the standard library email parser."""
    from email.parser import BytesParser
    from email.policy import HTTP
    msg = BytesParser(policy=HTTP).parsebytes(b"Content-Type: " + content_type.encode("latin-1") + b"\r\n\r\n" + body)
    form, files = {}, {}
    for part in msg.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if not name:
            continue
        filename = part.get_filename()
        payload = part.get_payload(decode=True) or b""
        if filename is not None:
            files[name] = (filename, payload)
        else:
            form[name] = payload.decode("utf-8", "replace")
    return form, files
