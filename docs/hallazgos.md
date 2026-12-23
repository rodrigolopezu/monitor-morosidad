# Hitos y hallazgos del proyecto

Apuntes para presentar el proyecto. Cada punto dice qué pasó, con qué cifra y por qué importa.

## 1. Cambio de enfoque: de pronóstico a alerta temprana

- Predecir el valor de la morosidad da casi lo mismo que repetir el último dato.
- La pregunta pasó a ser: **¿qué carteras se van a deteriorar en los próximos 3 meses?**
- **Por qué importa:** el resultado es una lista de focos de riesgo, algo sobre lo que un banco puede actuar.

## 2. Datos

- SBS: 440 Excel mensuales, de junio 2008 a octubre 2026 (porcentajes de morosidad y montos).
- BCRP: inflación, tipo de cambio, tasa de referencia y PBI por API.
- Las páginas de la SBS bloquean scripts, pero los Excel tienen una dirección con patrón fijo.
- Ocho archivos dicen `.XLS` pero por dentro son `.xlsx`. El formato se detecta por el contenido.

## 3. La serie cambia de reglas

- **Julio 2010:** nuevas categorías de crédito. Antes había "comerciales" en vez de tamaños de empresa.
- **Octubre 2024:** la SBS reclasificó los créditos a empresas. De septiembre a octubre, el saldo MIPYME de la banca cayó 8% (S/ 73,396 a 67,434 millones) y su morosidad pasó de 11.90% a 12.50%.
- **Decisión:** no comparar a través de ese corte, para no confundir un cambio de regla con un deterioro.

## 4. Limpieza y calidad

- 23 bancos; 14 están en los 221 meses. Hubo cambios de nombre (p. ej. Continental → BBVA Perú).
- Los reportes ordenan y escriben distinto a los bancos: se emparejan por nombre, no por posición.
- Morosidad calculada desde los montos contra la publicada: **19,004 comparaciones y 4 diferencias** (tres de centésimas y una explicada por la propia SBS).
- De junio 2008 a agosto 2010 no hay comparación contra los porcentajes.
- Un guion en el reporte significa que no hay saldo: se trata como "no aplica", no como cero.

## 5. La morosidad se puede camuflar

- **Refinanciados:** dejan de contar como atrasados. Atrasados + refinanciados = cartera de alto riesgo.
- **Crecimiento rápido:** los préstamos nuevos agrandan el divisor antes de poder atrasarse.

## 6. Qué es un deterioro

- La morosidad sube **al menos 0.5 puntos y además 20%** en 3 meses, en carteras de S/ 100 millones o más.
- Las dos condiciones evitan alarmas por cambios diminutos y ajustan la exigencia al nivel de cada cartera.

## 7. Sin mirar al futuro

- Cada fila usa solo lo que ya estaba publicado en su fecha (el PBI, con un mes de retraso frente a la SBS).
- Comprobado en 300 filas: al borrar los datos posteriores, las pistas no cambian.
- Límite conocido: el BCRP entrega cifras ya corregidas, no las que se veían en su momento.

## 8. La vara a superar

Tabla de entrenamiento: 8,334 filas (banco, grupo y mes).

| Conjunto | Deterioros | Regla simple: precisión / cobertura |
|---|---|---|
| Entrenamiento (2008-2019) | 5.4% | 15% / 15% |
| Pandemia (2020) | 21.2% | 33% / 29% |
| Prueba (2021 a jul 2026) | 6.7% | **17% / 19%** |

Regla simple: "si ya se deterioró en los últimos 3 meses, volverá a pasar".

## 9. Hallazgo: importa cuánto se mueve, no hacia dónde

Con los datos de entrenamiento, partidos en tercios (bajo, medio, alto):

| Pista | Bajo | Medio | Alto |
|---|---|---|---|
| Cambio de morosidad en 3 meses (con signo) | 6.8% | 2.4% | 6.8% |
| Magnitud del cambio (sin signo) | 2.5% | 4.3% | **9.3%** |

