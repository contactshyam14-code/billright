"""Post-review regressions. Run only on temporary synthetic fixtures."""
import json
import re

import pytest

from billright import extract, ui
from test_loop import Clearer
from test_scan import _form_from_scan
from test_ui import body, post, run_case, _draft


@pytest.fixture
def app(settings, monkeypatch):
    site = ui.App(settings)
    monkeypatch.setattr(site, "local_ready", lambda: False)
    return site


def sample(settings, omit):
    lines = (settings.data / "samples" / "sample-own-bill.csv").read_text().splitlines()
    return "\n".join(x for x in lines if not x.startswith(omit + ","))


def own(app, settings, omit):
    settings.my_bills.mkdir(exist_ok=True)
    (settings.my_bills / "sample.csv").write_text(sample(settings, omit))
    return post(app, "/run", source="mine", path="my-bills/sample.csv", decider="rules")[1]["Location"]


def test_cleared_lines_with_disagreements_require_review(app, monkeypatch):
    monkeypatch.setattr(ui, "RuleDecider", Clearer)
    loc = run_case(app)
    doc = body(app.handle("GET", loc))
    assert "Review required" in doc and "B3" in doc and "$115.08" in doc
    assert "Nothing to dispute" not in doc and "None flagged" not in doc
    assert "Review the dispute letter" not in doc
    assert post(app, loc + "/draft")[0] == 409
    assert "Review required" in body(app.handle("GET", "/"))
    assert "Review required" in body(app.handle("GET", loc + "/trace"))


def test_missing_total_is_partial_even_when_lines_have_issues(app, settings):
    loc = own(app, settings, "bill_total")
    doc = body(app.handle("GET", loc))
    assert "Total not checked" in doc and "bill_total" in doc
    assert "Every line and the total" not in doc and "Review the dispute letter" not in doc
    assert "Total not checked" in body(app.handle("GET", loc + "/trace"))
    assert post(app, loc + "/draft")[0] == 409
    assert not (settings.out("own") / "drafts").exists()


def test_missing_eob_is_not_a_list_of_overcharges(app, settings):
    loc = own(app, settings, "eob")
    page = body(app.handle("GET", loc))
    assert "EOB missing" in page and "Review the dispute letter" not in page
    assert "Total possible overcharge" not in page


def test_comparisons_use_patient_share_and_do_not_invent_zero_match(app):
    page = body(app.handle("GET", run_case(app)))
    assert "Bill asks" in page and "EOB share" in page and "Difference" in page
    assert all(x in page for x in ("$143.56", "$28.48", "$115.08", "$192.08"))
    unmatched = next(row for row in page.split("</tr>") if "No EOB match" in row)
    assert "$77.00" in unmatched and "$0.00" not in unmatched


def test_stale_run_needs_new_check_before_drafting(app, settings):
    loc = run_case(app)
    path = settings.root / "runs" / loc.split("/")[-1] / "trace.jsonl"
    events = [json.loads(line) for line in path.read_text().splitlines()]
    for key in ("total_checked", "review_required", "case_hash", "comparisons", "eob_present"):
        events[-1].pop(key, None)
    path.write_text("\n".join(map(json.dumps, events)))
    assert "Run again" in body(app.handle("GET", loc))
    assert post(app, loc + "/draft")[0] == 409


def test_source_change_after_check_requires_rerun(app, settings):
    loc = run_case(app)
    p = settings.cases_dir / "dev" / "case-dev-011.json"
    case = json.loads(p.read_text())
    case["bill"]["provider"] = "Another fictional provider"
    p.write_text(json.dumps(case))
    assert post(app, loc + "/draft")[0] == 409


def test_old_approval_form_cannot_bypass_coverage(app, settings):
    loc = _draft(app)
    h = re.search(r'name="view_hash" value="([0-9a-f]+)"', body(app.handle("GET", loc)))[1]
    path = settings.root / "drafts" / (loc.split("/")[-1] + ".json")
    draft = json.loads(path.read_text())
    draft.pop("coverage_verified", None)
    path.write_text(json.dumps(draft))
    assert post(app, loc + "/decide", decision="approve", view_hash=h)[0] == 409
    assert not list((settings.root / "outbox").glob("*.txt"))


