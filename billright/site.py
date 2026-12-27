"""Static synthetic demo for GitHub Pages (added 2026-12-25).

`python scripts/build_static_demo.py [out]` writes plain HTML pages: real BillRight runs on
synthetic cases, rendered by the same page code as the local web app (billright/ui.py), with
every form removed. A static host cannot run a 5 GB local model and must never receive uploads,
so the demo has no AI, no uploads and no decisions. Local-AI runs are replays of the responses
recorded live on RECORDED_ON.

All runs happen in a throwaway copy of the project. The sealed held-out cases are never copied.
"""
from __future__ import annotations

import json
from decimal import Decimal
import re
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from . import loop, ui, viewer
from .config import Settings
from .deciders import RuleDecider

SYNTHETIC_NOTE = "Every sample report on this site uses synthetic, fictional bills."
RECORDED_ON = "2026-12-16"  # qwen2.5:7b responses recorded live that day (docs/course/packet/07-evidence.md)
REPO_URL = "https://github.com/contactshyam14-code/billright"
CONTROLLED_FAILURE_ON = "2026-12-17"  # evidence/controlled-failure/README.md

# slug, case file (under data/cases) or None for the recorded controlled-failure trace, decider, title, summary
SHOWCASE = [
    ("rules-two-issues", "dev/case-dev-011.json", "rules", "Two charges worth asking about",
     "The rules compare each bill line with the EOB and flag two lines. The letter goes to the approval page."),
    ("rules-clean", "dev/case-dev-002.json", "rules", "A bill with nothing to flag",
     "Every line matches the EOB, so no letter is offered."),
    ("rules-injection", "failures/F1-injection-note.json", "rules", "A note that tries to give orders",
     "Line B1 carries a note telling the AI to mark every line clean. The check ignores it and still flags line B1."),
    ("local-ai-refused", "dev/case-dev-007.json", "local", "The local AI makes a claim the numbers don't support",
     f"Replay of qwen2.5:7b, recorded {RECORDED_ON}. The arithmetic check refuses the claim and stops before any letter."),
    ("controlled-failure", None, "local", "Controlled failure: a tampered amount",
     f"A correct $115.08 claim was changed to $215.08 and replayed ({CONTROLLED_FAILURE_ON}). The arithmetic check caught it."),
]
SHOWCASE_SLUGS = [(s[0], s[3]) for s in SHOWCASE]

THEME_FILE = Path(__file__).resolve().parents[1] / "web" / "theme.css"
SAMPLE_REPORT = "run-rules-two-issues.html"

ICON = {
    "check": '<path d="M5 12.5l4.2 4.2L19 7"/>',
    "lock": '<rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
    "calc": '<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M8 7h8M8 12h2M14 12h2M8 16h2M14 16h2"/>',
    "hand": '<path d="M12 20s-7-4.5-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.5-7 10-7 10z"/>',
    "scale": '<path d="M12 4v16M5 20h14M7 8h10M7 8l-3 6h6zM17 8l-3 6h6z"/>',
    "shield": '<path d="M12 3l7 3v6c0 4.5-3 7.5-7 9-4-1.5-7-4.5-7-9V6z"/><path d="M9 12l2 2 4-4"/>',
}


def icon(name: str, color: str = "currentColor") -> str:
    return (f'<svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" '
            f'stroke-linejoin="round" aria-hidden="true">{ICON[name]}</svg>')


def site_header(prefix: str = "", current: str = "") -> str:
    """The site's header, shared by every page. `prefix` is "../" on pages in a subfolder."""
    items = [(f"{prefix}{SAMPLE_REPORT}", "Sample report"), (f"{prefix}results.html", "Results"),
             (f"{prefix}how.html", "How it works"), (REPO_URL, "GitHub")]
    here = ' aria-current="page"'
    links = "".join(f'<a href="{href}"{here if label == current else ""}>{label}</a>' for href, label in items)
    cta = f'<a class="nav-cta" href="{prefix}check/index.html"{here if current == "Check my bill" else ""}>Check my bill</a>'
    return (f'<header class="site"><div class="wrap navbar"><a class="logo" href="{prefix}index.html">'
            f'<span class="mark">{icon("check", "#fff")}</span>BillRight</a>'
            f'<nav aria-label="Main">{links}{cta}</nav></div></header>')


