// The in-browser checker's page logic. Everything happens in this tab: files are read with
// FileReader, the arithmetic runs in core.js, and the letter is offered as a local download.
// No network requests and no storage (enforced by the page's Content-Security-Policy and by
// tests/test_web.py). User text is only ever inserted with textContent, never as HTML.
import { OWN_BILL_COLUMNS, TOTAL, Refusal, analyzeEntries, draftLetter, fmt, hasStatedTotal, loadOwnBill,
  parseCsv, pyStrip, reconcile, renderView, sha256 } from "./core.js";
import { CMS_NSA, NEXT_STEPS, RULE_EXPLAIN, RULE_LABEL, SAMPLE_CSV } from "./labels.js";

const BROWSER_APPROVAL_LINE = "Approving lets you download this letter. It does not send it. You send it.";
const ROW_FIELDS = OWN_BILL_COLUMNS.filter((c) => c !== "note");
const NUMERIC = new Set(["units", "amount_charged", "allowed", "plan_paid", "you_owe"]);
const EOB_ONLY = new Set(["allowed", "plan_paid", "network"]);
const BILL_ONLY = new Set(["place_of_service"]);

const $ = (id) => document.getElementById(id);
const state = { rows: [], name: "typed", case: null, draft: null, viewHash: "", approvedHash: "", blobUrl: "" };

function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") el.className = v;
    else if (v !== false && v !== null && v !== undefined) el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) if (c !== null && c !== undefined && c !== false) el.append(c instanceof Node ? c : String(c));
  return el;
}
const show = (id, on = true) => $(id).classList.toggle("hidden", !on);
const banner = (cls, bold, text) => h("div", { class: `banner ${cls}`, role: "status" }, h("b", {}, bold), text ? " " + text : "");
// "$1,234.50" from an exact "1234.50" string: no floating point, like ui.money in the Python app
const amtStr = (s) => {
  const [, sign, int, cents] = /^(-?)(\d+)\.(\d\d)$/.exec(s);
  return `${sign}$${int.replace(/\B(?=(\d{3})+(?!\d))/g, ",")}.${cents}`;
};
const amt = (m) => amtStr(fmt(m));

// ------------------------------------------------------------------ rows table

const emptyRow = (source) => Object.fromEntries(OWN_BILL_COLUMNS.map((c) => [c, c === "source" ? source : c === "units" ? "1" : ""]));

function rowsFromCsv(text) {
  if (text.startsWith("\ufeff")) text = text.slice(1);
  const lines = text.split(/\r\n|[\n\r]/).filter((ln) => pyStrip(ln) && !ln.trimStart().startsWith("#"));
  const records = parseCsv(lines.join("\n"));
  if (!records.length || records[0].map(pyStrip).join(",") !== OWN_BILL_COLUMNS.join(",")) {
    throw new Refusal("refused_bad_template", "the columns must be exactly: " + OWN_BILL_COLUMNS.join(","));
  }
  const rows = [];
  let total = "", totals = 0, examples = 0;
  for (const r of records.slice(1)) {
    if (!r.length) continue;
    const row = Object.fromEntries(OWN_BILL_COLUMNS.map((c, i) => [c, pyStrip(r[i] ?? "")]));
    if (row.line_ref.toUpperCase() === "EXAMPLE") { examples += 1; continue; }
    if (row.source.toLowerCase() === "bill_total") { totals += 1; if (totals === 1) total = row.you_owe; continue; }
    rows.push(row);
  }
  return { rows, total, totals, examples };
}

