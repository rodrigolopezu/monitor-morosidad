-- La banca múltiple como un solo banco: una fila por mes y grupo, más el total
with por_grupo as (
    select
        periodo,
        segmento,
        sum(atrasado_miles_soles) as atrasado,
        sum(refinanciado_miles_soles) as refinanciado,
        sum(saldo_miles_soles) as saldo,
        count(*) filter (where saldo_miles_soles > 0) as bancos
    from {{ ref('fct_cartera_segmento') }}
    group by periodo, segmento
),

total as (
    select periodo, 'total' as segmento,
           sum(atrasado_miles_soles) as atrasado,
           sum(refinanciado_miles_soles) as refinanciado,
           sum(saldo_miles_soles) as saldo,
           count(distinct banco) filter (where saldo_miles_soles > 0) as bancos
    from {{ ref('fct_cartera_segmento') }}
    group by periodo
)

select
    periodo,
    segmento,
    atrasado as atrasado_miles_soles,
    refinanciado as refinanciado_miles_soles,
    saldo as saldo_miles_soles,
    100 * atrasado / saldo as morosidad_pct,
    100 * (atrasado + refinanciado) / saldo as alto_riesgo_pct,
    bancos
from (select * from por_grupo union all select * from total)
where saldo > 0