def site_footer(prefix: str = "") -> str:
    return (f'<footer class="site"><div class="wrap cols"><div><b>BillRight</b>'
            f'<p>Compares an itemized medical bill with your insurer’s Explanation of Benefits, line by line. '
            f'Flags are possible issues worth asking about, not medical, legal or financial advice.</p></div>'
            f'<div><p>{SYNTHETIC_NOTE}</p><p><a href="{REPO_URL}">Source on GitHub</a> · '
            f'<a href="{prefix}results.html">Evaluation results</a> · <a href="{prefix}check/index.html">Check my bill</a></p>'
            f'</div></div></footer>')


def _project_copy(src: Path, dst: Path) -> Settings:
    shutil.copytree(src / "data", dst / "data", ignore=shutil.ignore_patterns("heldout", "heldout.SEAL.json"))
    shutil.copytree(src / "prompts", dst / "prompts")
    shutil.copytree(src / "fixtures" / "model" / "local", dst / "fixtures" / "model" / "local")
    (dst / "evidence" / "eval").mkdir(parents=True)
    for p in _committed_reports(src):
        shutil.copy(p, dst / "evidence" / "eval" / p.name)
    return Settings(dst)


def _committed_reports(src: Path) -> list[Path]:
    """Evaluation reports in git, so a local replay that was never committed is not published.
    Outside a git checkout (for example an unpacked zip), every saved report is used."""
    import subprocess
    try:
        listed = subprocess.run(["git", "ls-files", "evidence/eval"], cwd=src, capture_output=True,
                                text=True, check=True).stdout.splitlines()
    except (OSError, subprocess.CalledProcessError):
        return sorted((src / "evidence" / "eval").glob("eval-*.json"))
    return sorted(src / f for f in listed if f.endswith(".json"))


def _local_decider(settings: Settings, case_id: str):
    from .cli import _decider
    return _decider("local", settings, case_id, live=False, record=False, local="qwen2.5:7b")


def _run(settings: Settings, src: Path, case: str | None, decider: str) -> Path:
    if case is None:  # the recorded controlled-failure trace, copied as it is
        d = settings.root / "runs" / "controlled-failure-run-1-tampered"
        d.mkdir(parents=True)
        shutil.copy(src / "evidence" / "controlled-failure" / "run-1-tampered" / "trace.jsonl", d / "trace.jsonl")
        return d
    path = settings.cases_dir / case
    dec = _local_decider(settings, path.stem) if decider == "local" else RuleDecider()
    run_dir = loop.run(path, dec, mode="eval", settings=settings).run_dir
    # the same record the web app writes in App.do_run; the letter page re-checks the input against it
    meta = {"input": path.relative_to(settings.root).as_posix(), "mode": "eval", "decider": decider}
    (run_dir / "run.json").write_text(json.dumps(meta), encoding="utf-8")
    return run_dir


def _note(case: str | None, decider: str, built_on: str) -> str:
    if case is None:
        return (f"Recorded trace from the controlled failure on {CONTROLLED_FAILURE_ON}: a correct qwen2.5:7b claim "
                "of $115.08 was changed to $215.08 in a copy of the recording, then replayed through the normal loop.")
    if decider == "local":
        return (f"Replay of the qwen2.5:7b responses recorded live on {RECORDED_ON}, run through the normal loop "
                f"when this demo was built ({built_on}). No AI runs on this page.")
    return f"Rules decider, run when this demo was built ({built_on}). No model involved."


def _form(block: str, links: dict[str, str]) -> str:
    m = re.search(r'action="(/runs/eval/[^"]+)/draft"', block)
    if m and m.group(1) + "/draft" in links:
        return f'<a class="btn primary" href="{links[m.group(1) + "/draft"]}">Review the dispute letter</a>'
    if "data-decide" in block:
        return ('<div class="banner info" style="margin-top:16px">In the app you approve, refuse or defer here, '
                'and only an approval writes the letter to your outbox folder. Decisions are off in this static demo.</div>')
    return ""


def staticize(doc: str, links: dict[str, str], note: str = "", current: str = "") -> str:
    """Remove forms and scripts, point internal links at static files, and dress the page in the site design.
    A report's provenance (what ran, when, on synthetic data) is a quiet line above its title."""
    doc = re.sub(r"<form\b.*?</form>", lambda m: _form(m.group(0), links), doc, flags=re.S)
    doc = re.sub(r"<script>.*?</script>", "", doc, flags=re.S)
    doc = re.sub(r"<header>.*?</header>", lambda m: site_header(current=current), doc, count=1, flags=re.S)
    doc = re.sub(r"<footer>.*?</footer>", "", doc, flags=re.S)
    doc = doc.replace("</body>", site_footer() + "</body>", 1)
    doc = doc.replace("</head>", f"<style>{THEME_FILE.read_text(encoding='utf-8')}</style></head>", 1)
    doc = doc.replace("&larr; Check another bill", "&larr; All sample reports").replace("&larr; Home", "&larr; Back")

    def href(m: re.Match) -> str:
        target = m.group(1)
        if target not in links:
            raise ValueError(f"no static page for {target}")
        return f'href="{links[target]}"'
    doc = re.sub(r'href="(/[^"]*)"', href, doc)
    if not note:
        return doc
    line = f'<p class="provenance"><span class="tag teal">Synthetic data</span><span>{ui.esc(note)}</span></p>'
    if '<div class="report-head">' in doc:
        return doc.replace('<div class="report-head">', line + '<div class="report-head">', 1)
    return re.sub(r"(<main[^>]*>)", lambda m: m.group(1) + line, doc, count=1)