function renderRows() {
  const body = $("rows-table").querySelector("tbody");
  body.replaceChildren();
  state.rows.forEach((row, i) => {
    const isEob = row.source.toLowerCase() === "eob";
    const tr = h("tr", { class: isEob ? "eob" : "bill", "data-i": String(i) });
    const sel = h("select", { "aria-label": `Row ${i + 1}: from` },
      h("option", { value: "bill" }, "Bill"), h("option", { value: "eob" }, "EOB"));
    if (!["bill", "eob"].includes(row.source.toLowerCase())) sel.append(h("option", { value: row.source }, row.source || "(blank)"));
    sel.value = ["bill", "eob"].includes(row.source.toLowerCase()) ? row.source.toLowerCase() : row.source;
    sel.addEventListener("change", () => { row.source = sel.value; renderRows(); invalidate(); });
    tr.append(h("td", {}, sel));
    for (const f of ROW_FIELDS.slice(1)) {
      const off = (isEob && BILL_ONLY.has(f)) || (!isEob && EOB_ONLY.has(f));
      const input = h("input", { "aria-label": `Row ${i + 1}: ${f.replace(/_/g, " ")}`, value: row[f],
        inputmode: NUMERIC.has(f) ? "decimal" : null, autocomplete: "off", disabled: off && !row[f] ? true : null,
        placeholder: f === "date" ? "YYYY-MM-DD" : f === "network" ? "in-network" : null });
      input.addEventListener("input", () => { row[f] = input.value; invalidate(); });
      tr.append(h("td", { class: f === "description" ? "desc" : f === "date" ? "date" : NUMERIC.has(f) ? "num" : "" }, input));
    }
    const del = h("button", { class: "secondary", type: "button", "aria-label": `Remove row ${i + 1}` }, "Remove");
    del.addEventListener("click", () => { state.rows.splice(i, 1); renderRows(); invalidate(); });
    tr.append(h("td", {}, del));
    body.append(tr);
  });
}

function startRows(rows, total, name, msg) {
  clearResults();
  state.rows = rows; state.name = name;
  $("stated-total").value = total;
  renderRows();
  show("step-rows");
  $("load-msg").replaceChildren(msg);
  $("step-rows").scrollIntoView({ behavior: "smooth", block: "start" });
}

