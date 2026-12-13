"""Pull every row of figures out of the CMA's quarterly collective investment scheme (CIS) reports.

The reports changed shape several times between 2019 and 2026, so this script does not try to understand them.
For every line that carries a shilling amount it writes one row per amount, together with the context needed to
interpret it later in dbt:

  * the period the report covers ("PERIOD ENDED JUNE 30, 2026");
  * the table captions just above and just below the line (CIS reports put captions under their tables);
  * for wide tables, the quarter printed in the header above the amount;
  * for tall tables whose rows are quarters, the column names in the header above.

It also captures the "Average Yield of Money Market Funds" table, which only the 2019 and early 2020 reports carry.

Usage: python -I ingest/extract_cis.py
"""
import csv
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "cis"
OUT = ROOT / "data" / "extracted"

MONTHS = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
PERIOD_ENDED = re.compile(r"PERIOD ENDED\s+([A-Za-z]+)\s+(\d{1,2}),?\s+(\d{4})", re.I)
# Quarter labels in headers and in the first column of tall tables: Mar-20, Dec 24, Sept-24, June-25.
QUARTER_LABEL = re.compile(r"(?<![A-Za-z])(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?[\s-]?'?(\d{4}|\d{2})(?![\d,])",
                           re.I)
AMOUNT = re.compile(r"(?<![\d.,])\d{1,3}(?:,\d{3})+(?:\.\d+)?(?![\d%])")
CAPTION = re.compile(r"\b(Table|Figure)\s*(\d+)\s*:\s*(.+)")
COLUMN_NAMES = [("money_market", r"Money\s*Market"), ("fixed_income", r"Fixed\s*Income|FIF\b"),
                ("special", r"Special"), ("total", r"TOTAL\s*AUM|ASSETS UNDER MANAGEMENT|Total")]


def report_lines(pdf):
    text = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, text=True, check=True).stdout
    return [(page_no, line) for page_no, page in enumerate(text.split("\f"), start=1) for line in page.splitlines()]


def quarter(mon, yy):
    year = yy if len(yy) == 4 else "20" + yy
    return f"{year}-{MONTHS[mon[:3].lower()]:02d}"


def header_periods(line):
    """Quarter labels in a header line with the column where each one is centred."""
    return [((m.start() + m.end()) / 2, quarter(m.group(1), m.group(2))) for m in QUARTER_LABEL.finditer(line)]


def caption_near(lines, i, step, limit=45):
    for j in range(i + step, max(-1, min(len(lines), i + step * limit)), step):
        m = CAPTION.search(lines[j][1])
        if m and "...." not in lines[j][1]:
            return f"{m.group(1)} {m.group(2)}: {m.group(3).strip()}"[:120]
    return ""


