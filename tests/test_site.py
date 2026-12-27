"""Static synthetic demo for GitHub Pages (added 2026-12-25, tests written before billright/site.py).

The static demo shows real runs on synthetic cases. It must never offer uploads or forms, never
read the sealed held-out cases, never leak local paths, and label every AI run as a replay.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from billright import site

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def built(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("site")
    site.build(ROOT, out)
    return out


def pages(out: Path) -> dict[str, str]:
    return {p.name: p.read_text(encoding="utf-8") for p in out.glob("*.html")}


def test_core_pages_exist(built):
    names = set(pages(built))
    assert {"index.html", "results.html", "how.html"} <= names
    for slug, _ in site.SHOWCASE_SLUGS:
        assert f"run-{slug}.html" in names
        assert f"trace-{slug}.html" in names
    assert any(n.startswith("letter-") for n in names), "the G1 approval page should be shown read-only"


def test_no_forms_uploads_or_post(built):
    for name, html in pages(built).items():
        low = html.lower()
        assert "<form" not in low, name
        assert 'type="file"' not in low, name
        assert "/upload" not in low, name
        assert "<button" not in low, name


def test_every_internal_link_resolves(built):
    for name, html in pages(built).items():
        for href in re.findall(r'href="([^"]+)"', html):
            if href.startswith(("http://", "https://", "#", "mailto:")):
                continue
            assert not href.startswith("/"), f"{name}: absolute link {href}"
            target = (built / href.split("#")[0])
            assert target.exists(), f"{name}: broken link {href}"


def test_no_external_resources(built):
    for name, html in pages(built).items():
        assert not re.search(r'src="https?://', html), name
        assert "<link" not in html.lower(), name


def test_every_page_discloses_synthetic_data_without_a_banner(built):
    # honest but quiet: a footer line on every page and a provenance tag on every report, no banner
    for name, html in pages(built).items():
        assert site.SYNTHETIC_NOTE in html, name
        assert "Static demo:" not in html, name
    for name, html in pages(built).items():
        if name.startswith(("run-", "trace-")):
            assert 'class="provenance"' in html and "Synthetic data" in html, name


def test_every_page_uses_the_site_design(built):
    theme = (ROOT / "web" / "theme.css").read_text(encoding="utf-8")
    for name, html in pages(built).items():
        assert theme.strip() in html, f"{name} should carry the design system"
        assert '<header class="site">' in html and '<footer class="site">' in html, name
    assert (built / "check" / "theme.css").read_text(encoding="utf-8") == theme


def test_local_ai_runs_are_labelled_replays(built):
    html = pages(built)["run-local-ai-refused.html"]
    assert "replay" in html.lower() and "qwen2.5:7b" in html
    assert site.RECORDED_ON in html


def test_heldout_cases_are_never_read_or_published(built):
    # the one published held-out evaluation report may be shown; no held-out case or page may be
    for p in built.rglob("*"):
        assert not p.name.lower().startswith(("case-heldout", "run-heldout", "trace-heldout")), p.name
    for name, html in pages(built).items():
        assert "case-heldout" not in html, name


def test_no_local_paths_leak(built):
    home = str(Path.home())
    for p in built.rglob("*"):
        if p.is_file():
            text = p.read_text(encoding="utf-8")
            assert home not in text and home.replace("\\", "/") not in text, p.name
            assert str(ROOT) not in text and ROOT.as_posix() not in text, p.name
            assert "my-bills" not in text, p.name


def test_build_does_not_write_into_the_project(tmp_path):
    before = {p for p in (ROOT / "runs").rglob("*")} if (ROOT / "runs").exists() else set()
    site.build(ROOT, tmp_path / "out")
    after = {p for p in (ROOT / "runs").rglob("*")} if (ROOT / "runs").exists() else set()
    assert before == after


def test_controlled_failure_shows_the_refused_tampered_claim(built):
    html = pages(built)["run-controlled-failure.html"]
    assert "Stopped by the arithmetic check" in html
    assert "215.08" in pages(built)["trace-controlled-failure.html"]


def test_results_use_only_committed_reports(built):
    import subprocess
    tracked = subprocess.run(["git", "ls-files", "evidence/eval"], cwd=ROOT, capture_output=True, text=True).stdout
    tracked_names = {Path(line).name for line in tracked.splitlines()}
    published = {p.name for p in (built / "evidence").glob("*.json")}
    assert published and published <= tracked_names, published - tracked_names


def test_in_browser_checker_is_published(built):
    check = built / "check"
    for name in ("index.html", "app.js", "core.js", "labels.js", "pdfrows.js", "pdftext.js", "samples.js", "app.css",
                 "base.css", "own-bill.csv", "vendor/pdfjs/pdf.min.mjs", "vendor/pdfjs/pdf.worker.min.mjs",
                 "vendor/pdfjs/LICENSE", "vendor/pdfjs/README.md"):
        assert (check / name).is_file(), name
    assert not (check / "parity.mjs").exists() and not (check / "package.json").exists()
    assert (check / "own-bill.csv").read_text(encoding="utf-8") == (ROOT / "templates" / "own-bill.csv").read_text(encoding="utf-8")
    for name, html in pages(built).items():
        assert 'href="check/index.html"' in html, f"{name} should link to the checker"


def test_checker_assets_are_cache_busted(built):
    # GitHub Pages caches files for minutes: a new page must never run with an old script
    import hashlib
    check = built / "check"
    html = (check / "index.html").read_text(encoding="utf-8")
    app = (check / "app.js").read_text(encoding="utf-8")
    pdftext = (check / "pdftext.js").read_text(encoding="utf-8")
    pdfrows = (check / "pdfrows.js").read_text(encoding="utf-8")
    for name, text in (("app.js", html), ("app.css", html), ("base.css", html), ("core.js", app), ("labels.js", app),
                       ("pdfrows.js", app), ("pdftext.js", app), ("samples.js", app), ("core.js", pdfrows),
                       ("vendor/pdfjs/pdf.min.mjs", pdftext), ("vendor/pdfjs/pdf.worker.min.mjs", pdftext)):
        digest = hashlib.sha256((check / name).read_bytes()).hexdigest()[:10]
        assert f"{name}?v={digest}" in text, name
    for vendored in ("pdf.min.mjs", "pdf.worker.min.mjs"):  # published byte for byte
        assert (check / "vendor/pdfjs" / vendored).read_bytes() == (ROOT / "web/vendor/pdfjs" / vendored).read_bytes()


def test_vercel_config_sends_security_headers(built):
    # Vercel can send real HTTP headers (GitHub Pages cannot): the checker's no-network policy as a header,
    # plus protections a <meta> tag cannot give, such as refusing to be framed.
    cfg = json.loads((built / "vercel.json").read_text(encoding="utf-8"))
    rules = {r["source"]: {h["key"]: h["value"] for h in r["headers"]} for r in cfg["headers"]}
    meta = re.search(r'Content-Security-Policy" content="([^"]+)"', (built / "check" / "index.html").read_text(encoding="utf-8")).group(1)
    # two matching rules would send two policies, and browsers enforce both: the rules must not overlap
    assert set(rules) == {"/((?!check/).*)", "/check/(.*)"}
    check = rules["/check/(.*)"]
    assert check["Content-Security-Policy"] == meta + "; frame-ancestors 'none'"
    every = rules["/((?!check/).*)"]
    for rule in (every, check):
        for key, value in (("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"), ("X-Frame-Options", "DENY")):
            assert rule[key] == value
        assert "camera=()" in rule["Permissions-Policy"]
    assert "connect-src 'none'" in every["Content-Security-Policy"] and "frame-ancestors 'none'" in every["Content-Security-Policy"]
    assert "script-src" not in every["Content-Security-Policy"], "the demo pages run no scripts"


def test_site_header_classes_do_not_clash_with_the_app_stylesheet():
    # the web app's stylesheet (ui.CSS) is still on every page; a shared class name restyles the header
    # (a header class "bar" once picked up the Results page's progress-bar pill)
    from billright import ui
    html = site.site_header() + site.site_footer()
    for cls in {c for group in re.findall(r'class="([^"]+)"', html) for c in group.split()}:
        assert not re.search(r"(?<![\w-])\." + re.escape(cls) + r"(?![\w-])", ui.CSS), f"class {cls} is also styled by ui.CSS"


def test_new_page_markup_does_not_reuse_app_classes_by_accident(built):
    # the home page's feature cards once used "feature", which the checker's step panels also use, and the
    # checker's step 1 turned into a flex row. Only these app classes are restyled on purpose:
    from billright import ui
    deliberate = {"eyebrow", "hero", "lead", "primary", "secondary"}
    home = (built / "index.html").read_text(encoding="utf-8")
    check = (built / "check" / "index.html").read_text(encoding="utf-8")
    parts = [home[home.index("<main"):home.index("</main>")],
             check[check.index('<section class="check-hero">'):check.index('<section class="panel feature" id="step-load"')]]
    for part in parts:
        for cls in {c for group in re.findall(r'class="([^"]+)"', part) for c in group.split()} - deliberate:
            assert not re.search(r"(?<![\w-])\." + re.escape(cls) + r"(?![\w-])", ui.CSS), f"class {cls} is also styled by ui.CSS"
