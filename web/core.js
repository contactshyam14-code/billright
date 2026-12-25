// BillRight in the browser: the arithmetic check, CSV template loading and letter drafting.
// A line-for-line port of the Python reference: billright/reconcile.py, tools.load_own_bill,
// letter.draft_letter and gate.render_view. tests/test_web.py runs every dev and failure case,
// the CSV edge cases and the letters through both and requires identical output.
//
// Money is held as exact integer cents (BigInt), rounded half-even like Python's Decimal.
// This file makes no network requests and stores nothing.

export const TOTAL = "TOTAL";
export const OWN_BILL_COLUMNS = ["source", "line_ref", "date", "code", "description", "units",
  "amount_charged", "allowed", "plan_paid", "you_owe", "network", "place_of_service", "note"];

// ------------------------------------------------------------------ Python-compatible helpers

const PY_WS = "\\s\\u001c-\\u001f\\u0085";
const STRIP_RE = new RegExp(`^[${PY_WS}]+|[${PY_WS}]+$`, "g");
export const pyStrip = (s) => String(s).replace(STRIP_RE, "");

export function pyRepr(s) {
  s = String(s);
  const q = s.includes("'") && !s.includes('"') ? '"' : "'";
  let out = "";
  for (const ch of s) {
    const c = ch.codePointAt(0);
    if (ch === "\\") out += "\\\\";
    else if (ch === q) out += "\\" + q;
    else if (ch === "\n") out += "\\n";
    else if (ch === "\r") out += "\\r";
    else if (ch === "\t") out += "\\t";
    else if (c < 0x20 || c === 0x7f) out += "\\x" + c.toString(16).padStart(2, "0");
    else out += ch;
  }
  return q + out + q;
}

export class ValueError extends Error {}
export class Refusal extends Error {
  constructor(code, message) { super(message); this.code = code; }
}

function pyInt(v) {
  if (typeof v === "number") return Math.trunc(v);
  const s = pyStrip(v);
  if (!/^[+-]?\d+(_\d+)*$/.test(s)) throw new ValueError(`invalid literal for int() with base 10: ${pyRepr(v)}`);
  return parseInt(s.replace(/_/g, ""), 10);
}

const pyStr = (v) => (v === null || v === undefined ? "None" : typeof v === "boolean" ? (v ? "True" : "False") : String(v));
const get = (obj, key, dflt) => (obj && Object.prototype.hasOwnProperty.call(obj, key) ? obj[key] : dflt);

// ------------------------------------------------------------------ money

// A Money is {c: BigInt cents, nz: true for a negative zero}. Python's Decimal keeps "-0.00".
const PREC = 28;
const DEC_RE = /^([+-]?)(?:(\d+(?:_\d+)*)(?:\.(\d+(?:_\d+)*)?)?|\.(\d+(?:_\d+)*))(?:[eE]([+-]?\d+(?:_\d+)*))?$/;

function quantize(sign, digits, exp) {
  // value = sign * digits * 10^exp, rounded half-even to exponent -2
  digits = digits.replace(/^0+/, "");
  let c;
  if (!digits) c = 0n;
  else if (exp >= -2) {
    if (digits.length + exp + 2 > PREC) return null;
    c = BigInt(digits) * 10n ** BigInt(exp + 2);
  } else {
    const shift = -2 - exp;
    if (shift > digits.length + 1) c = 0n;
    else {
      const d = BigInt(digits), p = 10n ** BigInt(shift);
      let q = d / p;
      const r2 = (d % p) * 2n;
      if (r2 > p || (r2 === p && q % 2n === 1n)) q += 1n;
      c = q;
    }
  }
  if (c.toString().length > PREC) return null;
  const neg = sign === "-";
  return { c: neg ? -c : c, nz: neg && c === 0n };
}

export function money(value) {
  let text = pyStrip(pyStr(value));
  if (!text) return { c: 0n, nz: false };
  text = pyStrip(text.replace(/\$/g, "").replace(/,/g, ""));
  const m = DEC_RE.exec(text);
  const err = () => new ValueError(`not a money amount: ${pyRepr(value)}`);
  if (!m) throw err();  // also NaN, sNaN and Infinity: Python rejects them as not finite
  const [, sign, intPart, fracPart, onlyFrac, expPart] = m;
  const frac = (fracPart ?? onlyFrac ?? "").replace(/_/g, "");
  const digits = (intPart ?? "").replace(/_/g, "") + frac;
  const exp = (expPart ? parseInt(expPart.replace(/_/g, ""), 10) : 0) - frac.length;
  const q = quantize(sign, digits, exp);
  if (!q) throw err();
  return q;
}