- Las carteras que se mueven, suban o bajen, se deterioran más que las quietas.
- Convertir el cambio a **valor absoluto** (ingeniería de variables) vuelve útil la pista.
- Posibles causas, **sin comprobar**: carteras pequeñas inestables, castigos, o que el umbral de 20% es más fácil tras una bajada.

## 10. La intuición no siempre se cumple

Una pista a la vez, en entrenamiento:

- El crecimiento de la cartera por sí solo **no** mostró más riesgo (5.7%, 4.4%, 4.1%).
- La morosidad de hoy pesa más en el nivel medio (3.3%, 7.2%, 5.7%).
- El PBI casi no separa (5.7%, 5.1%, 5.4%).

Esto no descarta que importen combinadas o a más largo plazo.

## 11. Pistas nuevas

- **Magnitud del cambio** (valor absoluto del cambio en 3 meses).
- **Cambio de 12 meses** de la morosidad.
- **Tamaño de la cartera** (logaritmo del saldo en soles).
- **Cambio del sistema:** cuánto se movió el mismo grupo de crédito en todos los bancos juntos.
- El crecimiento a 12 meses solo se calcula si la cartera ya pasaba de S/ 100 millones un año antes. El máximo bajó de 615,367% a 485%.

## 12. Resultados del modelo (primera versión)

*Superado por los puntos 14 y 15, que cambian la forma de validar y el modelo elegido.*

Se comparan tres modelos con la regla simple, **con el mismo número de alertas** para que sea justo. El modelo se eligió en validación (2017-2019) sin mirar la prueba.

| Método | Validación 2017-2019 | Prueba 2021-2026 | Pandemia 2020 |
|---|---|---|---|
| Regla simple | 10% / 9% | 17% / 19% | 33% / 29% |
| Regresión logística | 8% / 7% | 18% / 20% | 28% / 25% |
| **Random forest (elegido)** | 18% / 16% | **20% / 22%** | 35% / 31% |
| Gradient boosting | 16% / 14% | 20% / 22% | 27% / 24% |

Cifras: precisión / cobertura. En prueba hay 206 alertas por método y 189 deterioros reales.

- La mejora en prueba es de **+3 puntos de precisión**. Al remuestrear meses, la ventaja es positiva en el 84% de los casos (intervalo del 90%: de -2 a +8 puntos). Es una **mejora modesta y no del todo segura**.
- Los modelos de árboles superan a la regresión logística, que solo puede poner un peso por pista.

## 13. La ventaja está en las carteras pequeñas (primera versión)

En prueba, separando por tamaño (S/ 1,000 millones):

| Carteras | Deterioros | Regla simple | Random forest |
|---|---|---|---|
| Pequeñas (726 filas) | 11.0% | 16% / 18% | **22% / 24%** |
| Grandes (2,086 filas) | 5.2% | 18% / 19% | 18% / 20% |

- El 68% de las alertas del modelo caen en carteras pequeñas, que son solo el 26% de las filas.
- En la regresión logística, el tamaño es la pista con más peso después del grupo de crédito: **a menor cartera, más riesgo**.
- **Lectura para el negocio:** el modelo aprende sobre todo que las carteras pequeñas son inestables. En las grandes, que son las que más pesan para el sistema, empata con la regla simple.

## 14. Segunda iteración: una pista que apunta a la definición

**Exigencia relativa:** cuánto tendría que subir la morosidad para contar como deterioro, comparado con lo que esa cartera suele moverse en 3 meses (logaritmo de la subida necesaria entre la volatilidad de los últimos 12 meses).

En entrenamiento, por quintos de menor a mayor exigencia:

| Exigencia relativa | Muy baja | Baja | Media | Alta | Muy alta |
|---|---|---|---|---|---|
| Se deterioraron | **14.8%** | 5.5% | 3.1% | 1.4% | **0.9%** |

Es la pista que más separa de todas. También se agregaron la volatilidad, el cambio a 6 meses, la cartera de alto riesgo (atrasados + refinanciados), el cambio de refinanciados, el crecimiento a 3 meses y la morosidad frente al sistema.

## 15. Validación más robusta y un resultado incómodo

