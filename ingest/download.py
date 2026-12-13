"""Download the Capital Markets Authority documents and the IMF series used as benchmarks.

ingest/cma_documents.csv lists the quarterly statistical bulletins and soundness reports on cma.or.ke.
ingest/cis_reports.csv lists the quarterly collective investment scheme reports. The CMA publishes these on
cmarcp.or.ke, whose TLS certificate expired in October 2026, so they are taken from the Internet Archive's
copies (the id_ form of the Wayback URL returns the original bytes).

Usage: python -I ingest/download.py [--record] [--only cma|cis]

Each PDF is checked against the SHA-256 in the manifest. With --record, missing hashes and sizes are filled in
from what was downloaded (used once, when the manifest was first made). Files already present with the right hash
are not fetched again.
"""
import csv
import hashlib
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
MANIFESTS = {ROOT / "ingest" / "cma_documents.csv": ("cma", "url"),
             ROOT / "ingest" / "cis_reports.csv": ("cis", "wayback_url")}
UA = "kenya-money-market-funds/1.0 (portfolio data project)"
IMF = {
    # Kenya, monthly: Treasury bill yield, and the lending, deposit and savings rates the IMF collects from CBK.
    "imf/ken_interest_rates_monthly.json": "https://api.imf.org/external/sdmx/3.0/data/dataflow/IMF.STA/MFS_IR/+/"
                                           "KEN.*.M?attributes=dsd&measures=all",
    "imf/ken_cpi_monthly.json": "https://api.imf.org/external/sdmx/3.0/data/dataflow/IMF.STA/CPI/+/KEN.CPI._T.IX.M"
                                "?dimensionAtObservation=TIME_PERIOD&attributes=dsd&measures=all",
}


def fetch(url, path, accept=None):
    req = urllib.request.Request(url, headers={"User-Agent": UA, **({"Accept": accept} if accept else {})})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                data = r.read()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            return data
        except Exception as e:  # the CMA site is slow and sometimes drops connections
            print(f"  retry {attempt + 1} for {path.name}: {e}", flush=True)
            time.sleep(10 * (attempt + 1))
    sys.exit(f"could not fetch {url}")


def main(record=False, only=None):
    for manifest, (folder, url_column) in MANIFESTS.items():
        if only and folder != only:
            continue
        rows = list(csv.DictReader(open(manifest)))
        for r in rows:
            path = RAW / folder / r["file"]
            if path.exists() and r["sha256"] and hashlib.sha256(path.read_bytes()).hexdigest() == r["sha256"]:
                continue
            data = fetch(r[url_column], path)
            if not data.startswith(b"%PDF"):
                sys.exit(f"{r['file']} is not a PDF")
            digest = hashlib.sha256(data).hexdigest()
            if r["sha256"] and digest != r["sha256"]:
                sys.exit(f"{r['file']}: hash {digest} does not match the manifest")
            r["bytes"], r["sha256"] = len(data), digest
            print(f"{r['file']}: {len(data):,} bytes", flush=True)
        if record:
            with open(manifest, "w", newline="") as f:
                w = csv.DictWriter(f, list(rows[0])); w.writeheader(); w.writerows(rows)
    for name, url in ({} if only else IMF).items():
        data = fetch(url, RAW / name, accept="application/json")
        print(f"{name}: {len(data):,} bytes", flush=True)


if __name__ == "__main__":
    only = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else None
    main(record="--record" in sys.argv, only=only)