export function fmt(m) {
  const neg = m.c < 0n || m.nz;
  const a = (m.c < 0n ? -m.c : m.c).toString().padStart(3, "0");
  return `${neg ? "-" : ""}${a.slice(0, -2)}.${a.slice(-2)}`;
}

const ZERO = { c: 0n, nz: false };
const sub = (a, b) => {
  const c = a.c - b.c;
  return { c, nz: c === 0n && a.c === 0n && a.nz && b.c === 0n && !b.nz };
};
const add = (a, b) => {
  const c = a.c + b.c;
  return { c, nz: c === 0n && a.c === 0n && a.nz && b.c === 0n && b.nz };
};

// ------------------------------------------------------------------ the arithmetic check

export function hasStatedTotal(c) {
  const v = get(c.bill, "stated_total_due", undefined);
  return v !== undefined && v !== null && pyStrip(pyStr(v)) !== "";
}

/** Facts and the arithmetic verdict for every bill line, plus the total, in bill order. */
export function analyzeEntries(c) {
  const eobLines = c.eob.lines;
  const used = new Set();
  const seen = [];
  const out = new Map();
  for (const b of c.bill.lines) {
    const due = money(b.patient_amount_due);
    const match = eobLines.find((e) => !used.has(e.line_id) && e.date === b.date && e.code === b.code) ?? null;
    const twin = seen.find((s) => ["date", "code", "units"].every((k) => pyStr(s[k]) === pyStr(b[k]))
      && money(s.charge).c === money(b.charge).c) ?? null;
    const facts = {
      line_id: b.line_id, date: b.date, code: b.code, units_billed: pyInt(b.units),
      charge: fmt(money(b.charge)), you_owe_per_bill: fmt(due),
      place_of_service: get(b, "place_of_service", ""),
      identical_earlier_bill_line: twin ? twin.line_id : null,
      eob_match: null,
    };
    facts.identical_earlier_line_eob_match = twin ? out.get(twin.line_id).eob_line : null;
    let rule = null, amount = ZERO, eobId = null;
    if (match) {
      used.add(match.line_id);
      const resp = money(match.patient_responsibility);
      const diff = sub(due, resp);
      facts.eob_match = {
        line_id: match.line_id, units: pyInt(match.units),
        billed: fmt(money(match.billed)), allowed: fmt(money(match.allowed)),
        patient_responsibility: fmt(resp), network: get(match, "network", ""),
      };
      facts.difference_bill_minus_eob = fmt(diff);
      eobId = match.line_id;
      if (diff.c > 0n) {
        amount = diff;
        if (pyInt(b.units) > pyInt(match.units)) rule = "units_mismatch";
        else if (get(match, "network", undefined) === "out-of-network"
          && get(b, "place_of_service", undefined) === "emergency department") rule = "possible_surprise_bill";
        else rule = "balance_billing";
      }
    } else if (twin && out.get(twin.line_id).eob_line) {
      rule = "duplicate_charge"; amount = due; eobId = out.get(twin.line_id).eob_line;
    } else if (due.c > 0n) {
      rule = "not_on_eob"; amount = due;
    }
    out.set(b.line_id, { facts, rule, amount, eob_line: eobId });
    seen.push(b);
  }
  let lineSum = ZERO;
  for (const b of c.bill.lines) lineSum = add(lineSum, money(b.patient_amount_due));
  if (!hasStatedTotal(c)) {
    out.set(TOTAL, {
      facts: { line_id: TOTAL, stated_total_due: null, sum_of_line_amounts_due: fmt(lineSum), difference: null },
      rule: null, amount: ZERO, eob_line: null,
    });
    return out;
  }
  const stated = money(c.bill.stated_total_due);
  const diff = sub(stated, lineSum);
  out.set(TOTAL, {
    facts: { line_id: TOTAL, stated_total_due: fmt(stated), sum_of_line_amounts_due: fmt(lineSum), difference: fmt(diff) },
    rule: diff.c > 0n ? "total_mismatch" : null, amount: diff.c > 0n ? diff : ZERO, eob_line: null,
  });
  return out;
}

