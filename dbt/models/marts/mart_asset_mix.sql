-- What the schemes' money was invested in at each quarter end.
--
-- Up to December 2024 the source is the statistical bulletins' asset-class tables, from March 2019 (before that
-- the tables were printed in billions with labels wrapped over several lines, and the June 2018 table repeats
-- March's amounts). A bulletin quarter is kept only when its classified rows add up to at least 98.5% of the
-- table's printed total. From March 2025 the source is the CIS reports' own asset table, because the bulletins'
-- tables for 2025 and 2026 drop the off-shore rows or put the right amounts against the wrong labels (see the
-- bulletin_asset_classes_match_cis_report check).
with bulletin as (
    select *
    from {{ ref('int_bulletin__asset_class_values') }}
    where quarter_end between '2019-03-31' and '2024-12-31'
      and file not in (
          select source_file from {{ ref('known_source_issues') }}
          where check_name = 'asset_table_repeats_previous_quarter'
      )
),

complete as (
    select file, quarter_end
    from bulletin
    group by 1, 2
    having sum(value_kes) filter (where asset_class <> 'total')
           >= 0.985 * max(value_kes) filter (where asset_class = 'total')
),

combined as (
    select b.quarter_end, b.asset_class, b.value_kes, b.file
    from bulletin as b
    join complete using (file, quarter_end)
    where b.asset_class <> 'total'

    union all

    select quarter_end, asset_class, value_kes, file
    from {{ ref('int_cis__asset_classes') }}
    where asset_class <> 'total'
)

select
    quarter_end,
    asset_class,
    value_kes / 1e9 as value_bn,
    value_kes / sum(value_kes) over (partition by quarter_end) as share,
    file as source_document
from combined
