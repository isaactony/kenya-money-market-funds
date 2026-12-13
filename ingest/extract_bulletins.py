"""Pull two tables out of every CMA quarterly statistical bulletin.

1. "Selected weighted average monthly rates for Kenya": deposit, savings, lending and overdraft rates, the 91-day
   Treasury bill rate and the Central Bank Rate, one row per month. Each bulletin repeats twelve or more months, so
   most months appear in three or four bulletins.
2. The collective investment scheme table: assets under management for each unit trust scheme at the end of the
   latest quarter and, from 2019, the quarter before.
3. The asset-class table: how much of the schemes' money sat in government securities, bank deposits, listed and
   unlisted securities and so on.

Nothing is cleaned here beyond splitting text into cells. Each value keeps the bulletin, page and line it came from,
and the year it was printed under, so dbt can compare repeats and flag the rows where the source contradicts itself.

Usage: python -I ingest/extract_bulletins.py
"""
import csv
import itertools
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "cma"
OUT = ROOT / "data" / "extracted"

MONTHS = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
MONTH_WORDS = {"jan", "january", "feb", "february", "mar", "march", "apr", "april", "may", "jun", "june", "jul",
               "july", "aug", "august", "sep", "sept", "september", "oct", "october", "nov", "november", "dec",
               "december"}
RATE_COLUMNS = [("deposit", r"Deposit"), ("savings", r"Savings"), ("lending", r"Lending"),
                ("overdraft", r"Overdraft"), ("tbill_91", r"91.?day"), ("cbr", r"CBR")]
NUMBER = re.compile(r"-?\d[\d,]*(?:\.\d+)?%?|--?(?=\s|$)")


def pages(pdf):
    text = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, text=True, check=True).stdout
    return text.split("\f")


def tokens(line):
    """Every number or dash in a line, with the column where it ends."""
    return [(m.group(), m.end()) for m in NUMBER.finditer(line)]


# ---------------------------------------------------------------- monthly rates

QUARTER = re.compile(r"^\s*Q\s*([1-4])\s*[./]?\s*(\d{4})\s*$")
MONTH_ROW = re.compile(r"^\s*([A-Za-z]{3,9})\.?(?:\s*[-–.]?\s*(\d{4,5})(?![.\d]))?(?=\s+|$)")


def rate_header(line):
    """Return the right-hand edge of each rate column if this line is the table header.

    The 91-day column heading sometimes wraps ("91-day T-" on the line above, "bill" on this one), so its edge is
    taken from "bill" when that is all this line has."""
    if not re.search(r"^\s*(Period|Month)\s", line) or not all(w in line for w in ("Deposit", "Savings", "CBR")):
        return None
    edges = {}
    for name, pattern in [("deposit", r"Deposit"), ("savings", r"Savings"), ("lending", r"Lending"),
                          ("overdraft", r"Overdraft"), ("tbill_91", r"(?:91.?day\s*)?T?.?bill|91.?day"),
                          ("cbr", r"CBR")]:
        m = re.search(pattern + r"(?:\s*\(%\))?", line, re.I)
        edges[name] = m.end() if m else None
    return edges if all(edges.values()) else None


def assign(cells, edges):
    """Six cells go to the six columns in order. With fewer, the cells keep their order and are matched to the
    set of columns whose right edges sit closest to them, which is how a blank cell mid-row is placed."""
    names = [n for n, _ in RATE_COLUMNS]
    if len(cells) == len(names):
        return {n: c[0] for n, c in zip(names, cells)}
    if len(cells) > len(names):
        return {"overflow": " | ".join(c[0] for c in cells)}
    best = min(itertools.combinations(names, len(cells)),
               key=lambda combo: sum(abs(edges[n] - c[1]) for n, c in zip(combo, cells)))
    return {n: c[0] for n, c in zip(best, cells)}


