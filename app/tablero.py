"""Tablero del monitor de riesgo del sistema financiero peruano.

    .venv/bin/streamlit run app/tablero.py --server.address localhost

Lee la bodega data/bodega.duckdb y las métricas del modelo. Si no están (por ejemplo, en
Streamlit Community Cloud), descarga la última versión que publica el flujo semanal en
GitHub y la renueva cada pocas horas.
"""
import json
import os
import tempfile
import time
import urllib.request
from pathlib import Path

import altair as alt
import duckdb
import pandas as pd
import streamlit as st

RAIZ = Path(__file__).resolve().parent.parent
PUBLICADOS = "https://github.com/rodrigolopezu/monitor-morosidad/releases/download/datos"
RENOVAR_CADA = 6 * 3600  # segundos
LOCAL = (RAIZ / "data" / "bodega.duckdb", RAIZ / "data" / "modelo" / "metricas.json")
DESCARGADOS = Path(tempfile.gettempdir()) / "monitor-morosidad"

GRUPOS = ["corporativo y grandes", "mipyme", "consumo", "hipotecario"]
NOMBRE = {"corporativo y grandes": "Corporativo y grandes", "mipyme": "MIPYME",
          "consumo": "Consumo", "hipotecario": "Hipotecario", "total": "Total"}
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600"]  # orden fijo, validado para daltonismo
TEXTO, TEXTO_SUAVE, REJILLA = "#191919", "#666666", "#e5e5e5"
EVENTOS = pd.DataFrame({"fecha": pd.to_datetime(["2020-03-01", "2024-10-01"]),
                        "evento": ["Pandemia", "Reclasificación SBS"]})
SALDO_MINIMO_MILLONES = 100

st.set_page_config(page_title="Monitor de morosidad", layout="wide")
# En el celular no cabe el espacio para las etiquetas al final de las líneas
ES_MOVIL = "Mobi" in (st.context.headers.get("User-Agent") or "")


def descargar(nombre):
    """Baja un archivo publicado; primero a un temporal, para no dejar uno a medias."""
    destino = DESCARGADOS / nombre
    DESCARGADOS.mkdir(parents=True, exist_ok=True)
    pedido = urllib.request.Request(f"{PUBLICADOS}/{nombre}",
                                    headers={"User-Agent": "monitor-morosidad/0.1"})
    with urllib.request.urlopen(pedido, timeout=60) as respuesta:
        contenido = respuesta.read()
    temporal = destino.with_name(destino.name + ".parcial")
    temporal.write_bytes(contenido)
    temporal.replace(destino)


def ubicar_datos():
    """Usa los datos locales si existen; si no, los publicados en GitHub."""
    if os.environ.get("MONITOR_DATOS") != "publicados" and all(r.exists() for r in LOCAL):
        return LOCAL
    rutas = (DESCARGADOS / "bodega.duckdb", DESCARGADOS / "metricas.json")
    vencidos = [r for r in rutas
                if not r.exists() or time.time() - r.stat().st_mtime > RENOVAR_CADA]
    for ruta in vencidos:
        try:
            descargar(ruta.name)
        except OSError:
            if not ruta.exists():  # sin copia anterior no hay nada que mostrar
                st.error("No se pudieron descargar los datos publicados. Intenta en unos minutos.")
                st.stop()
            os.utime(ruta)  # se sigue con la copia anterior y se reintenta más tarde
    return rutas


BODEGA, METRICAS = ubicar_datos()


def consulta(sql):
    """Consulta la bodega; la caché se renueva cada vez que la bodega cambia."""
    return _consulta(sql, BODEGA.stat().st_mtime)


@st.cache_data
def _consulta(sql, version_bodega):
    with duckdb.connect(str(BODEGA), read_only=True) as con:
        tabla = con.execute(sql).df()
    if "periodo" in tabla:
        tabla["fecha"] = pd.to_datetime(tabla["periodo"] + "-01")
    return tabla


def mes_legible(periodo):
    meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
             "septiembre", "octubre", "noviembre", "diciembre"]
    anio, mes = periodo.split("-")
    return f"{meses[int(mes) - 1]} {anio}"


