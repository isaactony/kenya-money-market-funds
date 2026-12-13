{% test row_count_at_least(model, minimum) %}
select count(*) as actual from {{ model }} having count(*) < {{ minimum }}
{% endtest %}
