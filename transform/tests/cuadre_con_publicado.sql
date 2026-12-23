-- Falla si la morosidad calculada desde los montos no coincide con la que publica la SBS.
-- Tolerancia: 0.05 puntos (los reportes redondean distinto).
-- Excepción documentada por la SBS en su nota al pie: Banco Pichincha, abril 2024,
-- donde la cifra de microempresa en dólares se tomó de marzo.
with calculado as (
    select periodo, banco, tipo_credito, morosidad_pct
    from {{ ref('fct_creditos') }}
    union all
    select periodo, banco, 'total' as tipo_credito,
           case when sum(saldo_miles_soles) > 0  -- sin saldo no hay morosidad que comparar
               then 100 * sum(atrasado_miles_soles) / sum(saldo_miles_soles) end
    from {{ ref('fct_creditos') }}
    group by periodo, banco
)

select
    p.periodo,
    p.banco,
    p.tipo_credito,
    p.morosidad_pct as publicado,
    round(c.morosidad_pct, 2) as calculado
from {{ ref('stg_morosidad_publicada') }} as p
join calculado as c using (periodo, banco, tipo_credito)
where abs(p.morosidad_pct - c.morosidad_pct) > 0.05
  and not (p.periodo = '2024-04' and p.banco = 'Banco Pichincha')
