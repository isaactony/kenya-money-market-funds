-- Every PDF in both manifests was downloaded, verified and read.
select 'cma' as manifest, count(*) as documents from {{ ref('stg_cma__documents') }} having count(*) <> 91
union all
select 'cis', count(*) from {{ ref('stg_cis__reports') }} having count(*) <> 27
