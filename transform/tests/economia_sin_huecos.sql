-- Falla si alguna serie del BCRP tiene un mes vacío entre su primer y su último dato
{% set series = ['inflacion_12m', 'tipo_cambio', 'tasa_referencia', 'pbi_indice'] %}

{% for serie in series %}
select '{{ serie }}' as serie, periodo
from {{ ref('fct_economia') }}
where {{ serie }} is null
  and periodo > (select min(periodo) from {{ ref('fct_economia') }} where {{ serie }} is not null)
  and periodo < (select max(periodo) from {{ ref('fct_economia') }} where {{ serie }} is not null)
{% if not loop.last %}union all{% endif %}
{% endfor %}