def tall_columns(lines, i):
    """Column names for a table whose rows are quarters: read from the nearest header line above."""
    for j in range(i - 1, max(-1, i - 40), -1):
        text = lines[j][1]
        if re.search(r"^\s*Period\b", text) or re.search(r"Money\s*Market\s*Funds?\s{2,}", text):
            names = []
            for name, pattern in COLUMN_NAMES:
                for m in re.finditer(pattern, text, re.I):
                    names.append((m.start(), name))
            # share columns are headed "MMF % of AUM", so fund names appear once, in the order of the amounts
            seen, ordered = set(), []
            for _, name in sorted(names):
                if name not in seen:
                    seen.add(name)
                    ordered.append(name)
            return " | ".join(ordered), text.strip()[:200]
    return "", ""


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    cells = open(OUT / "cis_cells.csv", "w", newline="")
    yields = open(OUT / "cis_yields.csv", "w", newline="")
    cw = csv.DictWriter(cells, ["file", "period_ended", "page", "line", "caption_above", "caption_below",
                                "fund_section", "row_label", "label_above", "row_is_quarter", "column_index", "amount_count", "value_text",
                                "header_quarter", "tall_columns", "header_text"])
    yw = csv.DictWriter(yields, ["file", "period_ended", "page", "line", "observed_on", "row_label",
                                 "daily_yield", "effective_annual_rate"])
    cw.writeheader()
    yw.writeheader()
    for pdf in sorted(RAW.glob("*.pdf")):
        lines = report_lines(pdf)
        full = "\n".join(t for _, t in lines)
        m = PERIOD_ENDED.search(full)
        period_ended = f"{m.group(3)}-{MONTHS[m.group(1)[:3].lower()]:02d}-{int(m.group(2)):02d}"
        last_header, last_header_line = [], -99
        # From 2025 each fund type has its own section ("i. Money Market Funds") listing every fund, closed by
        # its table caption ("Table 11: Money Market Funds"). Rows in between belong to that fund type.
        fund_section = ""
        for i, (page_no, text) in enumerate(lines):
            heading = re.match(r"^\s*[ivx]+\.\s+(Money Market|Fixed Income|Equity|Balanced|Special) Funds", text, re.I)
            if heading:
                fund_section = heading.group(1).lower().replace(" ", "_")
            elif fund_section and re.search(r"Table\s*\d+\s*:", text):
                fund_section = ""
            amounts = list(AMOUNT.finditer(text))
            periods = header_periods(text)
            if len(periods) >= 2 and not amounts:
                last_header, last_header_line = periods, i
                continue
            y = re.search(r"Average Money Market Funds?\s*\(?(KES|USD|KSH)\)?\s+(\d+\.\d+)%\s+(\d+\.\d+)%", text, re.I)
            if y:
                observed = re.search(r"on\s+([A-Za-z]+\s+\d{1,2},?\s+\d{4})", "\n".join(t for _, t in lines[max(0, i - 6):i]))
                yw.writerow({"file": pdf.name, "period_ended": period_ended, "page": page_no, "line": i + 1,
                             "observed_on": observed.group(1) if observed else "", "row_label": y.group(1).upper(),
                             "daily_yield": y.group(2), "effective_annual_rate": y.group(3)})
                continue
            if not amounts:
                continue
            label_text = text[:amounts[0].start()]
            row_quarter = QUARTER_LABEL.match(label_text.strip())
            label = re.sub(r"^\s*(?:#?\d{1,3}\s*[.)]\s*|\d{1,3}\s{2,})", "", label_text).strip()
            label = re.sub(r"\s{2,}", " | ", label)
            is_quarter = bool(row_quarter) and row_quarter.end() == len(label_text.strip())
            tall, header_text = tall_columns(lines, i) if is_quarter else ("", "")
            prev = lines[i - 1][1] if i else ""
            label_above = "" if AMOUNT.search(prev) or header_periods(prev) else re.sub(r"\s{2,}", " | ", prev.strip())
            use_header = last_header and i - last_header_line <= 25 and not is_quarter
            # With as many amounts as quarters, they pair off in order. With more amounts (a "Change" column
            # beside the quarters), each quarter takes only the amount sitting closest to it. With fewer (a blank
            # cell), each amount takes the quarter closest to it.
            assigned = {}
            if use_header:
                centres = [(a.start() + a.end()) / 2 for a in amounts]
                if len(last_header) == len(amounts):
                    assigned = {k: last_header[k][1] for k in range(len(amounts))}
                elif len(amounts) > len(last_header):
                    for pos, q in last_header:
                        k = min(range(len(amounts)), key=lambda k: abs(centres[k] - pos))
                        assigned[k] = q
                else:
                    assigned = {k: min(last_header, key=lambda p: abs(p[0] - c))[1] for k, c in enumerate(centres)}
            for k, a in enumerate(amounts):
                hq = assigned.get(k, "")
                cw.writerow({"file": pdf.name, "period_ended": period_ended, "page": page_no, "line": i + 1,
                             "caption_above": caption_near(lines, i, -1), "caption_below": caption_near(lines, i, 1),
                             "row_label": quarter(row_quarter.group(1), row_quarter.group(2)) if is_quarter else label,
                             "fund_section": fund_section, "label_above": label_above[:120], "row_is_quarter": is_quarter, "column_index": k, "amount_count": len(amounts),
                             "value_text": a.group(), "header_quarter": hq, "tall_columns": tall,
                             "header_text": header_text})
    cells.close()
    yields.close()


if __name__ == "__main__":
    main()