def test_rules_recommended_and_ai_disclosed(app):
    page = body(app.handle("GET", "/"))
    assert 'value="rules" checked' in page and "Recommended" in page and "Experimental" in page
    assert 'href="/privacy"' in page


def test_add_missing_total_at_confirmation_without_replacing_a_row(app, settings):
    data = sample(settings, "bill_total").encode()
    loc = app.handle("POST", "/upload", {"token": app.token}, {"bill": ("sample.csv", data)})[1]["Location"]
    sid = loc.rsplit("/", 1)[1]
    assert 'name="add_total"' in body(app.handle("GET", loc))
    form = _form_from_scan(app, sid, confirmed="yes", add_total="414.79")
    response = app.handle("POST", loc + "/confirm", form)
    assert response[0] == 303
    page = body(app.handle("GET", response[1]["Location"]))
    assert "Review the dispute letter" in page and "Total not checked" not in page
    assert "bill_total" in (settings.my_bills / (sid + ".csv")).read_text()


def test_failed_scan_does_not_save_uploads(app, settings):
    response = app.handle("POST", "/upload", {"token": app.token}, {"bill": ("unknown.xyz", b"sample")})
    assert response[0] == 400
    assert not list((settings.my_bills / "uploads").glob("*"))


def test_do_not_silently_clip_long_documents():
    with pytest.raises(extract.ScanError):
        extract.ai_rows("x" * (extract.MAX_TEXT + 1), None)


def test_sample_button_preserves_existing_work(app, settings):
    settings.my_bills.mkdir()
    f = settings.my_bills / "sample-own-bill.csv"
    f.write_text("Existing synthetic edits")
    post(app, "/mine/sample")
    assert f.read_text() == "Existing synthetic edits"


def test_local_approval_cannot_be_replayed_or_export_an_edited_copy(app, settings):
    loc = _draft(app)
    h = re.search(r'name="view_hash" value="([0-9a-f]+)"', body(app.handle("GET", loc)))[1]
    assert post(app, loc + "/decide", decision="approve", view_hash=h)[0] == 303
    assert app.handle("GET", loc + "/letter.txt")[0] == 200
    assert post(app, loc + "/decide", decision="approve", view_hash=h)[0] == 409
    path = next((settings.root / "outbox").glob("*.txt"))
    path.write_text("Edited after approval")
    assert app.handle("GET", loc + "/letter.txt")[0] == 409


def test_upload_cannot_silently_discard_rows_or_accept_a_changed_scan(app, settings):
    data = (settings.data / "samples/sample-own-bill.csv").read_bytes()
    header, row = data.splitlines()[1:3]
    large = b"\n".join([header] + [row] * 501)
    assert app.handle("POST", "/upload", {"token": app.token}, {"bill": ("long.csv", large)})[0] == 422
    loc = app.handle("POST", "/upload", {"token": app.token}, {"bill": ("sample.csv", data)})[1]["Location"]
    sid = loc.rsplit("/", 1)[1]
    form = _form_from_scan(app, sid, confirmed="yes")
    assert app.handle("POST", loc + "/confirm", dict(form, n="501"))[0] == 400
    scan = app.load_scan(sid)
    scan["rows"][0]["you_owe"] = "111.00"
    (app.scans_dir() / f"{sid}.json").write_text(json.dumps(scan))
    assert app.handle("POST", loc + "/confirm", form)[0] == 409
    assert not (settings.my_bills / f"{sid}.csv").exists()


def test_rules_can_resolve_an_experimental_disagreement(app, monkeypatch):
    with monkeypatch.context() as m:
        m.setattr(ui, "RuleDecider", Clearer)
        loc = run_case(app)
    html = body(app.handle("GET", loc))
    assert "Run again with rules" in html
    path = re.search(r'name="path" value="([^"]+)"', html)[1]
    rerun = post(app, "/run", source="case", path=path, decider="rules")[1]["Location"]
    assert loc != rerun
    assert "Review the dispute letter" in body(app.handle("GET", rerun))
    assert "Review required" in body(app.handle("GET", loc))
