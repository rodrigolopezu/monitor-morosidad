-- Falla si falta algún mes entre el primero y el último en los montos de la SBS
with rango as (
    select min(cast(periodo || '-01' as date)) as desde,
           max(cast(periodo || '-01' as date)) as hasta
    from {{ ref('fct_creditos') }}
),

esperados as (
    select strftime(mes, '%Y-%m') as periodo
    from rango, generate_series(desde, hasta, interval 1 month) as g(mes)
)

select e.periodo
from esperados as e
left join (select distinct periodo from {{ ref('fct_creditos') }}) as c using (periodo)
where c.periodo is null