export function reconcile(c) {
  const issues = [];
  for (const [lineId, a] of analyzeEntries(c)) {
    if (a.rule) issues.push({ rule: a.rule, bill_lines: lineId === TOTAL ? [] : [lineId],
      eob_lines: a.eob_line ? [a.eob_line] : [], amount: a.amount });
  }
  return issues;
}

export const issueDict = (i) => ({ rule: i.rule, bill_lines: [...i.bill_lines], eob_lines: [...i.eob_lines], amount: fmt(i.amount) });

export function verifyClaim(c, rule, lineId, eobLine, amount) {
  const a = analyzeEntries(c).get(lineId);
  if (!a) return [false, null, `unknown line ${lineId}`];
  let claimed;
  try { claimed = typeof amount === "object" ? amount : money(amount); } catch (e) { return [false, a.rule ? a.amount : null, e.message]; }
  if (a.rule === null) return [false, null, `arithmetic finds no issue on ${lineId}`];
  if (rule !== a.rule) return [false, a.amount, `arithmetic says ${a.rule}, claim says ${rule}`];
  if (claimed.c !== a.amount.c) return [false, a.amount, `claimed ${fmt(claimed)}, arithmetic ${fmt(a.amount)}`];
  if ((eobLine || null) !== (a.eob_line || null)) return [false, a.amount, `claimed EOB line ${eobLine || "-"}, arithmetic ${a.eob_line || "-"}`];
  return [true, a.amount, "ok"];
}

// ------------------------------------------------------------------ CSV template (tools.load_own_bill)

function splitlines(text) {
  const parts = text.split(/\r\n|[\n\r\u000b\u000c\u001c\u001d\u001e\u0085\u2028\u2029]/);
  if (parts.length && parts[parts.length - 1] === "") parts.pop();
  return parts;
}

/** Python's csv.reader with the default (excel) dialect, non-strict. */
export function parseCsv(text) {
  const records = [];
  let rec = [], field = "", state = "start_record";
  const endField = () => { rec.push(field); field = ""; };
  const endRecord = () => { if (state !== "start_record" || rec.length) { endField(); } records.push(rec); rec = []; };
  for (const ch of text) {
    switch (state) {
      case "start_record":
        if (ch === "\n" || ch === "\r") { records.push([]); break; }
        state = "start_field";
      // falls through
      case "start_field":
        if (ch === '"') state = "in_quoted";
        else if (ch === ",") { endField(); state = "start_field"; }
        else if (ch === "\n" || ch === "\r") { endField(); records.push(rec); rec = []; state = "start_record"; }
        else { field += ch; state = "in_field"; }
        break;
      case "in_field":
        if (ch === ",") { endField(); state = "start_field"; }
        else if (ch === "\n" || ch === "\r") { endField(); records.push(rec); rec = []; state = "start_record"; }
        else field += ch;
        break;
      case "in_quoted":
        if (ch === '"') state = "quote_in_quoted";
        else field += ch;
        break;
      case "quote_in_quoted":
        if (ch === '"') { field += '"'; state = "in_quoted"; }
        else if (ch === ",") { endField(); state = "start_field"; }
        else if (ch === "\n" || ch === "\r") { endField(); records.push(rec); rec = []; state = "start_record"; }
        else { field += ch; state = "in_field"; }
        break;
    }
  }
  if (state !== "start_record") endRecord();
  return records;
}

function place(value) {
  return pyStrip(value).replace(/^[()[\]{}]+|[()[\]{}]+$/g, "").toLowerCase().split(/[\s\u001c-\u001f\u0085]+/).filter(Boolean).join(" ");
}