def extract_rates(pdf, writer):
    edges, year_context, quarter_context, in_table, row_order = None, None, None, False, 0
    for page_no, page in enumerate(pages(pdf), start=1):
        for line_no, line in enumerate(page.splitlines(), start=1):
            header = rate_header(line)
            if header:
                edges, in_table = header, True
                continue
            if not in_table:
                continue
            q = QUARTER.match(line.replace("Q4. 2018", "Q4.2018"))
            if q:
                quarter_context, year_context = int(q.group(1)), int(q.group(2))
                continue
            m = MONTH_ROW.match(line)
            month = MONTHS.get(m.group(1)[:3].lower()) if m and m.group(1).lower() in MONTH_WORDS else None
            if not month:
                if re.match(r"^\s*(Source|Data as at|Note|Statistics for)", line) or re.search(r"Table \d+", line):
                    in_table = False
                continue
            rest = line[m.end():]
            row_order += 1
            cells = [(t, e + m.end()) for t, e in tokens(rest)]
            values = assign(cells, edges)
            for name, _ in RATE_COLUMNS:
                writer.writerow({"file": pdf.name, "page": page_no, "line": line_no, "row_order": row_order,
                                 "quarter_heading": f"Q{quarter_context}.{year_context}" if year_context else "",
                                 "row_label": line[:m.end()].strip(), "label_month": month,
                                 "label_year": (m.group(2) or "")[:4], "heading_year": year_context or "",
                                 "measure": name, "value_text": values.get(name, "")})


# ---------------------------------------------------------------- scheme AUM

CIS_CAPTION = re.compile(r"Table\s*\d+\s*:\s*(.*(Assets under Management|AUM|Unit Trusts? Portfolio).*)", re.I)
PERIOD = re.compile(
    r"(?P<mon>Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?"
    r"(?:\s*[-'’]\s*(?P<yr2>\d{2})\b|[\s,-]*(?:\d{1,2}(?:st|nd|rd|th)?,?\s+)?(?P<yr>\d{4}))"
    r"|(?:\d{1,2}(?:st|nd|rd|th)?\s+)(?P<mon2>Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*,?\s+(?P<yr3>\d{4})"
    r"|Q(?P<q>[1-4])\s*[.,]?\s*(?P<qyr>\d{4})", re.I)
SCHEME_ROW = re.compile(r"^\s*(?:#?\d{1,2}\s*[.)]?\s+)?(?P<label>[A-Za-z(][^\d]*?[A-Za-z)&.])(?:\s{2,}|\s(?=\d{1,3},\d{3},|\d+\.\d+\s{2,}))(?P<rest>[-–\d].*)$")
AMOUNT = re.compile(r"(?<![\d.])(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+\.\d+|\d{4,})(?![\d%])|(?<=\s)[-–](?=\s|$)")


def periods_in(text):
    found = []
    for m in PERIOD.finditer(text):
        if m.group("q"):
            found.append((m.start(), f"{m.group('qyr')}-Q{m.group('q')}"))
            continue
        mon = (m.group("mon") or m.group("mon2"))[:3].lower()
        yr = m.group("yr") or m.group("yr3") or ("20" + m.group("yr2"))
        found.append((m.start(), f"{yr}-{MONTHS[mon]:02d}"))
    return found


def extract_schemes(pdf, writer):
    """Tables can run onto the next page, so the whole bulletin is read as one list of (page, line)."""
    lines = [(page_no, text) for page_no, page in enumerate(pages(pdf), start=1) for text in page.splitlines()]
    for i, (page_no, line) in enumerate(lines):
        c = CIS_CAPTION.search(line)
        if not c or "...." in line or re.search(r"Distribution|Asset Class|Sub Funds|Fund Type", line, re.I):
            continue
        caption = c.group(1).strip()
        header, rows = [], []
        for j in range(i + 1, min(i + 120, len(lines))):
            text = lines[j][1]
            m = SCHEME_ROW.match(text)
            values = [v.group() for v in AMOUNT.finditer(" " + m.group("rest"))] if m else []
            label = m.group("label").strip() if m else ""
            above = lines[j - 1][1].strip()
            above = "" if AMOUNT.search(" " + above) or SCHEME_ROW.match(lines[j - 1][1]) else above
            if not m and rows and above and re.match(r"^\s+\d{1,3}(?:,\d{3})+", text):
                # a name wrapped around its amounts: "African Alliance Unit Trust" above, "Scheme" below
                below = lines[j + 1][1].strip() if j + 1 < len(lines) else ""
                below = "" if AMOUNT.search(" " + below) else below
                values = [v.group() for v in AMOUNT.finditer(" " + text)]
                label, above = (above + " " + below).strip(), ""
            if values and any(v not in "-–" for v in values) and (m or label):
                rows.append((lines[j][0], j + 1, label, above, values))
                if re.match(r"^total", label, re.I):
                    break
            elif not rows:
                header.append(text)
            elif re.match(r"^\s*(Source|Red|Note|\*)", text) or re.search(r"\b(Table|Figure)\s*\d+", text):
                break
        in_header = [p for _, p in sorted(periods_in("  ".join(header)))]
        columns = in_header or [p for _, p in periods_in(caption)]
        for row_page, line_no, label, above, values in rows:
            for k, value in enumerate(values):
                writer.writerow({"file": pdf.name, "page": row_page, "line": line_no, "caption": caption,
                                 "header": " / ".join(h.strip() for h in header if h.strip())[:300],
                                 "column_index": k, "column_period": columns[k] if k < len(columns) else "",
                                 "row_label": label, "label_above": above, "value_text": value})


