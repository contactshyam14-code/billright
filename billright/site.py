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
import re
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from . import loop, ui, viewer
from .config import Settings
from .deciders import RuleDecider

DEMO_NOTICE = ("Static demo: real BillRight runs on synthetic (fictional) bills. "
               "No AI runs on this page and nothing can be uploaded.")
RECORDED_ON = "2026-12-16"  # qwen2.5:7b responses recorded live that day (packet/07-evidence.md)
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

FOOTER = ("Static demo built from synthetic runs. Flags are possible issues worth asking about, not medical, "
          "legal or financial advice. To check a real bill, run BillRight on your own computer: nothing leaves it.")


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


def staticize(doc: str, links: dict[str, str], note: str = "") -> str:
    """Remove forms and scripts, point internal links at static files, and mark the page as a demo."""
    doc = re.sub(r"<form\b.*?</form>", lambda m: _form(m.group(0), links), doc, flags=re.S)
    doc = re.sub(r"<script>.*?</script>", "", doc, flags=re.S)
    doc = doc.replace('<a href="/privacy">Saved files</a>', "")
    doc = doc.replace('<a href="/">Check a bill</a>', '<a href="/">Demo</a><a href="check/index.html">Check my bill</a>')
    doc = re.sub(r"<footer>.*?</footer>", f"<footer>{ui.esc(FOOTER)}</footer>", doc, flags=re.S)

    def href(m: re.Match) -> str:
        target = m.group(1)
        if target not in links:
            raise ValueError(f"no static page for {target}")
        return f'href="{links[target]}"'
    doc = re.sub(r'href="(/[^"]*)"', href, doc)
    banner = ('<div class="banner info" role="note" style="background:#EEF2FF;border:1px solid #C7D2FE;'
              f'border-radius:10px;padding:12px 14px;margin:0 0 16px">')
    banner += f'<b>{ui.esc(DEMO_NOTICE)}</b>'
    banner += f"<br>{ui.esc(note)}</div>" if note else "</div>"
    return re.sub(r"(<main[^>]*>)", lambda m: m.group(1) + banner, doc, count=1)


def _index(app: ui.App, runs: list[tuple]) -> str:
    cards = "".join(
        f'<div class="panel"><h2>{ui.esc(title)}</h2><p class="sub">{ui.esc(summary)}</p>'
        f'<div class="actions"><a class="btn primary" href="/runs/eval/{d.name}">See the result</a>'
        f'<a class="btn secondary" href="/runs/eval/{d.name}/trace">Every step</a></div></div>'
        for (slug, case, decider, title, summary), d in runs)
    body = f"""<section class="hero2"><p class="eyebrow">Private · runs on your computer · free</p>
<h1>Is your medical bill right?</h1>
<p class="lead">BillRight compares an itemized medical bill with the insurer’s Explanation of Benefits (EOB), line by line.
It flags possible overcharges with the arithmetic shown and drafts a dispute letter that only you can approve.
It never pays or sends anything.</p>
<ul class="trust"><li>Local processing</li><li>Line-by-line arithmetic</li><li>Letters stay in your hands</li></ul></section>
<section class="panel feature"><h2>Check your own bill, in your browser</h2>
<p class="sub">Type in or open the lines from your bill and EOB. The arithmetic runs in your browser, which is told to block every
network request, so nothing is uploaded and nothing is kept. It is tested to give the same answers as the Python version.</p>
<div class="actions"><a class="btn primary" href="check/index.html">Check my bill</a></div></section>
<h2 class="section">Recorded checks on synthetic bills</h2><div class="grid">{cards}</div>
<h2 class="section">Run it yourself</h2><div class="panel"><p>The real app runs only on your own computer
(<code>billright ui</code>, at 127.0.0.1). It reads your bill and EOB from text PDFs or a CSV template, and has you confirm every number.
The optional local AI runs through Ollama. To install it, clone <a href="{REPO_URL}">the repository</a> and follow the README section
“Run it from a fresh clone”.</p></div>"""
    return app.page("Demo", body)[2].decode("utf-8")


WEB_FILES = ("index.html", "app.js", "core.js", "labels.js", "pdfrows.js", "pdftext.js", "samples.js", "app.css",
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
                           'href="base.css"': f'href="{tag("base.css")}"'})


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
            pages[f"run-{slug}.html"] = (app.show_run("eval", d.name)[2].decode("utf-8"), note)
            trace = viewer.render(d).read_text(encoding="utf-8")
            trace = trace.replace("<main>", f'<main><p><a href="run-{slug}.html">&larr; Back to the result</a> · '
                          '<a href="check/index.html">Check my own bill</a></p>', 1)
            pages[f"trace-{slug}.html"] = (trace, note)
            if slug in drafts:
                pages[f"letter-{slug}.html"] = (app.show_draft("eval", drafts[slug][0])[2].decode("utf-8"),
                                                "Gate G1, read-only. The approval is bound to the SHA-256 of the text shown.")
        for name, (doc, note) in pages.items():
            (out / name).write_text(staticize(doc, links, note), encoding="utf-8")
    _checker(src, out / "check")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    return out
