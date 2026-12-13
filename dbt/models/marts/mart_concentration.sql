-- How concentrated the industry is each quarter: the Herfindahl-Hirschman index of scheme shares (0 to 10,000),
-- the share held by the largest scheme and by the largest three, and how many schemes reported.
select
    quarter_end,
    count(*) as schemes,
    sum(power(share * 100, 2)) as hhi,
    max(share) as top_scheme_share,
    sum(share) filter (where rank_in_quarter <= 3) as top_three_share,
    (array_agg(scheme order by rank_in_quarter))[1] as top_scheme
from {{ ref('mart_scheme_quarterly') }}
group by 1
