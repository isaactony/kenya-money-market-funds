{% test scheme_matched(model, column_name) %}
-- every printed name matched one of the scheme_patterns
select * from {{ model }} where {{ column_name }} like 'unmatched%'
{% endtest %}
