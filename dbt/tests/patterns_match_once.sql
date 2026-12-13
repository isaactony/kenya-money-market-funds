-- A printed scheme name that two patterns match would be counted twice.
select * from {{ ref('int_bulletin__scheme_values') }} where pattern_matches > 1