def eventos(desde, con_texto=True):
    marcas = EVENTOS[EVENTOS["fecha"] >= desde]
    reglas = alt.Chart(marcas).mark_rule(strokeDash=[4, 4], color="#999999").encode(
        x="fecha:T", tooltip=["evento"])
    if not con_texto or ES_MOVIL:
        return reglas
    textos = alt.Chart(marcas).mark_text(align="left", dx=4, dy=8, fontSize=11,
                                         color=TEXTO_SUAVE).encode(
        x="fecha:T", y=alt.value(0), text="evento")
    return reglas + textos


def separar(finales, y, todos, espacio=0.06):
    """Sube o baja las etiquetas finales para que no se monten entre sí."""
    minimo = espacio * (todos.max() - todos.min())
    finales = finales.sort_values(y).copy()
    posiciones = []
    for valor in finales[y]:
        posiciones.append(max(valor, posiciones[-1] + minimo) if posiciones else valor)
    finales["y_etiqueta"] = posiciones
    return finales


def lineas(datos, y, serie, orden, titulo_y, formato=".2f", con_eventos=True, alto=340):
    """Líneas con etiqueta al final de cada serie, cruz al pasar el cursor y tooltip."""
    datos = datos.dropna(subset=[y])
    colores = alt.Scale(domain=orden, range=SERIES[:len(orden)])
    base = alt.Chart(datos).encode(
        x=alt.X("fecha:T", title=None, axis=alt.Axis(format="%Y", grid=False)),
        y=alt.Y(f"{y}:Q", title=titulo_y, axis=alt.Axis(gridColor=REJILLA)),
        color=alt.Color(f"{serie}:N", scale=colores, sort=orden,
                        legend=alt.Legend(title=None, orient="top",
                                          **({"columns": 2} if ES_MOVIL else {}))))
    trazo = base.mark_line(strokeWidth=2)
    cercano = alt.selection_point(nearest=True, on="pointerover", fields=["fecha"], empty=False)
    puntos = base.mark_point(size=70, filled=True).encode(
        opacity=alt.condition(cercano, alt.value(1), alt.value(0)),
        tooltip=[alt.Tooltip(f"{serie}:N", title="Serie"),
                 alt.Tooltip("periodo:N", title="Mes"),
                 alt.Tooltip(f"{y}:Q", title=titulo_y, format=formato)]).add_params(cercano)
    cruz = alt.Chart(datos).mark_rule(color="#999999").encode(x="fecha:T").transform_filter(cercano)
    finales = separar(datos.sort_values("fecha").groupby(serie).tail(1), y, datos[y])
    etiquetas = alt.Chart(finales).mark_text(align="left", dx=6, fontSize=11, color=TEXTO).encode(
        x="fecha:T", y=alt.Y("y_etiqueta:Q", title=titulo_y), text=f"{serie}:N")
    capas = [trazo, cruz, puntos] + ([] if ES_MOVIL else [etiquetas])
    if con_eventos:
        capas.append(eventos(datos["fecha"].min()))
    return alt.layer(*capas).properties(height=alto,
                                        padding={"right": 10 if ES_MOVIL else 150})


def cifra(valor, sufijo="%", decimales=2):
    return "-" if pd.isna(valor) else f"{valor:,.{decimales}f}{sufijo}"


sistema = consulta("select * from fct_sistema_segmento")
carteras = consulta("select * from fct_cartera_segmento where segmento <> 'empresas sin desglose'")
economia = consulta("select * from fct_economia")
bancos = consulta("select * from dim_banco")
alertas = consulta("select * from alertas_actuales order by posicion")
historial = consulta("select * from historial_alertas")
metricas = json.loads(METRICAS.read_text())

ultimo = sistema["periodo"].max()
sistema["serie"] = sistema["segmento"].map(NOMBRE)
carteras["serie"] = carteras["segmento"].map(NOMBRE)
ORDEN = [NOMBRE[g] for g in GRUPOS]

st.title("Monitor de riesgo del sistema financiero peruano")
st.caption(f"Banca múltiple · datos de la SBS hasta {mes_legible(ultimo)} · "
           f"economía del BCRP · morosidad = créditos atrasados / créditos directos")