const csvCell = (v) => (/[",\n\r]/.test(v) ? `"${v.replace(/"/g, '""')}"` : v);
function toCsv() {
  const lines = [OWN_BILL_COLUMNS.join(",")];
  for (const r of state.rows) lines.push(OWN_BILL_COLUMNS.map((c) => csvCell(String(r[c] ?? ""))).join(","));
  lines.push(OWN_BILL_COLUMNS.map((c) => (c === "source" ? "bill_total" : c === "you_owe" ? csvCell($("stated-total").value) : "")).join(","));
  return lines.join("\n") + "\n";
}

// ------------------------------------------------------------------ check and results

function invalidate() {
  if (state.case) {
    clearResults();
    $("load-msg").replaceChildren(banner("info", "Rows changed.", "Press “Check my bill” again to update the results."));
  }
}

function clearResults() {
  state.case = null; state.draft = null; state.viewHash = ""; clearApproval();
  $("step-results").replaceChildren(); show("step-results", false); show("step-letter", false);
  document.querySelectorAll("#rows-table tr.bad").forEach((tr) => tr.classList.remove("bad"));
}

function check() {
  clearResults();
  let c;
  try {
    c = loadOwnBill(toCsv(), state.name);
  } catch (e) {
    if (!(e instanceof Refusal)) throw e;
    let msg = e.message;
    const m = /^row (\d+): (.*)$/.exec(msg);
    if (m) {
      const n = Number(m[1]) - 1;
      if (n <= state.rows.length) {
        msg = `Table row ${n}: ${m[2]}`;
        $("rows-table").querySelector(`tbody tr[data-i="${n - 1}"]`)?.classList.add("bad");
      } else msg = `Printed total: ${m[2]}`;
    }
    $("load-msg").replaceChildren(banner("bad", "Please fix this first.", msg));
    $("load-msg").scrollIntoView({ behavior: "smooth", block: "center" });
    return;
  }
  $("load-msg").replaceChildren();
  state.case = c;
  renderResults(c);
}

function comparisonTable(entries, issues) {
  const attention = new Set(issues.flatMap((i) => i.bill_lines));
  const rows = [];
  let note = null;
  for (const [id, a] of entries) {
    const f = a.facts;
    if (id === TOTAL) {
      note = h("p", { class: "summary-note" }, "Line amounts add up to ", h("b", {}, amtStr(f.sum_of_line_amounts_due)), ".",
        f.stated_total_due !== null ? [" Printed total ", h("b", {}, amtStr(f.stated_total_due)), ". Difference ", h("b", {}, amtStr(f.difference)), "."]
          : " Printed total unavailable.");
      continue;
    }
    const m = f.eob_match;
    rows.push(h("tr", { class: attention.has(id) ? "attention" : null },
      h("th", { scope: "row" }, `${id} `, h("small", {}, `· ${f.code}`)), h("td", {}, f.date), h("td", {}, m ? m.line_id : "—"),
      h("td", {}, amtStr(f.you_owe_per_bill)), h("td", {}, m ? amtStr(m.patient_responsibility) : "No EOB match"),
      h("td", {}, m ? amtStr(f.difference_bill_minus_eob) : "—")));
  }
  return h("section", { class: "panel report" }, h("h2", {}, "Compare your share"),
    h("p", { class: "sub" }, "Difference is what the bill asks you to pay minus your share on the EOB. A missing match leaves the difference unknown."),
    h("div", { class: "scroll", tabindex: "0", role: "region", "aria-label": "Amounts by bill line" },
      h("table", { class: "comparison" }, h("thead", {}, h("tr", {}, ["Bill line · Code", "Service date", "EOB line", "Bill asks", "EOB share", "Difference"].map((t) => h("th", { scope: "col" }, t)))),
        h("tbody", {}, rows))), note);
}

function issueCards(issues) {
  return issues.map((i) => {
    const where = i.bill_lines.length ? "Line " + i.bill_lines.join(", ") : "Statement";
    const extra = i.rule === "not_on_eob" ? " The full charge needs verification." : i.rule === "duplicate_charge" ? " The EOB match belongs to an earlier line." : "";
    return h("div", { class: "issue" }, h("span", { class: "amt" }, amt(i.amount)),
      h("h3", {}, `${where} · ${RULE_LABEL[i.rule]}`), h("p", {}, RULE_EXPLAIN[i.rule] + extra));
  });
}

function nextSteps(issues) {
  const rules = [...new Set(issues.map((i) => i.rule))];
  return h("section", { class: "panel" }, h("h2", {}, "Questions to ask"), h("ol", {}, rules.map((r) => h("li", {}, NEXT_STEPS[r],
    r === "possible_surprise_bill" ? [" ", h("a", { href: CMS_NSA, target: "_blank", rel: "noopener noreferrer" }, "CMS guidance")] : null))));
}

function renderResults(c) {
  const out = $("step-results");
  const head = h("h2", { id: "h-results", class: "section" }, "3 · Results");
  if (!c.eob.lines.length) {
    out.replaceChildren(head, banner("flag", "EOB missing.", "Add the insurer’s Explanation of Benefits rows before comparing charges."));
    show("step-results");
    return;
  }
  const entries = analyzeEntries(c);
  const issues = reconcile(c);
  const totalChecked = hasStatedTotal(c);
  const ready = totalChecked;
  let figure = null;
  if (ready && issues.length) {
    let sum = 0n;
    for (const i of issues) sum += i.amount.c;
    figure = h("div", { class: "figure" }, h("span", {}, "Amount to ask about"), amt({ c: sum, nz: false }));
  }
  const status = !ready
    ? banner("flag", "Review required.", "Total not checked. Enter the total printed on the bill and check again.")
    : banner("ok", "Check finished.", "The lines and the printed total were checked." + (issues.length ? "" : " No discrepancies were flagged by these checks."));
  const details = issues.length
    ? h("div", { class: "grid report" }, h("section", {}, h("h2", {}, ready ? "Charges to verify" : "Preliminary findings"), issueCards(issues)), ready ? nextSteps(issues) : null)
    : null;
  out.replaceChildren(head,
    h("div", { class: "report-head" }, h("div", {}, h("p", {}, `${c.bill.lines.length} bill rows · ${c.eob.lines.length} EOB rows · checked in this browser`)), figure),
    status, comparisonTable(entries, issues), details,
    h("p", { class: "summary-note" }, "These checks depend on the rows you entered. A flagged amount is a question for the provider or insurer, not a guaranteed refund."));
  show("step-results");
  out.scrollIntoView({ behavior: "smooth", block: "start" });
  if (ready && issues.length) { show("step-letter"); updateLetter(); }
}

// ------------------------------------------------------------------ letter and approval (gate G1)

function clearApproval() {
  state.approvedHash = "";
  if (state.blobUrl) { URL.revokeObjectURL(state.blobUrl); state.blobUrl = ""; }
  show("after-approve", false);
  $("read-it").checked = false;
  $("btn-approve").disabled = true;
}

async function updateLetter() {
  if (!state.case) return;
  const c = structuredClone(state.case);
  const val = (id) => pyStrip($(id).value);
  if (val("provider")) c.bill.provider = val("provider");
  if (val("patient")) c.patient.name = val("patient");
  if (val("statement-date")) c.bill.statement_date = val("statement-date");
  let draft;
  try {
    draft = await draftLetter(c, reconcile(c));
  } catch (e) {
    $("view").textContent = "";
    $("view-hash").textContent = "";
    $("approve-msg").textContent = `No letter: ${e.message}`;
    return;
  }
  const view = renderView(draft, BROWSER_APPROVAL_LINE);
  const hash = await sha256(view);
  state.draft = draft;
  state.viewHash = hash;
  $("view").textContent = view;
  $("view-hash").textContent = `SHA-256 of this text: ${hash}`;
  if (state.approvedHash && state.approvedHash !== hash) {
    clearApproval();
    $("approve-msg").textContent = "The text changed, so the earlier approval no longer counts.";
  } else if (!state.approvedHash) {
    $("btn-approve").disabled = !$("read-it").checked;
  }
}

function approve() {
  if (!state.draft || !$("read-it").checked) return;
  state.approvedHash = state.viewHash;
  if (state.blobUrl) URL.revokeObjectURL(state.blobUrl);
  state.blobUrl = URL.createObjectURL(new Blob([state.draft.letter_text + "\n"], { type: "text/plain;charset=utf-8" }));
  const a = $("btn-download");
  a.href = state.blobUrl;
  a.download = `${state.draft.draft_id}.txt`;
  show("after-approve");
  $("btn-approve").disabled = true;
  $("approve-msg").textContent = `Approved: ${state.approvedHash.slice(0, 12)}…`;
}

// ------------------------------------------------------------------ wiring

function clearAll() {
  clearResults();
  state.rows = []; state.name = "typed";
  $("rows-table").querySelector("tbody").replaceChildren();
  for (const id of ["csv-file", "stated-total", "provider", "patient", "statement-date"]) $(id).value = "";
  $("view").textContent = ""; $("view-hash").textContent = ""; $("approve-msg").textContent = "";
  show("step-rows", false);
  $("load-msg").replaceChildren(banner("ok", "Cleared.", "Nothing from this session remains in the page."));
}

function loadText(text, name, label) {
  try {
    const { rows, total, totals, examples } = rowsFromCsv(text);
    const notes = [`Loaded ${rows.length} rows from ${label}.`];
    if (examples) notes.push("The template’s example row was left out.");
    if (totals > 1) notes.push("Only the first total row was used.");
    startRows(rows, total, name, banner("info", "Check each row against your documents.", notes.join(" ")));
  } catch (e) {
    if (!(e instanceof Refusal)) throw e;
    $("load-msg").replaceChildren(banner("bad", "This file doesn’t match the template.", e.message));
  }
}

function init() {
  for (const id of ["csv-file", "btn-empty", "btn-sample"]) $(id).disabled = false;  // ready: the page works only once this script runs
  $("csv-file").addEventListener("change", () => {
    const file = $("csv-file").files[0];
    if (!file) return;
    if (file.size > 1_000_000) { $("load-msg").replaceChildren(banner("bad", "File too large.", "The template should be well under 1 MB.")); return; }
    const reader = new FileReader();
    reader.onload = () => loadText(String(reader.result), file.name.replace(/\.[^.]*$/, "").replace(/[^A-Za-z0-9_.-]/g, "_").slice(0, 60) || "file", "your file");
    reader.readAsText(file, "utf-8");
  });
  $("btn-sample").addEventListener("click", () => loadText(SAMPLE_CSV, "example", "the synthetic example"));
  $("btn-empty").addEventListener("click", () => startRows([emptyRow("bill"), emptyRow("eob")], "", "typed",
    banner("info", "Empty table ready.", "Add one row per line on your bill and on your EOB.")));
  $("btn-add-bill").addEventListener("click", () => { state.rows.push(emptyRow("bill")); renderRows(); invalidate(); });
  $("btn-add-eob").addEventListener("click", () => { state.rows.push(emptyRow("eob")); renderRows(); invalidate(); });
  $("stated-total").addEventListener("input", invalidate);
  $("btn-check").addEventListener("click", check);
  for (const id of ["provider", "patient", "statement-date"]) $(id).addEventListener("input", updateLetter);
  $("read-it").addEventListener("change", () => { $("btn-approve").disabled = !$("read-it").checked || !state.draft || !!state.approvedHash; });
  $("btn-approve").addEventListener("click", approve);
  $("btn-copy").addEventListener("click", async () => {
    if (!state.draft || state.approvedHash !== state.viewHash) return;
    try { await navigator.clipboard.writeText(state.draft.letter_text + "\n"); $("approve-msg").textContent = "Copied."; }
    catch { $("approve-msg").textContent = "Copy failed. Use the download instead."; }
  });
  $("btn-clear").addEventListener("click", clearAll);
}

if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
else init();
