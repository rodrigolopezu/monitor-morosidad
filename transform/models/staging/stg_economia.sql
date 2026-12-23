-- Series del BCRP: una fila por mes
select
    periodo,
    cast(nullif(inflacion_12m, '') as double) as inflacion_12m,
    cast(nullif(tipo_cambio, '') as double) as tipo_cambio,
    cast(nullif(tasa_referencia, '') as double) as tasa_referencia,
    cast(nullif(pbi_indice, '') as double) as pbi_indice,
    cast(nullif(pbi_var_12m, '') as double) as pbi_var_12m
from read_csv('{{ var("limpio") }}/economia.csv', header = true, all_varchar = true)