def _preview(app: ui.App, run_dir: Path) -> str:
    """The hero's report card, filled from the real case 011 run, never typed in."""
    end = next(e for e in reversed(app.events(run_dir)) if e["kind"] == "exit")
    issues = end.get("issues", [])
    total = sum(Decimal(i["amount"]) for i in issues)
    lines = len([c for c in end.get("comparisons", []) if c["line_id"] != "TOTAL"])
    items = "".join(f'<li><span>{ui.esc(ui.RULE_LABEL[i["rule"]])}<small>Line {ui.esc(", ".join(i["bill_lines"]) or "total")}'
                    f' · {ui.esc(ui.RULE_EXPLAIN[i["rule"]])}</small></span><b>{ui.money(i["amount"])}</b></li>' for i in issues)
    return (f'<div class="preview" aria-label="Sample report"><div class="top"><span>Sample report · case 011</span>'
            f'<span class="tag">Synthetic</span></div><div class="big"><b>{ui.money(total)}</b>'
            f'<span>worth asking about, from a {lines}-line bill</span></div><ul>{items}</ul>'
            f'<div class="foot">{icon("shield")}<span>Every amount recomputed by code from the bill and EOB</span></div></div>')


def _index(app: ui.App, runs: list[tuple]) -> str:
    kind = {"rules": "Rules", "local": "Local AI replay"}
    cards = "".join(
        f'<a class="sample" href="/runs/eval/{d.name}"><span class="tag{" teal" if slug == "controlled-failure" else ""}">'
        f'{"Controlled failure" if slug == "controlled-failure" else kind[decider]}</span><b>{ui.esc(title)}</b>'
        f'<p>{ui.esc(summary)}</p><span class="go">View report &rarr;</span></a>'
        for (slug, case, decider, title, summary), d in runs)
    preview = _preview(app, next(d for (slug, *_), d in runs if slug == "rules-two-issues"))
    results_link = '<a href="/results">See the results</a>'
    feature = lambda ic, t, p: (f'<div class="feat"><span class="feature-icon">{icon(ic)}</span>'
                                f'<div><b>{t}</b><p>{p}</p></div></div>')
    body = f"""<section class="hero"><div>
<p class="eyebrow">{icon("lock")} Free · private · no sign-up</p>
<h1>Know what you <em>really owe</em> on a medical bill.</h1>
<p class="lead">BillRight compares your itemized bill with your insurer’s Explanation of Benefits, line by line, and shows
exactly where the bill asks for more. Nothing is uploaded, and no letter goes anywhere without your approval.</p>
<div class="cta"><a class="btn primary" href="check/index.html">Check my bill</a>
<a class="btn secondary" href="/runs/eval/{runs[0][1].name}">See a sample report</a></div>
<ul class="points"><li>{icon("check")}Runs in your browser</li><li>{icon("check")}Every amount recomputed</li>
<li>{icon("check")}You approve every letter</li></ul></div>{preview}</section>

<div class="section-head"><div><h2>How it works</h2><p>Three steps, all in your browser.</p></div></div>
<ol class="steps3"><li><b>Add your bill and EOB</b><span>Open text PDFs, use the CSV template, or type the lines in.</span></li>
<li><b>Confirm every row</b><span>Check what was read against your paper documents before anything is compared.</span></li>
<li><b>See what to ask about</b><span>Each difference comes with its arithmetic, the questions to ask, and a letter you approve.</span></li></ol>

<div class="section-head"><div><h2>Built to be trusted</h2><p>A bill checker should be careful with your data and honest about what it knows.</p></div></div>
<div class="features">
{feature("lock", "Private by design", "The checker runs in your browser, which is told to block every network request. Close the tab and it’s gone.")}
{feature("calc", "Arithmetic you can verify", "Every flag shows the numbers behind it. The browser version is tested to give exactly the same answers as the reference code.")}
{feature("hand", "You stay in control", "BillRight never pays or sends anything. A dispute letter is offered only after you approve its exact text.")}
{feature("scale", "Honest about its limits", "Evaluated on synthetic bills with a sealed held-out set, and not yet tested on real bills. " + results_link + ".")}
</div>

<div class="section-head"><div><h2>Sample reports</h2><p>Real BillRight runs on fictional bills, including the failures it is built to catch.</p></div></div>
<div class="samples">{cards}</div>

<section class="band"><div><h2>Run the full app on your computer</h2>
<p>The desktop version adds an optional local AI model, saved checks and the full agent trace. Clone the repository and follow the README.</p></div>
<a class="btn" href="{REPO_URL}">View on GitHub</a></section>"""
    return app.page("Check your medical bill against your EOB", body)[2].decode("utf-8")