/** Read the own-bill CSV template into a case, refusing exactly what the Python version refuses. */
export function loadOwnBill(text, name = "typed") {
  const bad = (msg) => new Refusal("refused_bad_template", msg);
  if (text.startsWith("\ufeff")) text = text.slice(1);
  const rows = splitlines(text).filter((ln) => pyStrip(ln) && !ln.replace(new RegExp(`^[${PY_WS}]+`), "").startsWith("#"));
  const records = parseCsv(rows.join("\n"));
  const header = records.length ? records[0] : null;
  if (!header || header.map(pyStrip).join("\u0000") !== OWN_BILL_COLUMNS.join("\u0000")) {
    throw bad("the columns must be exactly: " + OWN_BILL_COLUMNS.join(","));
  }
  const bill = [], eob = [];
  let total = null, totalRowSeen = false, n = 1;
  for (const r of records.slice(1)) {
    if (!r.length) continue;  // csv.DictReader skips empty records
    n += 1;
    const row = {};
    header.forEach((k, i) => { if (k) row[pyStrip(k)] = pyStrip(r[i] ?? ""); });
    if (row.line_ref.toUpperCase() === "EXAMPLE") continue;
    const src = row.source.toLowerCase();
    try {
      if ((src === "bill" || src === "eob") && !row.you_owe) throw new ValueError("enter you_owe, using 0.00 only if the document shows zero");
      if (src === "bill") {
        const line = { line_id: row.line_ref || `B${bill.length + 1}`, date: row.date, code: row.code, description: row.description };
        line.units = pyInt(row.units || 1);
        line.charge = fmt(money(row.amount_charged));
        line.patient_amount_due = fmt(money(row.you_owe));
        line.place_of_service = place(row.place_of_service);
        line.note = row.note;
        bill.push(line);
      } else if (src === "eob") {
        const line = { line_id: row.line_ref || `E${eob.length + 1}`, date: row.date, code: row.code };
        line.units = pyInt(row.units || 1);
        line.billed = fmt(money(row.amount_charged));
        line.allowed = fmt(money(row.allowed));
        line.plan_paid = fmt(money(row.plan_paid));
        line.patient_responsibility = fmt(money(row.you_owe));
        line.network = row.network;
        eob.push(line);
      } else if (src === "bill_total") {
        if (totalRowSeen) throw new ValueError("provide only one bill_total row");
        totalRowSeen = true;
        if (row.you_owe) total = fmt(money(row.you_owe));
      } else {
        throw new ValueError(`source must be bill, eob or bill_total, not ${pyRepr(row.source)}`);
      }
    } catch (e) {
      if (e instanceof ValueError) throw bad(`row ${n}: ${e.message}`);
      throw e;
    }
  }
  if (!bill.length) throw bad("no bill rows found: fill in at least one row with source 'bill' (see templates/OWN-BILL-GUIDE.md)");
  const ids = bill.map((l) => l.line_id);
  if (new Set(ids).size !== ids.length || ids.includes(TOTAL)) throw bad("line_ref values on bill rows must be unique");
  const eobIds = eob.map((l) => l.line_id);
  if (new Set(eobIds).size !== eobIds.length) throw bad("line_ref values on EOB rows must be unique");
  const c = { case_id: `own-${name}`, own_bill: true, patient: { name: "[your name]" },
    bill: { provider: "[provider]", lines: bill }, eob: { lines: eob } };
  if (total !== null) c.bill.stated_total_due = total;
  return c;
}

// ------------------------------------------------------------------ letter and approval view

export const NOT_CHECKED = [
  "whether the care was medically necessary (out of scope)",
  "whether the codes on the bill describe the care you actually received",
  "your deductible, out-of-pocket maximum or plan rules beyond this EOB",
  "state law and the No Surprises Act: possible issues are worth asking about, not legal findings",
];

export const RULE_TEXT = {
  duplicate_charge: "appears to be billed twice; the EOB shows this service once",
  not_on_eob: "does not appear on my insurer's Explanation of Benefits",
  units_mismatch: "lists more units than my insurer's EOB",
  possible_surprise_bill: "is an out-of-network emergency charge billed above my EOB patient "
    + "responsibility; I would like to ask whether surprise-billing protections apply",
  balance_billing: "asks me to pay more than my patient responsibility on the EOB",
  total_mismatch: "the total amount due does not equal the sum of the line amounts",
};

