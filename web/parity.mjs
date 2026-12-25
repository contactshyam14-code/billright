// Test harness for tests/test_web.py: reads a JSON job on stdin, runs web/core.js, prints JSON.
// Not part of the published page.
import { money, fmt, analyzeEntries, loadOwnBill, reconcile, draftLetter, renderView, sha256 } from "./core.js";

const job = JSON.parse(await new Promise((ok) => { let s = ""; process.stdin.setEncoding("utf8"); process.stdin.on("data", (d) => (s += d)); process.stdin.on("end", () => ok(s)); }));
const out = {};
if (job.money) out.money = job.money.map((v) => { try { return { ok: fmt(money(v)) }; } catch (e) { return { error: e.message }; } });
if (job.analyze) out.analyze = job.analyze.map((c) => Object.fromEntries([...analyzeEntries(c)].map(([k, a]) =>
  [k, { facts: a.facts, rule: a.rule, amount: fmt(a.amount), eob_line: a.eob_line }])));
if (job.csv) out.csv = job.csv.map(({ name, text }) => { try { return { case: loadOwnBill(text, name) }; } catch (e) { if (!e.code) throw e; return { error: { code: e.code, message: e.message } }; } });
if (job.letter) {
  out.letter = [];
  for (const c of job.letter) {
    try {
      const d = await draftLetter(c, reconcile(c));
      const view = renderView(d);
      out.letter.push({ draft_id: d.draft_id, letter_text: d.letter_text, total: d.total, issues: d.issues, view, view_hash: await sha256(view) });
    } catch (e) { if (e.code || e.constructor.name !== "ValueError") throw e; out.letter.push({ error: e.message }); }
  }
}
if (job.labels) out.labels = await import("./labels.js").then((m) => ({ RULE_LABEL: m.RULE_LABEL, RULE_EXPLAIN: m.RULE_EXPLAIN, NEXT_STEPS: m.NEXT_STEPS, CMS_NSA: m.CMS_NSA, SAMPLE_CSV: m.SAMPLE_CSV }));
process.stdout.write(JSON.stringify(out));
