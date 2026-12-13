-- The CMA's average money market fund yield, printed in the CIS reports for 2019 and the first quarter of 2020.
-- The date the yield was observed on is printed in the table heading; where it is missing it is left null.
select
    file,
    period_ended::date as period_ended,
    to_date(nullif(observed_on, ''), 'FMMonth DD, YYYY') as observed_on,
    row_label as currency,
    daily_yield::numeric as daily_yield_pct,
    effective_annual_rate::numeric as effective_annual_rate_pct
from {{ source('raw', 'cis_yields') }}
