-- Montos limpios de la SBS: una fila por mes, banco, tipo de crédito y situación
select
    periodo,
    banco,
    nombre_en_sbs,
    tipo_credito,
    segmento,
    familia,
    situacion,
    cast(monto_miles_soles as double) as monto_miles_soles
from read_csv('{{ var("limpio") }}/creditos.csv', header = true, all_varchar = true)