- La elección pasó a hacerse **año por año, de 2014 a 2019**: cada año se predice con un modelo entrenado solo con años anteriores.
- La validación eligió **gradient boosting con las pistas base**.
- En prueba (2021-2026), **todas las configuraciones con las pistas nuevas superan a las de pistas base**:

| Configuración | Validación 2014-2019 (AP) | Prueba: precisión / cobertura |
|---|---|---|
| Regla simple | - | 17% / 19% |
| Gradient boosting, pistas base (elegido) | 0.148 | 20% / 22% |
| Logística, todas las pistas | 0.134 | 23% / 25% |
| Random forest, todas las pistas | 0.129 | 23% / 25% |
| Gradient boosting suave, todas | 0.111 | 23% / 25% |
| Combinación logística + random forest, todas | 0.135 | 22% / 24% |

- **Por qué no se cambia la elección:** escoger mirando la prueba inflaría el resultado. La diferencia en validación está dentro del ruido (entre el elegido y la combinación, 46% de los remuestreos a favor de cada uno), porque hay pocos deterioros: entre 13 y 33 por año.
- **Lectura honesta:** las pistas nuevas parecen ayudar, de forma pareja en varios modelos, pero la validación no tiene datos suficientes para confirmarlo. Los meses que se publiquen desde noviembre de 2026 servirán como prueba nueva.
- No se debe citar el mejor caso de prueba (random forest de hojas grandes, 28%): sería elegir con la prueba.
- Con el modelo elegido: la ventaja de +3 puntos es positiva en el 84% de los remuestreos (intervalo del 90%: de -2 a +9). Por tamaño, en carteras pequeñas da 21% / 28% contra 16% / 18% de la regla simple; en las grandes, 20% / 18% contra 18% / 19%.
- En la pandemia (2020) el modelo elegido rinde **peor** que la regla simple: 27% / 24% contra 33% / 29%. Una lectura posible, sin comprobar: en una crisis repentina, lo que acaba de pasar predice mejor que lo aprendido en años normales.

## 16. Alertas de octubre 2026

Modelo elegido entrenado con todos los años conocidos menos 2020. Lanza 3 alertas por mes, el ritmo de la regla simple.

| Banco | Grupo | Morosidad | Cambio 3 meses |
|---|---|---|---|
| BANCOM | corporativo y grandes | 3.11% | +0.64 |
| Alfin Banco | corporativo y grandes | 0.28% | -0.16 |
| BANCOM | MIPYME | 14.11% | -1.54 |

Las tres son carteras pequeñas, coherente con el hallazgo 13.

## 17. Bodega en DuckDB con dbt

- Capas: **crudo** (Excel y JSON originales) → **limpio** (CSV generados en Python) → **bodega** (`data/bodega.duckdb`, modelada con dbt).
- Modelo en estrella: dimensiones de fecha, banco y tipo de crédito; hechos por banco y tipo (`fct_creditos`), por banco y grupo (`fct_cartera_segmento`), del sistema (`fct_sistema_segmento`) y de economía.
- **43 pruebas de calidad** en cada ejecución: duplicados, valores fuera de rango, meses faltantes, huecos en las series del BCRP, relaciones entre tablas y cuadre con la morosidad publicada (19,004 celdas, tolerancia de 0.05 puntos).
- La tabla de entrenamiento ahora lee de la bodega y sale **idéntica byte a byte** a la versión anterior.

Lo que encontraron las pruebas:

- **Monto negativo:** BBVA, corporativo refinanciado, septiembre 2024: -3 soles. Es un ajuste contable del propio archivo; se acepta hasta S/ -1,000 en vez de borrarlo.
- **Deutsche Bank sin saldo:** la SBS publica 0% de morosidad cuando no hay créditos; matemáticamente no está definida. El cuadre solo compara carteras con saldo.
- **Coma flotante:** carteras 100% atrasadas daban 100.00000000000001%; la prueba de rango tiene un margen mínimo.

## 18. Tablero en Streamlit