resumen, por_banco, comparar, contexto, alertas_tab, metodo = st.tabs(
    ["Resumen del sistema", "Por banco", "Comparar bancos", "Contexto económico",
     "Alertas de deterioro", "Metodología"])

# --- Resumen del sistema ---------------------------------------------------------
with resumen:
    total = sistema[sistema["segmento"] == "total"].set_index("periodo")
    hoy = total.loc[ultimo]
    hace_un_anio = total.loc[str(int(ultimo[:4]) - 1) + ultimo[4:]]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Morosidad de la banca", cifra(hoy["morosidad_pct"]),
              f"{hoy['morosidad_pct'] - hace_un_anio['morosidad_pct']:+.2f} pts en 12 meses",
              delta_color="inverse")
    c2.metric("Cartera de alto riesgo", cifra(hoy["alto_riesgo_pct"]),
              f"{hoy['alto_riesgo_pct'] - hace_un_anio['alto_riesgo_pct']:+.2f} pts en 12 meses",
              delta_color="inverse", help="Atrasados + refinanciados, sobre créditos directos")
    c3.metric("Créditos directos (S/ millones)", f"{hoy['saldo_miles_soles'] / 1000:,.0f}")
    c4.metric("Bancos con créditos", int(hoy["bancos"]))

    st.subheader("Morosidad por grupo de crédito")
    grupos = sistema[sistema["segmento"].isin(GRUPOS)]
    st.altair_chart(lineas(grupos, "morosidad_pct", "serie", ORDEN, "Morosidad (%)"),
                    use_container_width=True)
    st.caption("Los grupos de empresas existen desde octubre de 2010. Desde octubre de 2024 "
               "la SBS clasifica distinto a las empresas: esos grupos no son comparables "
               "con los meses anteriores. Líneas punteadas: inicio de la pandemia y "
               "reclasificación de la SBS.")

    tabla = grupos[grupos["periodo"] == ultimo].set_index("segmento").reindex(GRUPOS)
    previo = lambda meses: grupos.assign(
        clave=grupos["fecha"] + pd.DateOffset(months=meses)).set_index(
        ["segmento", "clave"])["morosidad_pct"]
    fecha_ultima = pd.Timestamp(ultimo + "-01")
    tabla["cambio_3m"] = [tabla.loc[g, "morosidad_pct"] - previo(3).get((g, fecha_ultima))
                          for g in GRUPOS]
    tabla["cambio_12m"] = [tabla.loc[g, "morosidad_pct"] - previo(12).get((g, fecha_ultima))
                           for g in GRUPOS]
    st.dataframe(pd.DataFrame({
        "Grupo": ORDEN,
        "Morosidad": tabla["morosidad_pct"].to_numpy(),
        "Cambio 3 meses (pts)": tabla["cambio_3m"].to_numpy(),
        "Cambio 12 meses (pts)": tabla["cambio_12m"].to_numpy(),
        "Alto riesgo": tabla["alto_riesgo_pct"].to_numpy(),
        "Saldo (S/ millones)": (tabla["saldo_miles_soles"] / 1000).to_numpy(),
    }), hide_index=True, use_container_width=True, column_config={
        "Morosidad": st.column_config.NumberColumn(format="%.2f%%"),
        "Alto riesgo": st.column_config.NumberColumn(format="%.2f%%"),
        "Cambio 3 meses (pts)": st.column_config.NumberColumn(format="%+.2f"),
        "Cambio 12 meses (pts)": st.column_config.NumberColumn(format="%+.2f"),
        "Saldo (S/ millones)": st.column_config.NumberColumn(format="%,.0f"),
    })
    if ultimo < "2025-10":
        st.caption("Ojo: el cambio de 12 meses de los grupos de empresas cruza la "
                   "reclasificación de octubre de 2024.")

