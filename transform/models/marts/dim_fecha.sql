-- Un mes por fila, con el régimen de clasificación de créditos vigente
with meses as (
    select distinct periodo from {{ ref('stg_creditos') }}
    union
    select distinct periodo from {{ ref('stg_economia') }}
)

select
    periodo,
    cast(left(periodo, 4) as integer) as anio,
    cast(right(periodo, 2) as integer) as mes,
    (cast(right(periodo, 2) as integer) + 2) // 3 as trimestre,
    last_day(cast(periodo || '-01' as date)) as fin_de_mes,
    case
        when periodo < '2010-07' then 'comerciales y microempresas'
        when periodo < '2024-10' then 'tamaño de empresa (Res. SBS 11356-2008)'
        else 'tamaño de empresa (Res. SBS 2368-2023)'
    end as regimen_clasificacion
from meses
