{% test dbt_utils_free_row_count(model, expected) %}
select count(*) as actual from {{ model }} having count(*) <> {{ expected }}
{% endtest %}
