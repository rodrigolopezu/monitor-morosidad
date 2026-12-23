# Monitor de riesgo del sistema financiero peruano

Sistema de alerta temprana de morosidad para la banca múltiple del Perú, construido de punta a
punta con datos públicos de la **SBS** y del **BCRP**: ingesta incremental, limpieza, bodega
modelada con pruebas de calidad, modelo de machine learning, tablero y ejecución automática.

**La pregunta:** ¿qué carteras de crédito (banco × grupo de crédito) van a deteriorarse en los
próximos 3 meses?

**[Ver el tablero en línea →](https://monitor-morosidad-peru.streamlit.app)** (se actualiza
cada semana; si la app estuvo inactiva, tarda unos segundos en despertar).

![Resumen del sistema en el tablero](docs/img/tablero_resumen.jpg)

## Resultados en una mirada

| | |
|---|---|
| Datos | 440 reportes mensuales de la SBS (junio 2008 a octubre 2026), 23 bancos, 4 series del BCRP |
| Calidad | 50 pruebas automáticas en cada ejecución; la morosidad calculada cuadra con la publicada en 19,000 de 19,004 celdas |
| Modelo | 20% de precisión y 22% de cobertura en 2021-2026, contra 17% y 19% de la regla simple con el mismo número de alertas |
| Automatización | flujo en Prefect con reintentos; se ejecuta cada semana en GitHub Actions y solo reentrena si hay datos nuevos |

## Arquitectura

```mermaid
flowchart LR
    subgraph Fuentes
        SBS["SBS<br/>Excel mensuales<br/>B-2334 y B-2362"]
        BCRP["BCRP<br/>API de series"]
    end
    subgraph Ingesta["Ingesta (Python)"]
        D1["descargar_sbs.py<br/>solo lo nuevo"]
        D2["descargar_bcrp.py<br/>copia si cambió"]
    end
    subgraph Limpieza["Limpieza (Python)"]
        L1["limpiar_sbs.py<br/>nombres de bancos,<br/>cuadre con lo publicado"]
        L2["limpiar_bcrp.py"]
    end
    subgraph Bodega["Bodega DuckDB (dbt)"]
        STG["staging"] --> MARTS["dimensiones y hechos<br/>43 pruebas"]
        RES["resultados del modelo<br/>7 pruebas"]
    end
    subgraph Modelo["Modelo (scikit-learn)"]
        T["tabla de entrenamiento<br/>sin datos del futuro"] --> M["validación año por año,<br/>prueba 2021-2026"]
    end
    APP["Tablero<br/>Streamlit + Altair"]

    SBS --> D1 --> L1 --> STG
    BCRP --> D2 --> L2 --> STG
    MARTS --> T
    M --> RES
    MARTS --> APP
    RES --> APP
```

Todo lo encadena [`src/flujo_mensual.py`](src/flujo_mensual.py), un flujo de **Prefect**:

- Las descargas de la SBS y del BCRP corren en paralelo, con 3 reintentos y esperas crecientes.
- Si una prueba de calidad falla, el flujo se detiene antes de entrenar.
- Si no llegó nada nuevo, termina en segundos.
- Cada ejecución queda anotada, también las fallidas.

[`.github/workflows/actualizacion.yml`](.github/workflows/actualizacion.yml) lo ejecuta cada
lunes y publica un informe con las alertas del mes.

**Stack:** Python · pandas · DuckDB · dbt · scikit-learn · Prefect · Streamlit · Altair ·
GitHub Actions

## Los datos y sus trampas

- **Fuentes.** De la SBS se usan dos reportes mensuales: créditos por tipo y situación (B-2334,
  montos) y morosidad por tipo (B-2362, porcentajes). Del BCRP se usan la inflación, el tipo de
  cambio, la tasa de referencia y el PBI.
- **Excel con otro formato.** Ocho archivos dicen `.XLS`, pero por dentro son `.xlsx`. El formato
  se detecta por el contenido, no por la extensión.
- **Bancos que cambian de nombre.** Continental pasó a ser BBVA Perú, Financiero pasó a ser
  Pichincha, y así otros. Un catálogo con el respaldo de cada cambio (en su mayoría, resoluciones
  de la SBS) unifica 23 bancos. Los reportes ordenan y escriben distinto los nombres, así que se emparejan
  por nombre, nunca por posición.
- **Dos cortes de régimen.**
  - En julio de 2010 aparecen las categorías por tamaño de empresa.
  - En octubre de 2024 la SBS reclasifica los créditos a empresas: el saldo MIPYME de la banca
    cae 8% en un mes sin que nadie haya pagado nada.
  - El modelo nunca compara a través de esos cortes.
- **Morosidad que se puede camuflar.** Los créditos refinanciados dejan de contar como
  atrasados. Por eso también se sigue la *cartera de alto riesgo* (atrasados + refinanciados).

## El modelo

- **Fila:** banco × grupo de crédito × mes. Los grupos son corporativo y grandes, MIPYME,
  consumo e hipotecario. Solo entran carteras de al menos S/ 100 millones, con 8,334 filas en
  total.
- **Deterioro:** en los 3 meses siguientes, la morosidad sube al menos 0.5 puntos y además 20%
  de su valor. Las dos condiciones evitan alarmas por movimientos diminutos y ajustan la
  exigencia al nivel de cada cartera.
- **Sin datos del futuro:** cada fila usa solo lo que estaba publicado en su fecha; el PBI entra
  con un mes de rezago. Se comprobó en 300 filas: al borrar todo lo posterior, las pistas no
  cambian.
