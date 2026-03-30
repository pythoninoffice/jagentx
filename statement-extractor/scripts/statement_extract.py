#!/usr/bin/env python3
import argparse
import csv
import json
import re
import subprocess
from pathlib import Path
from collections import defaultdict

MONTH_MAP = {
    "january": "01", "february": "02", "march": "03", "april": "04",
    "may": "05", "june": "06", "july": "07", "august": "08",
    "september": "09", "october": "10", "november": "11", "december": "12",
}

DEFAULT_RULES = {
    "digital": [
        {"name": "ChatGPT/OpenAI", "regex": r"CHATGPT\s+SUBSCRIPTION|\bOPENAI\b"},
        {"name": "DigitalOcean", "regex": r"DIGITALOCEAN"},
        {"name": "Twitter/X", "regex": r"TWITTER\s+PAID\s+FEATURES|\bX\.COM\b|\bTWITTER\b"},
        {"name": "Ezoic", "regex": r"EZOIC\s+PREMIUM"},
        {"name": "Ubersuggest", "regex": r"UBERSUGGEST"},
        {"name": "Amazon Prime", "regex": r"AMAZON\.CA\s+PRIME\s+MEMBER|PRIME\s+MEMBER"},
        {"name": "Microsoft", "regex": r"MICROSOFT\*MICROSOFT|\bMICROSOFT\b"},
        {"name": "Namecheap", "regex": r"NAME[-\s]*CHEAP(?:\.COM)?"},
        {"name": "Typeform", "regex": r"TYPEFORM"},
        {"name": "ElevenLabs", "regex": r"ELEVEN\s*LABS|ELEVENLABS"},
        {"name": "Grammarly", "regex": r"GRAMMARLY"},
        {"name": "Retell AI", "regex": r"RETELL"},
        {"name": "Paperspace", "regex": r"PAPERSPACE"},
        {"name": "Medium", "regex": r"\bMEDIUM\b"},
    ],
    "interest": [
        {"name": "Total Interest", "regex": r"TOTAL\s+INTEREST\s+THIS\s+PERIOD"},
        {"name": "Total Interest", "regex": r"PLC\s+INTEREST\s+CHARGED"},
    ],
}

AMOUNT_INLINE_RE = re.compile(r"\$?\s*([0-9]{1,3}(?:,[0-9]{3})*\.[0-9]{2})\s*$")
DATE_RE_LAYOUT = re.compile(r"Statement\s+Date\s+([A-Za-z]+)\s+\d{1,2},\s*(\d{4})", re.I)
DATE_RE_RAW = re.compile(r"Statement\s*Date\s*\n\s*([A-Za-z]+)\s+\d{1,2},\s*(\d{4})", re.I | re.M)
DATE_RE_PERIOD = re.compile(r"Prepared\s+for:.*?\bto\b\s+([A-Za-z]+)\s+\d{1,2},\s*(\d{4})", re.I)


def read_pdf_text(pdf: Path):
    layout = subprocess.check_output(["pdftotext", "-layout", str(pdf), "-"], text=True, errors="ignore")
    raw = subprocess.check_output(["pdftotext", str(pdf), "-"], text=True, errors="ignore")
    return layout, raw


def parse_statement_month(layout_text: str, raw_text: str):
    m = DATE_RE_RAW.search(raw_text) or DATE_RE_LAYOUT.search(layout_text) or DATE_RE_PERIOD.search(layout_text)
    if not m:
        return ""
    month = m.group(1).strip().lower()
    year = m.group(2).strip()
    mm = MONTH_MAP.get(month)
    if not mm:
        return ""
    return f"{year}-{mm}"


def parse_amount_in_line(line: str):
    m = AMOUNT_INLINE_RE.search(line)
    if not m:
        return None
    return float(m.group(1).replace(",", ""))


def find_amount_near(lines, idx, window=3):
    # same line first
    v = parse_amount_in_line(lines[idx])
    if v is not None:
        return v
    # look forward first, then backward
    for d in range(1, window + 1):
        if idx + d < len(lines):
            v = parse_amount_in_line(lines[idx + d])
            if v is not None:
                return v
    for d in range(1, window + 1):
        if idx - d >= 0:
            v = parse_amount_in_line(lines[idx - d])
            if v is not None:
                return v
    return None


def compile_rules(rule_defs):
    out = []
    for r in rule_defs:
        out.append({"name": r["name"], "regex": re.compile(r["regex"], re.I)})
    return out


def load_rules(mode: str, rules_file: Path | None):
    if rules_file:
        data = json.loads(rules_file.read_text())
        return compile_rules(data[mode])
    return compile_rules(DEFAULT_RULES[mode])


def extract(folder: Path, mode: str, rules, glob_pat: str):
    rows = defaultdict(lambda: defaultdict(float))  # rows[ym][metric]
    files = sorted(folder.glob(glob_pat))

    for pdf in files:
        layout, raw = read_pdf_text(pdf)
        ym = parse_statement_month(layout, raw)
        if not ym:
            continue

        lines = layout.splitlines()
        hits_for_interest = []

        for i, line in enumerate(lines):
            for rule in rules:
                if rule["regex"].search(line):
                    amt = find_amount_near(lines, i, window=4)
                    if amt is None:
                        continue
                    if mode == "interest":
                        hits_for_interest.append(amt)
                    else:
                        rows[ym][rule["name"]] += amt

        if mode == "interest":
            # Use max hit in statement to avoid counting the descriptive duplicate interest line.
            if hits_for_interest:
                rows[ym]["Total Interest"] = max(rows[ym]["Total Interest"], max(hits_for_interest))

    return rows, files


def write_wide_csv(rows, out_csv: Path):
    metrics = sorted({k for ym in rows for k in rows[ym].keys()})
    with out_csv.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["year_month", *metrics])
        for ym in sorted(rows.keys()):
            vals = []
            for m in metrics:
                v = rows[ym].get(m, 0.0)
                vals.append(f"{v:.2f}" if v else "")
            w.writerow([ym, *vals])


def write_long_csv(rows, out_csv: Path):
    with out_csv.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["year_month", "metric", "amount_cad"])
        for ym in sorted(rows.keys()):
            for metric in sorted(rows[ym].keys()):
                w.writerow([ym, metric, f"{rows[ym][metric]:.2f}"])


def main():
    p = argparse.ArgumentParser(description="Generalizable PDF statement extractor (digital spend / interest).")
    p.add_argument("--input-dir", required=True)
    p.add_argument("--mode", choices=["digital", "interest"], required=True)
    p.add_argument("--glob", default="onlineStatement*.pdf")
    p.add_argument("--rules-file", help="Optional JSON file with custom rules (keys: digital, interest)")
    p.add_argument("--out-wide", required=True, help="Output CSV path (wide format)")
    p.add_argument("--out-long", help="Optional output CSV path (long format)")
    args = p.parse_args()

    folder = Path(args.input_dir)
    rules_file = Path(args.rules_file) if args.rules_file else None
    rules = load_rules(args.mode, rules_file)

    rows, files = extract(folder, args.mode, rules, args.glob)
    write_wide_csv(rows, Path(args.out_wide))
    if args.out_long:
        write_long_csv(rows, Path(args.out_long))

    print(f"Scanned {len(files)} PDFs from {folder}")
    print(f"Wrote wide CSV: {args.out_wide}")
    if args.out_long:
        print(f"Wrote long CSV: {args.out_long}")


if __name__ == "__main__":
    main()