ASSET_CAPTION = re.compile(r"Table\s*\d+\s*:\s*(.*Distribution of funds by Asset Class.*)", re.I)
ASSET_ROW = re.compile(r"^\s*(?P<label>.*?)(?:\s{2,}|(?<=[A-Za-z])\s(?=\d{1,3},\d{3},))(?P<rest>\d[\d,]*(?:\.\d+)?(?:\s.*)?)$")


def extract_asset_classes(pdf, writer):
    """The asset-class table. Labels often wrap over two or three lines, so each row keeps the label on its own
    line and the text-only lines directly above and below; dbt decides which asset class the row is."""
    lines = [(page_no, text) for page_no, page in enumerate(pages(pdf), start=1) for text in page.splitlines()]
    for i, (page_no, line) in enumerate(lines):
        c = ASSET_CAPTION.search(line)
        if not c or "...." in line:
            continue
        header, rows = [], []
        for j in range(i + 1, min(i + 60, len(lines))):
            text = lines[j][1]
            m = ASSET_ROW.match(text)
            values = [v.group() for v in AMOUNT.finditer(" " + m.group("rest"))] if m else []
            if m and re.fullmatch(r"[\d,.\s]+", m.group("label")):
                # the label wrapped onto the lines around this one, and the first amount was read as the label
                values = [v.group() for v in AMOUNT.finditer(" " + text)]
                label = ""
            else:
                label = m.group("label").strip() if m else ""
            if m and values:
                def text_only(k):
                    t = lines[k][1] if 0 <= k < len(lines) else ""
                    return "" if AMOUNT.search(" " + t) or re.search(r"Table|Source|Asset", t) else t.strip()
                rows.append((lines[j][0], j + 1, label, text_only(j - 1), text_only(j + 1), values))
                if re.match(r"^total", label, re.I):
                    break
            elif not rows:
                header.append(text)
            elif re.match(r"^\s*(Source|Red|Note)", text) or re.search(r"\b(Table|Figure)\s*\d+", text):
                break
        columns = [p for _, p in sorted(periods_in("  ".join(header)))] or [p for _, p in periods_in(c.group(1))]
        for row_page, line_no, label, above, below, values in rows:
            for k, value in enumerate(values):
                writer.writerow({"file": pdf.name, "page": row_page, "line": line_no, "caption": c.group(1).strip(),
                                 "header": " / ".join(h.strip() for h in header if h.strip())[:300],
                                 "column_index": k, "column_period": columns[k] if k < len(columns) else "",
                                 "row_label": label, "label_above": above, "label_below": below,
                                 "value_text": value})


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    bulletins = sorted(RAW.glob("bulletin_*.pdf"))
    with open(OUT / "bulletin_rates.csv", "w", newline="") as f:
        w = csv.DictWriter(f, ["file", "page", "line", "row_order", "quarter_heading", "row_label", "label_month", "label_year",
                               "heading_year", "measure", "value_text"])
        w.writeheader()
        for pdf in bulletins:
            extract_rates(pdf, w)
    with open(OUT / "bulletin_scheme_aum.csv", "w", newline="") as f:
        w = csv.DictWriter(f, ["file", "page", "line", "caption", "header", "column_index", "column_period",
                               "row_label", "label_above", "value_text"])
        w.writeheader()
        for pdf in bulletins:
            extract_schemes(pdf, w)
    with open(OUT / "bulletin_asset_classes.csv", "w", newline="") as f:
        w = csv.DictWriter(f, ["file", "page", "line", "caption", "header", "column_index", "column_period",
                               "row_label", "label_above", "label_below", "value_text"])
        w.writeheader()
        for pdf in bulletins:
            extract_asset_classes(pdf, w)


if __name__ == "__main__":
    main()