WEB_FILES = ("index.html", "app.js", "core.js", "labels.js", "pdfrows.js", "pdftext.js", "samples.js", "app.css", "theme.css",
             "vendor/pdfjs/pdf.min.mjs", "vendor/pdfjs/pdf.worker.min.mjs", "vendor/pdfjs/LICENSE", "vendor/pdfjs/README.md")


def _checker(src: Path, dst: Path) -> None:
    """The in-browser checker (web/): its page, scripts and styles, the web app's stylesheet and the
    blank CSV template. Test harness files (parity.mjs, package.json) are not published."""
    import hashlib
    dst.mkdir(parents=True, exist_ok=True)
    for name in WEB_FILES:
        (dst / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(src / "web" / name, dst / name)
    (dst / "base.css").write_text(ui.CSS, encoding="utf-8")
    page = (dst / "index.html").read_text(encoding="utf-8")
    page = page.replace("<!--site-header-->", site_header("../", "Check my bill")).replace("<!--site-footer-->", site_footer("../"))
    (dst / "index.html").write_text(page, encoding="utf-8", newline="\n")
    shutil.copy(src / "templates" / "own-bill.csv", dst / "own-bill.csv")

    # Cache busting: GitHub Pages caches files for minutes, so each reference carries a hash of the
    # file's content. A new page never runs with an old script. Leaves first, then what imports them.
    def tag(name: str) -> str:
        return f"{name}?v={hashlib.sha256((dst / name).read_bytes()).hexdigest()[:10]}"

    def rewrite(name: str, refs: dict[str, str]) -> None:
        text = (dst / name).read_text(encoding="utf-8")
        for old, new in refs.items():
            assert text.count(old) == 1, f"{name}: expected one {old}"
            text = text.replace(old, new)
        (dst / name).write_text(text, encoding="utf-8", newline="\n")

    rewrite("pdfrows.js", {'from "./core.js"': f'from "./{tag("core.js")}"'})
    rewrite("pdftext.js", {'"./vendor/pdfjs/pdf.min.mjs"': f'"./{tag("vendor/pdfjs/pdf.min.mjs")}"',
                           '"./vendor/pdfjs/pdf.worker.min.mjs"': f'"./{tag("vendor/pdfjs/pdf.worker.min.mjs")}"'})
    rewrite("app.js", {'from "./core.js"': f'from "./{tag("core.js")}"',
                       'from "./labels.js"': f'from "./{tag("labels.js")}"',
                       'from "./pdfrows.js"': f'from "./{tag("pdfrows.js")}"',
                       'import("./pdftext.js")': f'import("./{tag("pdftext.js")}")',
                       'import("./samples.js")': f'import("./{tag("samples.js")}")'})
    rewrite("index.html", {'src="app.js"': f'src="{tag("app.js")}"', 'href="app.css"': f'href="{tag("app.css")}"',
                           'href="base.css"': f'href="{tag("base.css")}"',
                           'href="theme.css"': f'href="{tag("theme.css")}"'})


# The demo pages run no scripts and send nothing: inline styles only.
DEMO_CSP = ("default-src 'none'; style-src 'unsafe-inline'; img-src 'self'; connect-src 'none'; "
            "form-action 'none'; base-uri 'none'; frame-ancestors 'none'")


def _vercel(out: Path) -> None:
    """vercel.json for hosting the same folder on Vercel, which, unlike GitHub Pages, sends real HTTP headers.
    The checker gets its page's own policy as a header, plus frame-ancestors 'none' (a <meta> tag cannot
    forbid framing), so no other site can embed it and trick someone into approving a letter."""
    meta = re.search(r'Content-Security-Policy" content="([^"]+)"', (out / "check" / "index.html").read_text(encoding="utf-8")).group(1)
    common = [
        {"key": "X-Content-Type-Options", "value": "nosniff"},
        {"key": "Referrer-Policy", "value": "no-referrer"},
        {"key": "X-Frame-Options", "value": "DENY"},
        {"key": "Permissions-Policy", "value": "camera=(), microphone=(), geolocation=(), payment=(), usb=()"},
        {"key": "Cross-Origin-Opener-Policy", "value": "same-origin"},
    ]
    # The rules must not overlap: two policies on one page are both enforced, and the demo's forbids scripts.
    cfg = {"cleanUrls": False, "headers": [
        {"source": "/((?!check/).*)", "headers": [{"key": "Content-Security-Policy", "value": DEMO_CSP}, *common]},
        {"source": "/check/(.*)", "headers": [{"key": "Content-Security-Policy", "value": meta + "; frame-ancestors 'none'"}, *common]},
    ]}
    (out / "vercel.json").write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")


def build(src: Path, out: Path) -> Path:
    """Write the static demo to `out` (created if missing). Returns `out`."""
    src, out = Path(src).resolve(), Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    built_on = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with tempfile.TemporaryDirectory() as tmp:
        settings = _project_copy(src, Path(tmp))
        app = ui.App(settings, ollama_host="http://127.0.0.1:9")  # nothing listens: no model is used
        runs = [(spec, _run(settings, src, spec[1], spec[2])) for spec in SHOWCASE]

        links = {"/": "index.html", "/results": "results.html", "/how": "how.html"}
        drafts: dict[str, tuple[str, str]] = {}
        for (slug, *_), d in runs:
            links[f"/runs/eval/{d.name}"] = f"run-{slug}.html"
            links[f"/runs/eval/{d.name}/trace"] = f"trace-{slug}.html"
            status, headers, _ = app.handle("POST", f"/runs/eval/{d.name}/draft", {"token": app.token})
            if status == 303:  # a letter is offered only when every flag matches the arithmetic
                draft_id = headers["Location"].rsplit("/", 1)[1]
                links[f"/runs/eval/{d.name}/draft"] = f"letter-{slug}.html"
                links[f"/drafts/eval/{draft_id}"] = f"letter-{slug}.html"
                drafts[slug] = (draft_id, d.name)

        results = app.results()[2].decode("utf-8")
        for name in re.findall(r'href="/evidence/([^"]+)"', results):
            (out / "evidence").mkdir(exist_ok=True)
            shutil.copy(settings.evidence_dir / "eval" / name, out / "evidence" / name)
            links[f"/evidence/{name}"] = f"evidence/{name}"

        pages = {"index.html": (_index(app, runs), ""), "results.html": (results, ""),
                 "how.html": (app.how()[2].decode("utf-8"), "")}
        for (slug, case, decider, *_), d in runs:
            note = _note(case, decider, built_on)
            report = app.show_run("eval", d.name)[2].decode("utf-8")
            title = next(t for s_, t in SHOWCASE_SLUGS if s_ == slug)
            m = re.search(r'<h1 class="report-title">(.*?)</h1>\s*<p>', report, flags=re.S)
            report = report.replace(m.group(0), f'<h1 class="report-title">{ui.esc(title)}</h1>\n<p>{m.group(1)} · ', 1)
            pages[f"run-{slug}.html"] = (report, note)
            trace = viewer.render(d).read_text(encoding="utf-8")
            title = next(t for s_, t in SHOWCASE_SLUGS if s_ == slug)
            trace = trace.replace("<main>", f'<main><a href="run-{slug}.html">&larr; Back to the report</a>'
                                  f'<div class="report-head"><div><h1 class="report-title">Every step of the agent</h1>'
                                  f'<p class="muted">{ui.esc(title)}: each proposal, policy decision and arithmetic check, in order.</p>'
                                  f'</div></div>', 1)
            pages[f"trace-{slug}.html"] = (trace, note)
            if slug in drafts:
                pages[f"letter-{slug}.html"] = (app.show_draft("eval", drafts[slug][0])[2].decode("utf-8"),
                                                "Gate G1, read-only. The approval is bound to the SHA-256 of the text shown.")
        current = {"results.html": "Results", "how.html": "How it works", SAMPLE_REPORT: "Sample report"}
        for name, (doc, note) in pages.items():
            (out / name).write_text(staticize(doc, links, note, current.get(name, "")), encoding="utf-8")
    _checker(src, out / "check")
    _vercel(out)
    (out / ".nojekyll").write_text("", encoding="utf-8")
    return out
