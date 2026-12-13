-- Kenya's consumer price index, all items, one row per month.
select
    to_date(replace(period, '-M', '-') || '-01', 'YYYY-MM-DD') as month,
    value::numeric as cpi
from {{ source('raw', 'imf_cpi') }}