# --- Por banco ---------------------------------------------------------------------
with por_banco:
    activos = bancos[bancos["activo"]].sort_values("banco")["banco"].tolist()
    otros = bancos[~bancos["activo"]].sort_values("banco")["banco"].tolist()
    elegido = st.selectbox("Banco", activos + otros, index=activos.index("BCP"),
                           format_func=lambda b: b if b in activos else f"{b} (ya no opera)")
    del_banco = carteras[carteras["banco"] == elegido]
    fila = bancos.set_index("banco").loc[elegido]
    st.caption(f"Nombres en la SBS: {fila['nombres_en_sbs']} · con datos de "
               f"{mes_legible(fila['primer_periodo'])} a {mes_legible(fila['ultimo_periodo'])}")

    mes_banco = del_banco["periodo"].max()
    actual = del_banco[del_banco["periodo"] == mes_banco]
    saldo = actual["saldo_miles_soles"].sum()
    morosidad_banco = 100 * actual["atrasado_miles_soles"].sum() / saldo if saldo else None
    c1, c2, c3 = st.columns(3)
    c1.metric(f"Morosidad total ({mes_legible(mes_banco)})", cifra(morosidad_banco),
              f"{morosidad_banco - total.loc[mes_banco, 'morosidad_pct']:+.2f} pts frente a la banca"
              if morosidad_banco is not None else None, delta_color="inverse")
    c2.metric("Créditos directos (S/ millones)", f"{saldo / 1000:,.0f}")
    participacion = 100 * saldo / total.loc[mes_banco, "saldo_miles_soles"]
    c3.metric("Participación en la banca", cifra(participacion, decimales=1))

    st.subheader(f"Morosidad de {elegido} por grupo")
    visibles = del_banco[del_banco["saldo_miles_soles"] >= SALDO_MINIMO_MILLONES * 1000]
    if visibles.empty:
        st.info(f"Ninguna cartera de este banco llegó a S/ {SALDO_MINIMO_MILLONES} millones.")
    else:
        presentes = [s for s in ORDEN if s in set(visibles["serie"])]
        st.altair_chart(lineas(visibles, "morosidad_pct", "serie", presentes, "Morosidad (%)"),
                        use_container_width=True)
        st.caption(f"Se muestran meses con al menos S/ {SALDO_MINIMO_MILLONES} millones en el "
                   "grupo: en carteras más chicas, un solo crédito mueve mucho el porcentaje.")

# --- Comparar bancos -----------------------------------------------------------------
with comparar:
    grupo = st.selectbox("Grupo de crédito", GRUPOS, format_func=NOMBRE.get)
    del_grupo = carteras[(carteras["segmento"] == grupo)
                         & (carteras["saldo_miles_soles"] >= SALDO_MINIMO_MILLONES * 1000)]
    foto = del_grupo[del_grupo["periodo"] == ultimo].sort_values("morosidad_pct", ascending=False)
    referencia = sistema[(sistema["segmento"] == grupo) & (sistema["periodo"] == ultimo)]
    st.subheader(f"{NOMBRE[grupo]}: morosidad por banco en {mes_legible(ultimo)}")
    barras = alt.Chart(foto).mark_bar(color=SERIES[0], cornerRadiusEnd=4, height=14).encode(
        x=alt.X("morosidad_pct:Q", title="Morosidad (%)", axis=alt.Axis(gridColor=REJILLA)),
        y=alt.Y("banco:N", sort="-x", title=None, axis=alt.Axis(labelLimit=220)),
        tooltip=[alt.Tooltip("banco:N", title="Banco"),
                 alt.Tooltip("morosidad_pct:Q", title="Morosidad (%)", format=".2f"),
                 alt.Tooltip("saldo_miles_soles:Q", title="Saldo (miles de S/)", format=",.0f")])
    valores = barras.mark_text(align="left", dx=4, fontSize=11, color=TEXTO).encode(
        text=alt.Text("morosidad_pct:Q", format=".2f"))
    regla = alt.Chart(referencia).mark_rule(color=TEXTO_SUAVE, strokeDash=[4, 4]).encode(
        x="morosidad_pct:Q", tooltip=[alt.Tooltip("morosidad_pct:Q", title="Banca", format=".2f")])
    st.altair_chart((barras + valores + regla).properties(height=26 * len(foto) + 30),
                    use_container_width=True)
    st.caption(f"Línea punteada: la banca en conjunto "
               f"({cifra(referencia['morosidad_pct'].iloc[0])}). Solo carteras de al menos "
               f"S/ {SALDO_MINIMO_MILLONES} millones.")

    st.subheader("Evolución")
    candidatos = sorted(del_grupo["banco"].unique())
    por_defecto = [b for b in ["BCP", "BBVA Perú", "Interbank", "Scotiabank Perú"]
                   if b in candidatos]
    elegidos = st.multiselect("Bancos (hasta 4)", candidatos, default=por_defecto,
                              max_selections=4)
    if elegidos:
        st.altair_chart(lineas(del_grupo[del_grupo["banco"].isin(elegidos)],
                               "morosidad_pct", "banco", elegidos, "Morosidad (%)"),
                        use_container_width=True)

