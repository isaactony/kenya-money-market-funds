-- Every money market fund's assets in the quarters the CMA printed a fund-by-fund table (March 2025 onwards,
-- except March 2026, whose report is not in the archive). The scheme comes from the same name patterns the
-- scheme tables use.
with funds as (
    select * from {{ ref('int_cis__mmf_funds') }} where not is_total_row
)

select
    f.quarter_end,
    coalesce(p.scheme, q.scheme, 'unmatched') as scheme,
    f.fund_as_printed as fund,
    -- the same fund across quarters, through renames ("Sanlam" became "SanlamAllianz") and misspellings
    lower(regexp_replace(regexp_replace(regexp_replace(f.fund_as_printed, 'Allianz', '', 'gi'),
                                        'Shaariah', 'Shariah', 'gi'), '\s+', ' ', 'g')) as fund_key,
    f.currency,
    f.aum_kes / 1e9 as aum_bn,
    f.aum_kes / sum(f.aum_kes) over (partition by f.quarter_end) as share_of_mmf,
    rank() over (partition by f.quarter_end order by f.aum_kes desc) as rank_in_quarter,
    f.file as source_report
from funds as f
left join {{ ref('scheme_patterns') }} as p on f.scheme_as_printed ~ p.pattern and p.scheme <> '__total__'
left join {{ ref('scheme_patterns') }} as q on f.scheme_as_printed is null and f.fund_as_printed ~ q.pattern
                                          and q.scheme <> '__total__'
