-- The fund-by-fund money market table adds up to the money market total in the fund-type table of the same quarter.
select f.quarter_end, sum(f.aum_bn) as funds, i.money_market_bn
from {{ ref('mart_mmf_funds') }} as f
join {{ ref('mart_industry_quarterly') }} as i using (quarter_end)
group by 1, 3
having abs(sum(f.aum_bn) - i.money_market_bn) > 0.5
