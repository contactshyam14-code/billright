"""Repeat the two review failures and a recovery using disposable synthetic files only."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from billright import ui  # noqa: E402
from billright.config import Settings  # noqa: E402
from billright.deciders import Proposal, RuleDecider  # noqa: E402


class ClearAll(RuleDecider):
    name = "simulation-clear-all"

    def propose(self, obs):
        return Proposal("mark_clean", {"line_id": obs["focus"], "eob_line": ""})


def check(app, source, path):
    def post(url, **form):
        return app.handle("POST", url, {"token": app.token, **form})

    status, headers, _ = post("/run", source=source, path=path, decider="rules")
    assert status == 303, status
    location = headers["Location"]
    status, _, response = app.handle("GET", location)
    assert status == 200, status
    html = response.decode()
    _, _, mode, run_id = location.split("/")
    events = app.events(app.run_dir(mode, run_id))
    end = next(event for event in events if event["kind"] == "exit")
    return {
        "exit": end["exit"],
        "decider": end["decider"],
        "disagreements": [item["line"] for item in end["disagreements"]],
        "old_all_clear": "Nothing to dispute" in html,
        "old_total_claim": "Every line and the total were checked" in html,
        "review_required": "Review required" in html,
        "total_not_checked": "Total not checked" in html,
        "total_tool_called": any(e.get("tool") == "check_total" for e in events),
        "letter_offered": "Review the dispute letter" in html,
        "draft_post_status": post(location + "/draft")[0],
        "issue_amounts": [issue["amount"] for issue in end["issues"]],
    }


def run(root):
    settings = Settings(root)
    (root / "data/cases/dev").mkdir(parents=True)
    case = "data/cases/dev/case-dev-011.json"
    for path in (case, "data/policy_rules.json", "data/codes.csv"):
        shutil.copyfile(ROOT / path, root / path)
    settings.my_bills.mkdir()
    rows = (ROOT / "data/samples/sample-own-bill.csv").read_text(encoding="utf8").splitlines()
    assert sum(line.startswith("bill_total,") for line in rows) == 1
    target = "my-bills/synthetic.csv"
    (root / target).write_text("\n".join(line for line in rows if not line.startswith("bill_total,")), encoding="utf8")
    app = ui.App(settings)
    try:
        ui.RuleDecider = ClearAll
        conflict = check(app, "case", case)
    finally:
        ui.RuleDecider = RuleDecider
    partial = check(app, "mine", target)
    assert not list(root.rglob("outbox/*.txt"))
    recovery = check(app, "case", case)
    assert not list(root.rglob("outbox/*.txt"))
    return {"simulated_clear_all": conflict, "missing_total": partial, "rules_recovery": recovery}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--observe", action="store_true", help="Print baseline behavior without requiring the fix")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        report = run(Path(temp))
    print(json.dumps(report, indent=2))
    if not args.observe:
        for key in ("simulated_clear_all", "missing_total"):
            row = report[key]
            assert row["review_required"] and not row["old_all_clear"] and not row["letter_offered"]
            assert row["draft_post_status"] == 409
        assert report["simulated_clear_all"]["disagreements"] == ["B3", "B4"]
        missing = report["missing_total"]
        assert missing["total_not_checked"] and not missing["total_tool_called"] and not missing["old_total_claim"]
        recovery = report["rules_recovery"]
        assert recovery["issue_amounts"] == ["115.08", "77.00"] and recovery["draft_post_status"] == 303
