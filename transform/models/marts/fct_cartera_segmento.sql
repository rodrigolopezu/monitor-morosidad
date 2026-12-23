-- Una fila por mes, banco y grupo de crédito (la unidad del modelo de alertas)
select
    c.periodo,
    c.banco,
    t.segmento,
    t.familia,
    sum(c.vigente_miles_soles) as vigente_miles_soles,
    sum(c.refinanciado_miles_soles) as refinanciado_miles_soles,
    sum(c.atrasado_miles_soles) as atrasado_miles_soles,
    sum(c.saldo_miles_soles) as saldo_miles_soles,
    case when sum(c.saldo_miles_soles) > 0
        then 100 * sum(c.atrasado_miles_soles) / sum(c.saldo_miles_soles) end as morosidad_pct,
    case when sum(c.saldo_miles_soles) > 0
        then 100 * (sum(c.atrasado_miles_soles) + sum(c.refinanciado_miles_soles))
             / sum(c.saldo_miles_soles) end as alto_riesgo_pct
from {{ ref('fct_creditos') }} as c
join {{ ref('dim_tipo_credito') }} as t using (tipo_credito)
group by c.periodo, c.banco, t.segmento, t.familia