- `app/tablero.py` lee todo de la bodega: los datos de la SBS y el BCRP, y también los
  resultados del modelo, que ahora son dos tablas más de dbt (`alertas_actuales` e
  `historial_alertas`, con 7 pruebas propias). Se construyen en una etapa aparte, después de
  entrenar (`src/transformar.py modelo`), para que la primera ejecución no falle por archivos
  que aún no existen.
- Seis vistas: resumen del sistema, un banco, comparación entre bancos, contexto económico,
  alertas del mes con su historial y metodología.
- Decisiones de presentación: cada variable económica en su propio gráfico (nunca dos escalas
  en un mismo eje); los colores de los grupos son siempre los mismos en todas las vistas;
  líneas punteadas para la pandemia y la reclasificación de octubre de 2024; carteras de menos
  de S/ 100 millones ocultas en las comparaciones, porque un solo crédito mueve su porcentaje.
- La foto de octubre de 2026: morosidad de la banca 2.74% (-0.65 puntos en un año), cartera de
  alto riesgo 4.27%, S/ 413 mil millones en créditos directos, 20 bancos con créditos. MIPYME
  es el grupo más moroso (7.79%) pero bajó 2.35 puntos en un año.
- Historial del modelo en prueba: 2023 concentra 87 de las 206 alertas y 21 de los 42
  aciertos; en 2025 hubo 8 alertas y ninguna acertó. Las falsas alarmas superan a los aciertos
  todos los años, lo esperable con una precisión de 20%. El número de alertas por año cambia
  porque se marcan las 206 filas de mayor puntaje de todo el periodo (tantas como la regla
  simple), no un número fijo por mes.

## 19. Orquestación con Prefect y GitHub Actions

- `src/flujo_mensual.py` encadena todo en un flujo de Prefect: las descargas de la SBS y el
  BCRP corren en paralelo, con 3 reintentos y esperas crecientes (de 1 a 15 minutos); luego
  limpieza, bodega con pruebas de calidad, tabla de entrenamiento, modelo y resultados del
  modelo en la bodega. Si una prueba de calidad falla, el flujo se detiene antes de entrenar.
- Es incremental: si no llegó ningún archivo nuevo de la SBS y ninguna serie del BCRP cambió,
  termina en 4 segundos sin volver a entrenar. Con datos nuevos tarda alrededor de un minuto.
- Cada ejecución queda anotada (`data/registro/ejecuciones.csv`, también las fallidas) y deja
  un informe con las alertas del mes (`data/registro/ultima_ejecucion.md`).
- Pruebas hechas: ejecución completa, ejecución sin novedades, caída simulada del BCRP (3
  reintentos, se detiene sin tocar la bodega y anota el fallo) y primera ejecución desde una
  copia limpia con solo los archivos originales. Las alertas y métricas salieron idénticas
  byte a byte a las de la ejecución manual.
- `.github/workflows/actualizacion.yml` corre el flujo todos los lunes y también a pedido.
  Los datos se guardan entre ejecuciones en la caché de GitHub; el informe aparece en el
  resumen de cada ejecución y los resultados quedan como archivos descargables por 90 días.
  Si falla, GitHub avisa por correo.
- Primera ejecución en GitHub: 9 minutos desde cero. La SBS no bloqueó las descargas desde
  los servidores de GitHub (440 archivos). Las alertas y todas las cifras del modelo elegido
  salieron idénticas a las de la computadora local; solo los random forest y los pesos de la
  logística variaron en decimales, algo habitual al cambiar de procesador (Mac ARM frente a
  Linux x86). Ninguna conclusión depende de esas cifras.
- Detalle encontrado al probar: el BCRP ya publicó la tasa de diciembre y el PBI de octubre,
  pero las alertas de octubre no cambian, porque el PBI entra con un mes de rezago.

## Pendientes

- Seguir el desempeño en los meses nuevos para confirmar si las pistas nuevas ayudan.
- Probar pistas que ayuden en las carteras grandes (castigos, morosidad a más largo plazo, empleo).
- Considerar el tamaño de la cartera en la evaluación, no solo el número de aciertos.
