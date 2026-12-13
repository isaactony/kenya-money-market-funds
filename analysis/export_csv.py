"""Export the article's download files from the marts. Usage: python -I analysis/export_csv.py <out dir>"""
import os
import sys
from pathlib import Path

import psycopg
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

EXPORTS = {
    "industry_quarterly": """select quarter_end, round(total_aum_bn, 3) as total_aum_bn, round(money_market_bn, 3) as money_market_bn,
        round(fixed_income_bn, 3) as fixed_income_bn, round(equity_bn, 3) as equity_bn,
        round(everything_else_bn, 3) as everything_else_bn, round(total_aum_real_bn, 3) as total_aum_june_2026_bn
        from marts.mart_industry_quarterly order by quarter_end""",
    "scheme_quarterly": """select quarter_end, scheme, round(aum_bn, 4) as aum_bn, round(share, 5) as share, rank_in_quarter,
        source_bulletin from marts.mart_scheme_quarterly order by quarter_end, rank_in_quarter""",
    "concentration": """select quarter_end, schemes, round(hhi, 1) as hhi, round(top_scheme_share, 4) as top_scheme_share,
        round(top_three_share, 4) as top_three_share, top_scheme from marts.mart_concentration order by quarter_end""",
    "money_market_funds": """select quarter_end, scheme, fund, currency, round(aum_bn, 4) as aum_bn, round(share_of_mmf, 5) as share_of_mmf,
        rank_in_quarter, source_report from marts.mart_mmf_funds order by quarter_end, rank_in_quarter""",
    "rates_monthly": """select month, tbill_91, deposit, savings, lending, cbr, round(inflation, 2) as inflation,
        round(real_tbill_91, 2) as real_tbill_91, round(real_savings, 2) as real_savings, any_value_from_imf
        from marts.mart_rates_monthly order by month""",
    "mmf_yields": "select * from marts.mart_mmf_yields order by currency, report_period",
    "asset_mix": """select quarter_end, asset_class, round(value_bn, 4) as value_bn, round(share, 5) as share, source_document
        from marts.mart_asset_mix order by quarter_end, share desc""",
    "checks": "select * from marts.mart_checks order by check_name, period, source_file",
    "restatements": """select dataset, item, period, printings, distinct_values, first_printed, last_printed, first_file, last_file, restated
        from marts.mart_restatements order by dataset, item, period""",
}


def main(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    with psycopg.connect(host=os.environ["WAREHOUSE_HOST"], port=os.environ["WAREHOUSE_PORT"], dbname=os.environ["WAREHOUSE_DB"],
                         user=os.environ["WAREHOUSE_USER"], password=os.environ["WAREHOUSE_PASSWORD"]) as conn:
        for name, sql in EXPORTS.items():
            with conn.cursor() as cur, open(out / f"{name}.csv", "wb") as f:
                with cur.copy(f"copy ({sql}) to stdout with csv header") as copy:
                    for chunk in copy:
                        f.write(chunk)
            print(name, sum(1 for _ in open(out / f"{name}.csv")) - 1, "rows", (out / f"{name}.csv").stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main(sys.argv[1])
