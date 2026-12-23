{% test entre(model, column_name, minimo, maximo) %}
-- Falla si algún valor queda fuera del rango [minimo, maximo]
select {{ column_name }}
from {{ model }}
where {{ column_name }} < {{ minimo }} or {{ column_name }} > {{ maximo }}
{% endtest %}
