-- Un tipo de crédito por fila, con el grupo (segmento) y la familia a la que pertenece
select
    tipo_credito,
    any_value(segmento) as segmento,
    any_value(familia) as familia,
    min(periodo) as primer_periodo,
    max(periodo) as ultimo_periodo
from {{ ref('stg_creditos') }}
group by tipo_credito
