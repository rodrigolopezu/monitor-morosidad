-- Contexto económico mensual (BCRP)
select * from {{ ref('stg_economia') }}
