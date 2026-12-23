-- Morosidad que publica la SBS (reporte B-2362), para cuadrar contra lo calculado
select
    periodo,
    banco,
    tipo_credito,
    cast(morosidad_pct as double) as morosidad_pct
from read_csv('{{ var("limpio") }}/morosidad_publicada.csv', header = true, all_varchar = true)