# --- Contexto económico ----------------------------------------------------------------
with contexto:
    st.subheader("Variables económicas")
    st.caption("Cada serie en su propio gráfico y escala. Que dos series se muevan juntas "
               "no demuestra que una cause la otra.")
    series = [("inflacion_12m", "Inflación a 12 meses (%)"),
              ("tasa_referencia", "Tasa de referencia del BCRP (%)"),
              ("tipo_cambio", "Tipo de cambio (S/ por dólar)"),
              ("pbi_var_12m", "Crecimiento del PBI a 12 meses (%)")]
    for fila_graficos in (series[:2], series[2:]):
        columnas = st.columns(2)
        for columna, (campo, titulo) in zip(columnas, fila_graficos):
            datos = economia[economia["fecha"] >= "2008-01-01"]
            columna.markdown(f"**{titulo}**")
            serie = alt.Chart(datos.dropna(subset=[campo])).mark_line(
                strokeWidth=2, color=SERIES[0]).encode(
                x=alt.X("fecha:T", title=None, axis=alt.Axis(format="%Y", grid=False)),
                y=alt.Y(f"{campo}:Q", title=None, axis=alt.Axis(gridColor=REJILLA)),
                tooltip=[alt.Tooltip("periodo:N", title="Mes"),
                         alt.Tooltip(f"{campo}:Q", title=titulo, format=".2f")])
            columna.altair_chart((serie + eventos(pd.Timestamp("2008-01-01"), False))
                                 .properties(height=220), use_container_width=True)
    st.caption("Líneas punteadas: inicio de la pandemia (marzo 2020) y reclasificación de "
               "créditos de la SBS (octubre 2024).")
    st.caption("El PBI cae 39% en abril de 2020 y crece 60% un año después: es la comparación "
               "contra el confinamiento, no un auge real.")