- **Particiones temporales:**
  - Entrenamiento: 2008-2019.
  - Pandemia: 2020, evaluada aparte.
  - Prueba: 2021 a julio de 2026.
  - El modelo se eligió con una validación año por año (2014-2019), antes de mirar la prueba.
- **Comparación justa:** cada método lanza el mismo número de alertas que la regla simple: *"si
  ya se deterioró en los últimos 3 meses, volverá a pasar"*.

### Resultados en prueba (2021 a julio 2026)

| Método | Alertas | Aciertos | Precisión | Cobertura |
|---|---:|---:|---:|---:|
| Regla simple | 206 | 35 | 17% | 19% |
| **Gradient boosting (elegido en validación)** | 206 | 42 | **20%** | **22%** |

En prueba hubo 189 deterioros reales.

| Carteras | Regla simple | Modelo |
|---|---|---|
| Menos de S/ 1,000 millones | 16% / 18% | **21% / 28%** |
| S/ 1,000 millones o más | 18% / 19% | 20% / 18% |
| Pandemia (2020) | **33% / 29%** | 27% / 24% |

Cifras de precisión / cobertura.

![Alertas del mes en el tablero](docs/img/tablero_alertas.jpg)

## Conclusiones

1. **Predecir el valor de la morosidad no aporta; anticipar deterioros sí.** Un pronóstico
   del valor apenas mejora a "repetir el último dato". Replantear el problema como alerta
   temprana da una lista de carteras sobre la que un banco puede actuar.
2. **El modelo mejora a la regla simple, pero poco.** La ventaja es de +3 puntos de precisión.
   Al remuestrear meses, es positiva en el 84% de los casos (intervalo del 90%: de -2 a +9
   puntos). Es una mejora real pero modesta, y no está garantizada.
3. **La ventaja está en las carteras pequeñas.** Ahí la cobertura sube de 18% a 28%. En las
   grandes, que son las que más pesan para el sistema, el modelo empata con la regla simple.
4. **En una crisis repentina gana la regla simple.** En 2020 lo que acababa de pasar predijo
   mejor que lo aprendido en años normales.
5. **Importa cuánto se mueve la morosidad, no hacia dónde.** En entrenamiento, las carteras que
   más se movieron, suban o bajen, se deterioraron 9.3% de las veces, contra 2.5% de las más
   quietas. Una pista
   que compara la subida exigida con la volatilidad habitual de cada cartera separa aún más:
   14.8% frente a 0.9%.
6. **Un resultado que no se reporta como logro.** Las configuraciones con más pistas llegan a
   23% / 25% en prueba, pero la validación no las eligió. Escogerlas después de ver la prueba
   inflaría el resultado. Los meses que publique la SBS desde noviembre de 2026 dirán si esa
   mejora se sostiene.
7. **La calidad de datos fue la mitad del trabajo.** Las pruebas encontraron montos negativos,
   bancos sin saldo con 0% publicado, errores de coma flotante y un descuadre en un archivo de la propia SBS.
   Cada caso quedó documentado en vez de borrarse en silencio.

El detalle de cada decisión, con sus cifras, está en [`docs/hallazgos.md`](docs/hallazgos.md).

## Cómo ejecutarlo

Probado con Python 3.14.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Para descargar, limpiar, construir la bodega y entrenar:

```bash
.venv/bin/python src/flujo_mensual.py
```

La primera vez descarga todo el histórico (unos 22 MB, alrededor de 5 minutos). Después solo
baja lo nuevo. Con `--forzar` vuelve a procesar todo aunque no haya novedades.

Para abrir el tablero en http://localhost:8501:

```bash
.venv/bin/streamlit run app/tablero.py --server.address localhost
```

Si no hay datos locales, el tablero descarga la última bodega que publica el flujo semanal en
los *releases* del repositorio. Así funciona también la versión en línea.

Cada paso también se puede correr por separado: los scripts de `src/` y `dbt build` dentro de
`transform/`.

## Estructura

```
├── src/                   ingesta, limpieza, modelo y flujo de Prefect
├── transform/             proyecto dbt: staging, dimensiones y hechos, resultados, pruebas
├── app/tablero.py         tablero en Streamlit
├── config/                catálogo de bancos y series del BCRP
├── analisis/              exploraciones que sustentan decisiones (definición de deterioro)
├── docs/hallazgos.md      decisiones y hallazgos, con cifras
├── .github/workflows/     ejecución semanal
└── data/                  generado; no se versiona (crudo, limpio, bodega, modelo, registro)
```

## Limitaciones

- Son datos agregados por banco, no de clientes: el modelo ve carteras, no deudores.
- Hay pocos deterioros (entre 13 y 33 por año en validación), así que distinguir entre modelos
  parecidos tiene mucho ruido.
- El BCRP entrega cifras ya corregidas, no las que se conocían en cada momento.
- Desde octubre de 2024 los grupos de empresas no son comparables con su propia historia.
- Las relaciones encontradas no demuestran causas.

## Siguientes pasos

- Evaluar el modelo con los meses nuevos, como una prueba que nadie ha visto.
- Probar pistas que ayuden en carteras grandes: castigos, morosidad a más largo plazo, empleo.
- Ponderar la evaluación por el tamaño de la cartera, no solo por el número de aciertos.
- Sumar cajas municipales y financieras, y fuentes como el INEI y la SUNAT.

---

Datos: Superintendencia de Banca, Seguros y AFP (SBS) y Banco Central de Reserva del Perú
(BCRP), de acceso público.
