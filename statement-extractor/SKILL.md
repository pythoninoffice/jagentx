---
name: statement-extractor
description: Extract monthly amounts from credit card/bank statement PDFs into CSV using rule-based regex matching. Use when you need recurring spend tracking (e.g., subscriptions by merchant) or monthly interest extraction from statement files like onlineStatement*.pdf.
---

# Statement Extractor

Use `scripts/statement_extract.py` for rule-based extraction from statement PDFs.

## Run

```bash
python3 scripts/statement_extract.py \
  --input-dir <folder-with-pdfs> \
  --mode <digital|interest> \
  --out-wide <output-wide.csv> \
  [--out-long <output-long.csv>] \
  [--rules-file <rules.json>] \
  [--glob "onlineStatement*.pdf"]
```

## Modes

- `digital`: Sum matched merchant/service transactions by month (`year_month` rows, service columns).
- `interest`: Extract monthly total interest values (default rules support both `TOTAL INTEREST THIS PERIOD` and `PLC INTEREST CHARGED`).

## Rules

Default rules are built into the script.

To customize, copy and edit:
- `references/statement_rules.template.json`

Then pass:

```bash
--rules-file /absolute/path/to/statement_rules.json
```

Rule format:

```json
{
  "digital": [{ "name": "Service Name", "regex": "PATTERN" }],
  "interest": [{ "name": "Total Interest", "regex": "PATTERN" }]
}
```

## Output

- Wide CSV: `year_month` + metric columns
- Optional long CSV: `year_month, metric, amount_cad`

## Notes

- Uses `pdftotext` (`-layout` + raw extraction) for better table parsing.
- Amount parsing uses posted statement amounts with decimal currency values.
- Statement month is parsed from `Statement Date` (with fallbacks).
- For `interest`, the extractor keeps the max detected interest-like amount per statement to avoid duplicate descriptive lines.
