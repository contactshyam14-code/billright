// Rows from PDF text, without AI, plus the code check the Python scan runs before a person
// confirms the rows (gate G0). checkRows, numbersIn and blocking are ports of
// billright/extract.py; tests/test_web_pdf.py requires identical results.
//
// The row finder is plain pattern matching. It expects one service per text line: an optional
// line number, a date, a code, a description, units, then amounts. Lines it cannot read are
// returned in `unread` so the person can add them by hand. Every row must be checked by a person.
import { ValueError, fmt, money, pyStrip } from "./core.js";

// ------------------------------------------------------------------ G0 check (extract.check_rows)

const NUM = /\$?\s*(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d{1,2}))?/g;

/** Every number in the text, as exact cents keyed by value (extract.numbers_in). */
export function numbersIn(text) {
  const found = new Map();
  for (const m of String(text).matchAll(NUM)) {
    const v = money(m[1].replace(/,/g, "") + "." + (m[2] || "0"));
    found.set(v.c.toString(), v);
  }
  return found;
}

export function parseMoney(value) {
  const v = pyStrip(value || "").replace(/\$/g, "").replace(/,/g, "");
  if (v === "") return null;
  try {
    return money(v);
  } catch (e) {
    if (e instanceof ValueError) throw new ValueError(`'${value}' is not an amount`);
    throw e;
  }
}

const MONEY_COLS = { bill: ["amount_charged", "you_owe"], eob: ["amount_charged", "allowed", "plan_paid", "you_owe"], bill_total: ["you_owe"] };

/** One list of problems per row. An empty list means code found no problem. */
export function checkRows(rows, text) {
  const seen = numbersIn(text);
  return rows.map((r) => {
    const p = [];
    const get = (k) => (r[k] === undefined || r[k] === null ? undefined : r[k]);
    const src = (get("source") ?? "").toLowerCase();
    if (!["bill", "eob", "bill_total"].includes(src)) p.push("source must be bill, eob or bill_total");
    const amounts = {};
    for (const col of MONEY_COLS[src] ?? []) {
      try {
        amounts[col] = parseMoney(get(col) ?? "");
      } catch (e) {
        if (!(e instanceof ValueError)) throw e;
        p.push(e.message);
        continue;
      }
      if (amounts[col] === null) p.push(`${col} is empty`);
      else if (text && !seen.has(amounts[col].c.toString())) p.push(`${col} ${fmt(amounts[col])} does not appear in your document`);
    }
    if (src === "bill" || src === "eob") {
      if (!/^\d{4}-\d{2}-\d{2}$/.test(get("date") ?? "")) p.push("date must be YYYY-MM-DD");
      if (!get("code")) p.push("code is empty");
      if (get("units") && !/^\d+$/.test(get("units"))) p.push("units must be a whole number");
    }
    if (src === "eob" && ["allowed", "plan_paid", "you_owe"].every((c) => amounts[c] !== undefined && amounts[c] !== null)) {
      if (amounts.allowed.c !== amounts.plan_paid.c + amounts.you_owe.c) p.push("allowed should equal plan paid + you owe");
    }
    if (src === "bill" && !get("place_of_service")) p.push("place of service is empty, so emergency charges cannot be recognised");
    if (src === "eob" && !["in-network", "out-of-network"].includes(get("network"))) p.push("network must be in-network or out-of-network");
    return p;
  });
}

/** Problems the check cannot run with, as opposed to warnings the person may accept (extract.blocking). */
export function blocking(problem) {
  return !(problem.endsWith("does not appear in your document") || problem.startsWith("allowed should equal")
    || problem.startsWith("place of service is empty"));
}

// ------------------------------------------------------------------ row finder

const DATE = /(?<![\d/])(\d{4}-\d{2}-\d{2}|\d{1,2}\/\d{1,2}\/(?:\d{4}|\d{2}))(?![\d/])/;
const AMOUNT = /\(?\$?\s*-?(?:\d{1,3}(?:,\d{3})+|\d+)\.\d{2}\)?(?![\d])/g;
const LINE_REF = /^\s*([A-Za-z]{0,2}\d{1,4})\s+$/;
const CODE = /^[A-Za-z0-9][A-Za-z0-9.-]*$/;
const TOTAL_LINE = /\b(?:amount|balance|total)\s+(?:now\s+)?(?:due|owed)\b|\byou\s+owe\b|\bpay\s+this\s+amount\b/i;

function isoDate(d) {
  if (/^\d{4}-\d{2}-\d{2}$/.test(d)) return d;
  let [m, day, y] = d.split("/");
  if (y.length === 2) y = "20" + y;
  return `${y}-${m.padStart(2, "0")}-${day.padStart(2, "0")}`;
}

function amountValue(raw) {
  const neg = raw.includes("(") && raw.includes(")");
  const v = raw.replace(/[()$,\s]/g, "");
  return neg && !v.startsWith("-") ? "-" + v : v;
}

function network(text) {
  if (/out[\s-]*of[\s-]*network|\bOON\b/i.test(text)) return "out-of-network";
  if (/in[\s-]*network|\bINN\b/i.test(text)) return "in-network";
  return pyStrip(text);
}

const emptyRow = (source) => ({ source, line_ref: "", date: "", code: "", description: "", units: "", amount_charged: "",
  allowed: "", plan_paid: "", you_owe: "", network: "", place_of_service: "", note: "" });

/** Read one text line as a row, or return null. */
export function rowFromLine(line, kind) {
  const d = DATE.exec(line);
  if (!d) return null;
  const before = line.slice(0, d.index);
  const rest = line.slice(d.index + d[0].length);
  const amounts = [...rest.matchAll(AMOUNT)];
  if (amounts.length < 2) return null;
  const head = rest.slice(0, amounts[0].index);
  const tail = rest.slice(amounts[amounts.length - 1].index + amounts[amounts.length - 1][0].length);
  const words = head.trim().split(/\s+/).filter(Boolean);
  if (!words.length || !CODE.test(words[0]) || !/\d/.test(words[0])) return null;
  const row = emptyRow(kind);
  const ref = LINE_REF.exec(before);
  row.line_ref = ref ? ref[1] : "";
  row.date = isoDate(d[1]);
  row.code = words[0];
  const middle = words.slice(1);
  if (middle.length && /^\d{1,3}$/.test(middle[middle.length - 1])) row.units = middle.pop();
  row.description = middle.join(" ");
  const vals = amounts.map((a) => amountValue(a[0]));
  row.amount_charged = vals[0];
  row.you_owe = vals[vals.length - 1];
  const trailing = pyStrip(tail).replace(/^[()[\]{}]+|[()[\]{}]+$/g, "");
  if (kind === "eob") {
    if (vals.length >= 3) row.allowed = vals[1];
    if (vals.length >= 4) row.plan_paid = vals[2];
    row.network = network(tail);
  } else {
    row.place_of_service = trailing || (/\(([^)]+)\)/.exec(line)?.[1] ?? "");
  }
  return row;
}

/** Rows, the bill's printed total, and lines with a date and an amount that were not read. */
export function findRows(lines, kind) {
  const rows = [], unread = [];
  let total = "";
  for (const line of lines) {
    const row = rowFromLine(line, kind);
    if (row) { rows.push(row); continue; }
    const hasDate = DATE.test(line);
    const amounts = [...line.matchAll(AMOUNT)];
    if (!hasDate && amounts.length && kind === "bill" && TOTAL_LINE.test(line)) {
      total = amountValue(amounts[amounts.length - 1][0]);
    } else if (hasDate && amounts.length) {
      unread.push(pyStrip(line));
    }
  }
  return { rows, total, unread };
}
