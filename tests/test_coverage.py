"""Codex regression tests for missing evidence and contradictory decisions."""
import json

import pytest

from conftest import Answers, load
from billright import cli, gate, letter, loop, policy, reconcile, tools
from billright.deciders import Proposal, RuleDecider
from billright.state import State


def _csv(settings, *, total="0.00", eob=True, extra=""):
    folder = settings.my_bills
    folder.mkdir(exist_ok=True)
    path = folder / "review.csv"
    rows = [",".join(tools.OWN_BILL_COLUMNS), "bill,B1,2026-01-01,X,Service,1,100,,,25,,office,"]
    if total is not None:
        rows.append(f"bill_total,,,,,,,,,{total},,,")
    if eob:
        rows.append("eob,E1,2026-01-01,X,Service,1,100,60,50,10,in-network,,")
    path.write_text("\n".join(rows) + "\n" + extra, encoding="utf-8")
    return path


def _events(result):
    return [json.loads(row) for row in result.trace_path.read_text(encoding="utf-8").splitlines()]


@pytest.mark.parametrize("total", [None, "", "  "])
def test_missing_total_is_not_inferred_or_checked(settings, total):
    r = loop.run(_csv(settings, total=total), RuleDecider(), mode="own", settings=settings)
    events = _events(r)
    assert r.exit == "complete" and r.issues and r.review_required and not r.can_draft
    assert not r.total_checked and r.status["TOTAL"] == "not_checked"
    assert not any(e.get("tool") == "check_total" for e in events)
    end = events[-1]
    assert end["review_required"] and not end["total_checked"]
    facts = end["comparisons"][-1]
    assert facts == {"line_id": "TOTAL", "stated_total_due": None,
                     "sum_of_line_amounts_due": "25.00", "difference": None}
    assert end["comparisons"][0]["difference_bill_minus_eob"] == "15.00"
    assert not reconcile.verify_claim(r.case, "total_mismatch", "TOTAL", "", "1.00")[0]
    with pytest.raises(ValueError):
        letter.draft_letter(r.case, r.issues, settings.my_bills / "out" / "drafts")


def test_cli_skips_approval_and_reports_missing_total(settings):
    answers, output = Answers("a"), []
    rc = cli.main(["mine", str(_csv(settings, total=None))], input_fn=answers, output_fn=output.append,
                  settings=settings)
    assert rc and not answers.prompts
    assert "total not checked" in output[0].lower() and "bill_total" in output[0]
    assert "$15.00" in output[0] and "No discrepancies" not in output[0]
    assert not (settings.my_bills / "out" / "drafts").exists()


def test_missing_total_never_gets_an_all_clear_on_balanced_lines(settings):
    path = _csv(settings, total=None)
    path.write_text(path.read_text().replace(",,,25,,", ",,,10,,"), encoding="utf-8")
    r = loop.run(path, RuleDecider(), mode="own", settings=settings)
    assert not r.issues and r.review_required
    assert "No issues flagged" not in cli._report(r)
    assert not policy.check("check_total", {}, State.new(r.case, "own", settings)).allowed


@pytest.mark.parametrize("amount", ["NaN", "$", "Infinity"])
def test_invalid_total_is_never_treated_as_zero(settings, amount):
    r = loop.run(_csv(settings, total=amount), RuleDecider(), mode="own", settings=settings)
    assert r.exit == "refused_bad_template" and not r.total_checked


@pytest.mark.parametrize("missing", [",,,25,,", "60,50,10,"])
def test_missing_patient_amount_is_not_silently_zero(settings, missing):
    path = _csv(settings)
    path.write_text(path.read_text().replace(missing, missing.replace("25", "").replace("10", "")),
                    encoding="utf-8")
    r = loop.run(path, RuleDecider(), mode="own", settings=settings)
    assert r.exit == "refused_bad_template" and "you_owe" in r.reason


def test_zero_is_an_explicit_total(settings):
    r = loop.run(_csv(settings), RuleDecider(), mode="own", settings=settings)
    assert r.total_checked and not r.review_required
    assert _events(r)[-1]["comparisons"][-1]["stated_total_due"] == "0.00"


def test_no_eob_is_not_a_bill_full_of_disputes(settings):
    r = loop.run(_csv(settings, eob=False), RuleDecider(), mode="own", settings=settings)
    assert r.exit == "missing_eob" and r.steps == 0 and not r.issues and not r.can_draft
    assert not _events(r)[-1]["eob_present"]


@pytest.mark.parametrize("extra", ["bill_total,,,,,,,,,25.00,,,",
                                  "eob,E1,2026-01-01,X,Service,1,100,60,50,10,in-network,,"])
def test_ambiguous_rows_are_refused(settings, extra):
    r = loop.run(_csv(settings, extra=extra), RuleDecider(), mode="own", settings=settings)
    assert r.exit == "refused_bad_template" and not r.steps


class ClearSome(RuleDecider):
    def __init__(self, lines):
        self.lines = lines

    def propose(self, obs):
        if obs["focus"] in self.lines:
            return Proposal("mark_clean", {"line_id": obs["focus"], "eob_line": ""})
        return super().propose(obs)


@pytest.mark.parametrize("lines", [{"B3"}, {"B3", "B4"}])
def test_disagreement_cannot_clear_a_case_or_allow_a_partial_letter(settings, lines):
    path = settings.cases_dir / "dev" / "case-dev-011.json"
    r = loop.run(path, ClearSome(lines), settings=settings)
    assert r.exit == "complete" and r.total_checked and r.review_required and not r.can_draft
    assert _events(r)[-1]["review_required"]
    answers, out = Answers("a"), []
    cli._after_run(r, settings, answers, out.append)
    assert "No discrepancies" not in out[0] and "B3" in out[0] and "$115.08" in out[0]
    assert not answers.prompts and not (settings.root / "drafts").exists()
    with pytest.raises(ValueError):
        letter.draft_letter(r.case, r.issues, settings.root / "drafts")


def test_trace_hash_covers_source_case(settings):
    r = loop.run(settings.cases_dir / "dev" / "case-dev-011.json", RuleDecider(), settings=settings)
    end = _events(r)[-1]
    assert r.can_draft and end["case_hash"] == loop.case_hash(r.case)
    r.case["bill"]["stated_total_due"] = "1.00"
    assert end["case_hash"] != loop.case_hash(r.case)


def test_cli_comparison_shows_amounts_without_fabricating_an_eob(settings):
    r = loop.run(settings.cases_dir / "dev" / "case-dev-011.json", RuleDecider(), settings=settings)
    report = cli._report(r)
    assert "Bill $143.56 | EOB E3 $28.48 | Difference $115.08" in report
    assert "Bill $77.00 | No matching EOB line" in report


def test_unverified_legacy_draft_cannot_be_exported(settings):
    case = load(settings.cases_dir / "dev" / "case-dev-011.json")
    draft = letter.draft_letter(case, reconcile.reconcile(case), settings.root / "drafts")
    gate.ask_g1(draft, settings.root / "approvals", input_fn=Answers("a"), output_fn=lambda *a: None)
    draft.pop("coverage_verified", None)
    path = settings.root / "drafts" / (draft["draft_id"] + ".json")
    path.write_text(json.dumps(draft), encoding="utf-8")
    assert not tools.submit_letter(draft["draft_id"], settings, "eval").allowed
    assert not (settings.root / "outbox").exists()
