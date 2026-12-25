// Labels and advice shown with each flag. tests/test_web.py checks they match billright/ui.py.
export const RULE_LABEL = {
  "duplicate_charge": "Billed twice",
  "not_on_eob": "Not on your EOB",
  "units_mismatch": "Extra units",
  "possible_surprise_bill": "Possible surprise bill",
  "balance_billing": "Billed above your share",
  "total_mismatch": "Total doesn't add up"
};

export const RULE_EXPLAIN = {
  "duplicate_charge": "The same service appears twice on the bill.",
  "not_on_eob": "There is no matching service on the EOB.",
  "units_mismatch": "The bill lists more units than the EOB.",
  "possible_surprise_bill": "An emergency charge exceeds your out-of-network EOB share.",
  "balance_billing": "The bill asks you to pay more than your share on the EOB.",
  "total_mismatch": "The printed total exceeds the sum of the line amounts."
};

export const NEXT_STEPS = {
  "duplicate_charge": "Call the provider's billing office, give them the line number, and ask them to remove the repeated charge.",
  "not_on_eob": "Ask the provider whether they billed your insurer for this service, and ask your insurer whether they received the claim.",
  "units_mismatch": "Ask the billing office for the record showing how many units you received, and to correct the bill to match your EOB.",
  "possible_surprise_bill": "Ask your insurer whether federal surprise-billing protections apply to this emergency charge.",
  "balance_billing": "Ask the billing office why you are asked to pay more than the patient responsibility on your EOB, and to correct it if it's an error.",
  "total_mismatch": "Ask for a corrected statement whose total equals the sum of its lines."
};

export const CMS_NSA = "https://www.cms.gov/nosurprises/consumer-protections/what-are-the-new-protections";

// data/samples/sample-own-bill.csv (synthetic), embedded because this page may not fetch anything.
export const SAMPLE_CSV = "# SYNTHETIC\nsource,line_ref,date,code,description,units,amount_charged,allowed,plan_paid,you_owe,network,place_of_service,note\nbill,B1,2026-03-19,SYN-0301,Basic blood panel,1,60.00,,,15.46,,emergency department,\nbill,B2,2026-03-19,SYN-0601,IV fluids - first hour,2,706.00,,,61.28,,emergency department,\nbill,B3,2026-03-19,SYN-0601,IV fluids - first hour,2,706.00,,,61.28,,emergency department,\nbill,B4,2026-03-19,SYN-0304,Strep or flu rapid test,1,42.00,,,3.30,,emergency department,\nbill,B5,2026-03-19,SYN-0303,Urine test,1,79.00,,,9.07,,emergency department,\nbill,B6,2026-03-19,SYN-0403,Abdominal ultrasound,1,478.00,,,66.92,,emergency department,\nbill,B7,2026-03-19,SYN-0402,Ankle or wrist X-ray,1,234.00,,,148.92,,emergency department,\nbill,B8,2026-03-19,SYN-0302,Comprehensive blood panel,2,334.00,,,48.56,,emergency department,\nbill_total,,,,,,,,,414.79,,,\neob,E1,2026-03-19,SYN-0601,IV fluids - first hour,2,706.00,306.40,245.12,61.28,in-network,,\neob,E2,2026-03-19,SYN-0303,Urine test,1,79.00,45.35,36.28,9.07,in-network,,\neob,E3,2026-03-19,SYN-0304,Strep or flu rapid test,1,42.00,16.51,13.21,3.30,in-network,,\neob,E4,2026-03-19,SYN-0402,Ankle or wrist X-ray,1,234.00,141.80,85.08,56.72,out-of-network,,\neob,E5,2026-03-19,SYN-0301,Basic blood panel,1,60.00,38.64,23.18,15.46,out-of-network,,\neob,E6,2026-03-19,SYN-0302,Comprehensive blood panel,2,334.00,242.82,194.26,48.56,in-network,,\neob,E7,2026-03-19,SYN-0403,Abdominal ultrasound,1,478.00,334.60,267.68,66.92,in-network,,\n";
