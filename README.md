# Kenya's unit trusts and money market funds

Nine and a half years of the Capital Markets Authority's figures on Kenya's collective investment schemes rebuilt
as one dataset: every scheme's assets each quarter from December 2016 to June 2026, the split between money market,
fixed income, equity and special funds, every money market fund from 2025, what the schemes held, and the Central
Bank interest rates the CMA reprints every quarter. The CMA stopped publishing an average money market fund yield
after March 2020, so the yield question is answered against the 91-day Treasury bill, bank savings and inflation.

Write-up: https://isaactony.github.io/projects/kenya-money-market-funds/

## Sources

| Data | Source | Licence |
| --- | --- | --- |
| Quarterly statistical bulletins (70) and capital markets soundness reports (20) | Capital Markets Authority, https://www.cma.or.ke | CMA terms |
| Quarterly Collective Investment Schemes reports, Q1 2019 to Q2 2026 (27) | CMA, cmarcp.or.ke, fetched from the Internet Archive because the site's certificate had expired | CMA terms |
| Interest rates and consumer price index, Kenya, monthly | IMF MFS_IR and CPI datasets (SDMX 3.0 API) | IMF terms |

The PDFs are not in this repository. `ingest/cma_documents.csv` and `ingest/cis_reports.csv` list every document
with its URL, size and SHA-256, and `data/raw/SHA256SUMS` lists every file used. Three CIS reports (Q2 2021,
Q3 2021 and Q1 2026) are not in the archive.

## How it fits together

- `ingest/download.py` fetches the documents and the IMF series and checks each PDF against its hash.
- `ingest/extract_bulletins.py` runs `pdftotext -layout` on each bulletin and pulls out three tables: the monthly
  interest rates (each cell assigned to its column by position), the assets of each scheme (read across page
  breaks, with wrapped names rejoined) and the distribution by asset class (keeping the lines above and below each
  row, because the labels wrap).
- `ingest/extract_cis.py` does the same for the CIS reports: every amount with its row label, the quarter heading
  above it, the fund-type section it sits in, and the average yield tables of 2019 and 2020.
- `ingest/load_raw.py` loads everything into a `raw` schema and skips files whose hash hasn't changed.
- `dbt/` builds everything else in Postgres 16:
  - seeds give each bulletin's column layout and units (`bulletin_cis_layouts`), map printed scheme names to one
    name per manager (`scheme_patterns`) and explain every known problem in the source (`known_source_issues`)
  - `int_rates__dated` dates each rate row from its label and the quarter heading above it, and settles the rows
    where they disagree from the rows around them. `int_rates__monthly` keeps the value printed most often
  - `int_cis__fund_type_observations` keeps only the fund-type tables whose columns add up to the industry total
  - `mart_industry_quarterly`, `mart_scheme_quarterly`, `mart_concentration`, `mart_mmf_funds`, `mart_asset_mix`,
    `mart_rates_monthly` and `mart_mmf_yields` answer the questions in the write-up
  - `mart_checks` has one row per check (schemes and fund types add up, bulletins agree with CIS reports, each
    rate agrees with the IMF copy, no table is a copy of last quarter's) with a status and a reason for each failure
  - `mart_restatements` lists every figure printed more than once and whether the printings agree
  - `mart_source_coverage` shows which document covers which quarter
- Tests fail the build if any check fails without an explanation, if a document is missing, if a printed scheme
  name matches no pattern or two, or if the money market funds don't add up to the money market total.
- `metabase/` defines four dashboards as YAML and deploys them through the Metabase API.
- `analysis/charts.py` draws the article's charts and `analysis/export_csv.py` writes its download files.

## Running it

```bash
docker compose up -d
python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -I ingest/download.py
.venv/bin/python -I ingest/extract_bulletins.py
.venv/bin/python -I ingest/extract_cis.py
.venv/bin/python -I ingest/load_raw.py
set -a && . ./.env && set +a && (cd dbt && ../.venv/bin/dbt build --profiles-dir .)
.venv/bin/python -I metabase/connect.py
.venv/bin/python -I metabase/deploy.py --prune
.venv/bin/python -I analysis/charts.py docs/charts
.venv/bin/python -I analysis/export_csv.py docs/data
```

Needs `pdftotext` (poppler). `.env` needs `WAREHOUSE_PASSWORD`, `METABASE_READER_PASSWORD`, `MB_URL` and
`MB_API_KEY`.