export async function sha256(text) {
  const buf = await globalThis.crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

// json.dumps(..., sort_keys=True) with Python's default separators and ensure_ascii
function pyJson(v) {
  if (v === null) return "null";
  if (Array.isArray(v)) return "[" + v.map(pyJson).join(", ") + "]";
  if (typeof v === "object") return "{" + Object.keys(v).sort().map((k) => pyJson(k) + ": " + pyJson(v[k])).join(", ") + "}";
  if (typeof v === "string") return JSON.stringify(v).replace(/[\u007f-\uffff]/g, (ch) => "\\u" + ch.charCodeAt(0).toString(16).padStart(4, "0"));
  return JSON.stringify(v);
}

function verified(c, issues) {
  if (!hasStatedTotal(c) || !c.eob.lines.length) throw new ValueError("refusing to draft until the stated total and EOB are available");
  const out = [];
  for (const i of issues) {
    const line = i.bill_lines.length ? i.bill_lines[0] : TOTAL;
    const eob = i.eob_lines.length ? i.eob_lines[0] : "";
    const [ok, amount, reason] = verifyClaim(c, i.rule, line, eob, i.amount);
    if (!ok) throw new ValueError(`refusing to draft: ${reason}`);
    out.push({ ...i, amount });
  }
  const key = (i) => pyJson(issueDict(i));
  const expected = reconcile(c).map(key);
  const got = out.map(key);
  if (got.length !== expected.length || new Set(got).size !== new Set(expected).size || got.some((k) => !expected.includes(k))) {
    throw new ValueError("refusing to draft until all issues agree with the arithmetic");
  }
  return out;
}

/** The dispute letter. Every amount comes from the arithmetic check, never from typed text. */
export async function draftLetter(c, issues) {
  issues = verified(c, issues);
  if (!issues.length) throw new ValueError("no issues to dispute");
  let total = ZERO;
  for (const i of issues) total = add(total, i.amount);
  const bill = c.bill;
  const body = [
    `To: Billing Office, ${bill.provider}`,
    `Re: Statement dated ${get(bill, "statement_date", "(date not given)")}`,
    "",
    "Hello,",
    "",
    "I compared my itemized bill with my insurer's Explanation of Benefits and found",
    "possible errors. Please review the following and send me a corrected bill:",
    "",
  ];
  issues.forEach((i, n) => {
    const where = i.bill_lines.length ? `Line ${i.bill_lines.join(", ")}` : "The bill total";
    body.push(`${n + 1}. ${where} ${RULE_TEXT[i.rule]}. Amount in question: $${fmt(i.amount)}.`);
  });
  body.push("", `Total amount in question: $${fmt(total)}.`, "",
    "Please put any collection activity on hold while this is reviewed, and send me an",
    "itemized explanation of any charge you believe is correct.", "", "Thank you,",
    get(get(c, "patient", {}), "name", "[your name]"));
  const dicts = issues.map(issueDict);
  const digest = (await sha256(pyJson(dicts))).slice(0, 10);
  return {
    coverage_verified: true,
    draft_id: `${c.case_id}-${digest}`,
    case_id: c.case_id,
    patient: get(get(c, "patient", {}), "name", "(not given)"),
    provider: bill.provider,
    issues: dicts,
    total: fmt(total),
    not_checked: NOT_CHECKED,
    letter_text: body.join("\n"),
  };
}

export const PYTHON_APPROVAL_LINE = "Approving writes this letter to the outbox folder. It does not send it. You send it.";

/** The exact text the person approves. The approval is bound to its SHA-256. The last line says what
 * approving does: the Python app writes to an outbox folder; the browser offers a download. */
export function renderView(d, approvalLine = PYTHON_APPROVAL_LINE) {
  const lines = ["=".repeat(64), "BillRight - approve this dispute letter?", "=".repeat(64),
    `Case: ${d.case_id}    Patient: ${d.patient}`, `Provider: ${d.provider}`, "",
    "FLAGGED ISSUES (amounts recomputed by code from the bill and EOB):"];
  for (const i of d.issues) {
    lines.push(`  - ${i.rule}: bill ${i.bill_lines.join(", ") || "bill total"} / EOB ${i.eob_lines.join(", ") || "-"}: $${i.amount}`);
  }
  lines.push(`  Total possible overcharge: $${d.total}`, "", "NOT CHECKED by BillRight:");
  for (const x of d.not_checked) lines.push(`  - ${x}`);
  lines.push("", "LETTER:", "-".repeat(64), d.letter_text, "-".repeat(64), "",
    approvalLine);
  return lines.join("\n");
}
