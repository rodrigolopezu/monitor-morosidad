-- Ranking de riesgo del último mes publicado, con las pistas que lo explican
select
    row_number() over (order by cast(puntaje as double) desc) as posicion,
    banco,
    grupo,
    mes as periodo,
    cast(puntaje as double) as puntaje,
    cast(alerta as integer) = 1 as alerta,
    cast(morosidad_hoy as double) as morosidad_pct,
    cast(cambio_3m as double) as cambio_3m,
    cast(nullif(cambio_12m, '') as double) as cambio_12m,
    cast(nullif(crecimiento_cartera_12m, '') as double) as crecimiento_cartera_12m,
    cast(pct_refinanciado as double) as pct_refinanciado,
    cast(pct_alto_riesgo as double) as alto_riesgo_pct,
    power(10, cast(log_saldo as double)) / 1e6 as saldo_millones_soles,
    cast(subida_necesaria as double) as subida_necesaria,
    cast(nullif(volatilidad_12m, '') as double) as volatilidad_12m
from read_csv('{{ var("modelo") }}/alertas_actuales.csv', header = true, all_varchar = true)
