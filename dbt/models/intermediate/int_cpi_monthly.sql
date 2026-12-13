-- Consumer prices by month, with twelve-month inflation and a deflator to June 2026 shillings.
with cpi as (
    select month, cpi from {{ ref('stg_imf__cpi') }}
),
base as (
    select cpi as base_cpi from cpi where month = '{{ var("cpi_base_month") }}'::date
)
select
    cpi.month,
    cpi.cpi,
    100 * (cpi.cpi / lag(cpi.cpi, 12) over (order by cpi.month) - 1) as inflation_yoy_pct,
    base.base_cpi / cpi.cpi as to_base_shillings
from cpi cross join base
