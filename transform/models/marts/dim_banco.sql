-- Un banco por fila, con su historia en los reportes de la SBS
with ultimo as (select max(periodo) as periodo from {{ ref('stg_creditos') }})

select
    c.banco,
    string_agg(distinct c.nombre_en_sbs, ' | ' order by c.nombre_en_sbs) as nombres_en_sbs,
    min(c.periodo) as primer_periodo,
    max(c.periodo) as ultimo_periodo,
    count(distinct c.periodo) as meses_con_datos,
    max(c.periodo) = any_value(u.periodo) as activo
from {{ ref('stg_creditos') }} as c
cross join ultimo as u
group by c.banco
