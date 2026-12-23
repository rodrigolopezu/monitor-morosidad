-- Hechos mensuales: una fila por mes, banco y tipo de crédito
-- Morosidad = atrasados (vencidos + cobranza judicial) / créditos directos
with por_situacion as (
    select
        periodo,
        banco,
        tipo_credito,
        sum(monto_miles_soles) filter (where situacion = 'vigente') as vigente,
        sum(monto_miles_soles) filter (where situacion = 'refinanciado') as refinanciado,
        sum(monto_miles_soles) filter (where situacion = 'atrasado') as atrasado,
        sum(monto_miles_soles) as saldo
    from {{ ref('stg_creditos') }}
    group by periodo, banco, tipo_credito
)

select
    periodo,
    banco,
    tipo_credito,
    vigente as vigente_miles_soles,
    refinanciado as refinanciado_miles_soles,
    atrasado as atrasado_miles_soles,
    saldo as saldo_miles_soles,
    case when saldo > 0 then 100 * atrasado / saldo end as morosidad_pct,
    case when saldo > 0 then 100 * (atrasado + refinanciado) / saldo end as alto_riesgo_pct
from por_situacion
