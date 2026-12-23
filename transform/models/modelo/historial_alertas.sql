-- Periodo de prueba (2021-2026): qué alertó cada método y qué pasó después
with base as (
    select
        banco,
        grupo,
        mes as periodo,
        cast(morosidad_hoy as double) as morosidad_pct,
        cast(morosidad_en_3m as double) as morosidad_en_3m_pct,
        cast(deterioro as integer) = 1 as deterioro,
        power(10, cast(log_saldo as double)) / 1e6 as saldo_millones_soles,
        cast(alerta_regla_simple as integer) = 1 as alerta_regla_simple,
        cast(puntaje_modelo as double) as puntaje_modelo,
        cast(alerta_modelo as integer) = 1 as alerta_modelo
    from read_csv('{{ var("modelo") }}/predicciones_prueba.csv', header = true, all_varchar = true)
)

select
    *,
    case
        when alerta_modelo and deterioro then 'acierto'
        when alerta_modelo then 'falsa alarma'
        when deterioro then 'no detectado'
        else 'sin novedad'
    end as resultado_modelo,
    case
        when alerta_regla_simple and deterioro then 'acierto'
        when alerta_regla_simple then 'falsa alarma'
        when deterioro then 'no detectado'
        else 'sin novedad'
    end as resultado_regla_simple
from base
