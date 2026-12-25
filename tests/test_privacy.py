"""Codex regression tests. All inputs live inside the throwaway project fixture."""
import re

import pytest

from billright import ui


@pytest.fixture
def app(settings):
    return ui.App(settings)


def _post(app, route, **fields):
    return app.handle("POST", "/privacy/" + route, {"token": app.token, **fields})


def _upload(app):
    data = (app.s.data / "samples/sample-own-bill.csv").read_bytes()
    result = app.handle("POST", "/upload?csv_only=1", {"token": app.token}, {"bill": ("sample.csv", data)})
    assert result[0] == 303
    return result[1]["Location"].split("/")[-1]


def _review(app, scan):
    code, _, data = _post(app, "review", scan=scan)
    assert code == 200
    return re.search(r'name="snapshot" value="([a-f0-9]+)"', data.decode())[1]


def test_empty_list_creates_nothing(app):
    status, _, body = app.handle("GET", "/privacy")
    assert status == 200 and b"No saved uploads" in body
    assert not app.s.my_bills.exists()


def test_delete_only_one_reviewed_group(app):
    first, second = _upload(app), _upload(app)
    base = app.s.my_bills
    csv = base / f"{first}.csv"
    csv.write_text("# Confirmed by you in BillRight (gate G0)\nrow")
    eob = base / "uploads" / f"{first}-eob-detail.pdf"
    eob.write_bytes(b"sample")
    keep = [base / "personal.csv", base / "out" / "report.txt", base / "uploads" / "other.txt"]
    for f in keep:
        f.write_text("unrelated")
    _, _, page = _post(app, "review", scan=first)
    assert b"sample.csv" in page and b"detail.pdf" in page
    assert csv.name.encode() in page and f"{first}.json".encode() in page
    assert second.encode() not in page and b"billright forget" in page
    snapshot = _review(app, first)
    assert _post(app, "delete", scan=first, snapshot=snapshot, confirm="yes")[0] == 200
    assert not list(base.rglob(f"{first}*"))
    assert app.load_scan(second) and all(p.read_text() == "unrelated" for p in keep)
    assert _post(app, "delete", scan=first, snapshot=snapshot, confirm="yes")[0] == 409


def test_delete_requires_review_confirmation_and_csrf(app):
    scan = _upload(app)
    snapshot = _review(app, scan)
    fields = dict(scan=scan, snapshot=snapshot, confirm="yes")
    assert app.handle("GET", "/privacy/delete", fields)[0] == 404
    assert app.handle("POST", "/privacy/delete", fields)[0] == 403
    assert _post(app, "delete", scan=scan, snapshot=snapshot)[0] == 400
    assert _post(app, "delete", scan=scan, confirm="yes")[0] == 409
    assert _post(app, "delete", scan=scan, confirm="yes", snapshot="é")[0] == 409
    assert app.load_scan(scan)


def test_changed_selection_or_content_blocks_deletion(app):
    first, second = _upload(app), _upload(app)
    snapshot = _review(app, first)
    assert _post(app, "delete", scan=second, snapshot=snapshot, confirm="yes")[0] == 409
    scan_path = app.scans_dir() / f"{first}.json"
    scan_path.write_bytes(scan_path.read_bytes().replace(b"sample.csv", b"renamd.csv"))
    assert _post(app, "delete", scan=first, snapshot=snapshot, confirm="yes")[0] == 409
    assert app.load_scan(first) and app.load_scan(second)
    assert len(list((app.s.my_bills / "uploads").iterdir())) == 2


def test_newly_created_file_requires_fresh_review(app):
    scan = _upload(app)
    snapshot = _review(app, scan)
    extra = app.s.my_bills / "uploads" / f"{scan}-eob-more.pdf"
    extra.write_text("another file")
    assert _post(app, "delete", scan=scan, snapshot=snapshot, confirm="yes")[0] == 409
    assert extra.exists() and app.load_scan(scan)


def test_failed_upload_can_be_removed_without_scan_json(app):
    # An incomplete scan may leave just the uploaded copy.
    uploads = app.s.my_bills / "uploads"
    uploads.mkdir(parents=True)
    (uploads / "scan-20261215T001234Z-abcdef-bill-bad.csv").write_text("invalid")
    page = app.handle("GET", "/privacy")[2].decode()
    assert "bad.csv" in page
    scan = re.search(r'name="scan" value="([^"]+)"', page)[1]
    snapshot = _review(app, scan)
    assert _post(app, "delete", scan=scan, snapshot=snapshot, confirm="yes")[0] == 200
    assert not list(uploads.iterdir())


def test_manual_csv_with_generated_name_stays_untouched(app):
    scan = _upload(app)
    manual = app.s.my_bills / f"{scan}.csv"
    manual.write_text("my manually entered rows")
    snapshot = _review(app, scan)
    assert _post(app, "delete", scan=scan, snapshot=snapshot, confirm="yes")[0] == 200
    assert manual.read_text() == "my manually entered rows"


def test_refuses_unrecognized_paths_and_symlinked_storage(app, tmp_path):
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    f = outside / "scan-20261215T001234Z-abcdef-bill-bad.csv"
    f.write_text("keep")
    assert _post(app, "review", scan="../elsewhere")[0] == 409
    app.s.my_bills.mkdir()
    try:
        (app.s.my_bills / "uploads").symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("Creating a symlink requires privileges on this OS")
    assert app.handle("GET", "/privacy")[0] == 409
    assert f.read_text() == "keep"