# --- Alertas de deterioro --------------------------------------------------------------
with alertas_tab:
    mes_alertas = alertas["periodo"].iloc[0]
    prueba = metricas["prueba"]
    modelo = metricas["modelo_elegido"]
    st.subheader(f"Carteras con mayor riesgo de deterioro · {mes_legible(mes_alertas)}")
    st.markdown(
        "**Deterioro:** en los 3 meses siguientes, la morosidad sube al menos 0.5 puntos "
        "y además 20% de su valor. Se evalúan carteras de al menos S/ 100 millones. "
        f"Se marcan las **{metricas['alertas_por_mes']} carteras de mayor puntaje**: es el "
        "promedio mensual de alertas de la regla simple, para que la comparación sea justa.")
    st.caption("Como la SBS publica con cerca de un mes de retraso, el aviso llega con unos "
               "2 meses de anticipación.")

    vista = alertas.head(15).assign(
        estado=lambda d: d["alerta"].map({True: "⚠ Alerta", False: "En observación"}),
        grupo=lambda d: d["grupo"].map(NOMBRE))
    st.dataframe(vista[["posicion", "estado", "banco", "grupo", "morosidad_pct", "cambio_3m",
                        "subida_necesaria", "saldo_millones_soles", "puntaje"]],
                 hide_index=True, use_container_width=True, height=35 * len(vista) + 40,
                 column_config={
                     "posicion": st.column_config.NumberColumn("#"),
                     "estado": "Estado", "banco": "Banco", "grupo": "Grupo",
                     "morosidad_pct": st.column_config.NumberColumn("Morosidad", format="%.2f%%"),
                     "cambio_3m": st.column_config.NumberColumn("Cambio 3 meses (pts)",
                                                                format="%+.2f"),
                     "saldo_millones_soles": st.column_config.NumberColumn(
                         "Saldo (S/ millones)", format="%,.0f"),
                     "subida_necesaria": st.column_config.NumberColumn(
                         "Subida exigida (pts)", format="%.2f",
                         help="Cuánto tendría que subir para contar como deterioro"),
                     "puntaje": st.column_config.ProgressColumn(
                         "Puntaje de riesgo", min_value=0, max_value=1, format="%.2f"),
                 })
    st.caption("El puntaje ordena las carteras de más a menos riesgo; no es una probabilidad "
               "calibrada. Las carteras pequeñas tienden a puntuar alto porque su morosidad "
               "se mueve más.")

    st.subheader("¿Cuánto acertó en el pasado?")
    st.markdown(f"Periodo de prueba: **2021 a julio de 2026**, con un modelo entrenado solo "
                f"con 2008-2019. Modelo: **{modelo}**, elegido con la validación de 2014-2019 "
                "antes de mirar este periodo.")
    filas = [("Regla simple: «si ya subió, seguirá»", prueba["regla simple"]),
             ("Modelo", prueba[modelo])]
    c1, c2 = st.columns([3, 2])
    c1.dataframe(pd.DataFrame({
        "Método": [n for n, _ in filas],
        "Alertas": [r["alertas"] for _, r in filas],
        "Aciertos": [r["aciertos"] for _, r in filas],
        "Precisión": [100 * r["precision"] for _, r in filas],
        "Cobertura": [100 * r["cobertura"] for _, r in filas],
    }), hide_index=True, use_container_width=True, column_config={
        "Precisión": st.column_config.NumberColumn(format="%.0f%%",
                                                   help="De las alertas, cuántas fueron ciertas"),
        "Cobertura": st.column_config.NumberColumn(format="%.0f%%",
                                                   help="De los deterioros, cuántos se avisaron"),
    })
    bajo, alto = metricas["ventaja_precision_intervalo_90"]
    c2.markdown(
        f"La ventaja en precisión es de "
        f"**{100 * (prueba[modelo]['precision'] - prueba['regla simple']['precision']):+.0f} "
        f"puntos**. Remuestreando meses, es positiva en el "
        f"{100 * metricas['remuestreos_con_ventaja']:.0f}% de los casos (entre "
        f"{100 * bajo:+.0f} y {100 * alto:+.0f} puntos): una mejora modesta, no del todo segura.")

    tamanio = metricas["por_tamanio_prueba"]
    st.dataframe(pd.DataFrame([
        {"Carteras": {"pequeñas": "Menos de S/ 1,000 millones",
                      "grandes": "S/ 1,000 millones o más"}.get(etiqueta, etiqueta),
         "Regla simple": f"{100 * m['regla simple']['precision']:.0f}% / "
                         f"{100 * m['regla simple']['cobertura']:.0f}%",
         "Modelo": f"{100 * m['elegido']['precision']:.0f}% / "
                   f"{100 * m['elegido']['cobertura']:.0f}%"}
        for etiqueta, m in tamanio.items()]), hide_index=True, use_container_width=True)
    st.caption("Precisión / cobertura según el tamaño de la cartera.")

    with st.expander("Todas las configuraciones probadas"):
        st.markdown("La elección se hizo con la validación año por año (2014-2019). En prueba, "
                    "las configuraciones con las pistas nuevas salen mejor, pero como no las "
                    "eligió la validación, no se toman como resultado: los meses nuevos dirán "
                    "si la mejora se sostiene.")
        validacion = metricas["validacion"]
        st.dataframe(pd.DataFrame([
            {"Configuración": nombre,
             "Validación (AP)": validacion[nombre]["ap"],
             "Prueba: precisión": 100 * r["precision"],
             "Prueba: cobertura": 100 * r["cobertura"]}
            for nombre, r in prueba.items() if nombre != "regla simple"]),
            hide_index=True, use_container_width=True, column_config={
                "Validación (AP)": st.column_config.NumberColumn(format="%.3f"),
                "Prueba: precisión": st.column_config.NumberColumn(format="%.0f%%"),
                "Prueba: cobertura": st.column_config.NumberColumn(format="%.0f%%")})

    st.subheader("Historial de alertas del modelo")
    st.caption(f"En la prueba, el modelo marca las {prueba[modelo]['alertas']} filas de mayor "
               "puntaje de todo el periodo, tantas como la regla simple. Por eso el número de "
               "alertas cambia de un año a otro: sube cuando el riesgo general sube.")
    por_anio = (historial[historial["alerta_modelo"]]
                .assign(anio=lambda d: d["periodo"].str[:4])
                .groupby(["anio", "resultado_modelo"]).size().reset_index(name="alertas"))
    st.altair_chart(alt.Chart(por_anio).mark_bar(cornerRadiusEnd=4).encode(
        x=alt.X("anio:N", title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("alertas:Q", title="Alertas", axis=alt.Axis(gridColor=REJILLA)),
        color=alt.Color("resultado_modelo:N", title=None,
                        scale=alt.Scale(domain=["acierto", "falsa alarma"],
                                        range=[SERIES[0], SERIES[1]]),
                        legend=alt.Legend(orient="top")),
        xOffset="resultado_modelo:N",
        tooltip=[alt.Tooltip("anio:N", title="Año"),
                 alt.Tooltip("resultado_modelo:N", title="Resultado"),
                 alt.Tooltip("alertas:Q", title="Alertas")]).properties(height=260),
        use_container_width=True)
    resultado = st.selectbox("Ver casos", ["acierto", "falsa alarma", "no detectado"])
    casos = historial[historial["resultado_modelo"] == resultado].sort_values(
        "periodo", ascending=False)
    st.dataframe(casos.assign(grupo=casos["grupo"].map(NOMBRE))[
        ["periodo", "banco", "grupo", "morosidad_pct", "morosidad_en_3m_pct",
         "saldo_millones_soles"]], hide_index=True, use_container_width=True, column_config={
        "periodo": "Mes", "banco": "Banco", "grupo": "Grupo",
        "morosidad_pct": st.column_config.NumberColumn("Morosidad", format="%.2f%%"),
        "morosidad_en_3m_pct": st.column_config.NumberColumn("3 meses después", format="%.2f%%"),
        "saldo_millones_soles": st.column_config.NumberColumn("Saldo (S/ millones)",
                                                              format="%,.0f")})

# --- Metodología -------------------------------------------------------------------
with metodo:
    st.markdown("""
### Datos
- **SBS:** reportes mensuales de banca múltiple desde junio de 2008: créditos por tipo y
  situación (B-2334) y morosidad publicada (B-2362).
- **BCRP:** inflación, tipo de cambio, tasa de referencia y PBI, por su API.

### Flujo
1. Descarga incremental: solo baja lo nuevo y guarda cada archivo original con su fecha.
2. Limpieza en Python: unifica nombres de bancos (cambios de nombre y fusiones) y convierte
   los Excel en tablas.
3. Bodega DuckDB modelada con dbt, en estrella, con 50 pruebas de calidad, entre ellas el
   cuadre de la morosidad calculada contra la publicada (19,004 celdas).
4. Modelo de alerta temprana y este tablero.

### Modelo
- Una fila por banco, grupo de crédito y mes, con solo lo que ya estaba publicado en esa fecha.
- Respuesta: si la cartera se deteriora en los 3 meses siguientes.
- Entrenamiento 2008-2019, prueba 2021-2026; 2020 se evalúa aparte.
- Se compara siempre con una regla simple y con el mismo número de alertas.

### Limitaciones
- Son datos agregados por banco, no de clientes.
- El BCRP entrega cifras ya corregidas, no las que se veían en cada momento.
- En octubre de 2024 la SBS cambió la clasificación de los créditos a empresas.
- La ventaja del modelo es modesta y se concentra en carteras pequeñas.
- Las relaciones encontradas no demuestran causas.
""")
