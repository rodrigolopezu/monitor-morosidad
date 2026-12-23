"""Flujo mensual: de las fuentes públicas a las alertas del tablero.

    .venv/bin/python src/flujo_mensual.py            # solo procesa si llegó algo nuevo
    .venv/bin/python src/flujo_mensual.py --forzar   # procesa todo de nuevo

Pasos: descarga (SBS y BCRP, en paralelo y con reintentos) -> limpieza -> bodega
DuckDB con pruebas de calidad (dbt) -> tabla de entrenamiento -> modelo -> resultados
del modelo en la bodega. Si una prueba de calidad falla, el flujo se detiene antes de
entrenar. Cada ejecución queda anotada en data/registro/.
"""
import argparse
import csv
import os
import time
from datetime import datetime
from pathlib import Path

os.environ.setdefault("PREFECT_SERVER_ANALYTICS_ENABLED", "false")
os.environ.setdefault("PREFECT_LOGGING_LEVEL", "INFO")

import duckdb  # noqa: E402
from prefect import flow, task  # noqa: E402
from prefect.artifacts import create_markdown_artifact  # noqa: E402

import armar_entrenamiento  # noqa: E402
import descargar_bcrp  # noqa: E402
import descargar_sbs  # noqa: E402
import entrenar_modelo  # noqa: E402
import limpiar_bcrp  # noqa: E402
import limpiar_sbs  # noqa: E402
import transformar  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
REGISTRO = RAIZ / "data" / "registro"
BODEGA = RAIZ / "data" / "bodega.duckdb"


def ejecutar(funcion, *args):
    """Los scripts avisan de un error con SystemExit; aquí se vuelve un error normal,
    para que Prefect lo registre y aplique los reintentos."""
    try:
        return funcion(*args)
    except SystemExit as salida:
        if salida.code not in (None, 0):
            raise RuntimeError(str(salida.code)) from None


# --- Tareas ------------------------------------------------------------------------
@task(name="descargar SBS", retries=3, retry_delay_seconds=[60, 300, 900])
def tarea_descargar_sbs():
    return ejecutar(descargar_sbs.descargar)


@task(name="descargar BCRP", retries=3, retry_delay_seconds=[30, 120, 600])
def tarea_descargar_bcrp():
    return ejecutar(descargar_bcrp.main)


@task(name="limpiar SBS")
def tarea_limpiar_sbs():
    ejecutar(limpiar_sbs.main)


@task(name="limpiar BCRP")
def tarea_limpiar_bcrp():
    ejecutar(limpiar_bcrp.main)


@task(name="bodega y pruebas de calidad")
def tarea_bodega():
    ejecutar(transformar.construir, "datos")


@task(name="tabla de entrenamiento")
def tarea_entrenamiento():
    ejecutar(armar_entrenamiento.main)


@task(name="entrenar modelo")
def tarea_modelo():
    ejecutar(entrenar_modelo.main)


@task(name="resultados del modelo en la bodega")
def tarea_resultados():
    ejecutar(transformar.construir, "modelo")


# --- Registro de cada ejecución -----------------------------------------------------
def anotar(fila):
    REGISTRO.mkdir(parents=True, exist_ok=True)
    ruta = REGISTRO / "ejecuciones.csv"
    nuevo = not ruta.exists()
    with ruta.open("a", newline="", encoding="utf-8") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=["inicio", "estado", "segundos",
                                                       "archivos_sbs", "series_bcrp",
                                                       "mes_sbs", "alertas", "detalle"])
        if nuevo:
            escritor.writeheader()
        escritor.writerow(fila)


def estado_de_la_bodega():
    with duckdb.connect(str(BODEGA), read_only=True) as con:
        mes_sbs = con.execute("select max(periodo) from fct_cartera_segmento").fetchall()[0][0]
        mes_bcrp = con.execute("select max(periodo) from fct_economia "
                               "where tasa_referencia is not null").fetchall()[0][0]
        alertas = con.execute("select banco, grupo, morosidad_pct, cambio_3m, puntaje "
                              "from alertas_actuales where alerta order by posicion").fetchall()
        periodo_alertas = con.execute("select max(periodo) from alertas_actuales").fetchall()[0][0]
    return mes_sbs, mes_bcrp, alertas, periodo_alertas


def informe(estado, nuevos_sbs, cambiadas_bcrp, segundos):
    mes_sbs, mes_bcrp, alertas, periodo_alertas = estado_de_la_bodega()
    lineas = [
        f"# Monitor de morosidad · ejecución del {datetime.now():%Y-%m-%d %H:%M}",
        "",
        f"- Estado: **{estado}** ({segundos:.0f} s)",
        f"- Archivos nuevos de la SBS: {len(nuevos_sbs)}"
        + (f" ({', '.join(nuevos_sbs)})" if nuevos_sbs else ""),
        f"- Series del BCRP que cambiaron: {len(cambiadas_bcrp)}"
        + (f" ({', '.join(cambiadas_bcrp)})" if cambiadas_bcrp else ""),
        f"- Último mes de la SBS en la bodega: {mes_sbs} · del BCRP: {mes_bcrp}",
        "",
        f"## Alertas de deterioro ({periodo_alertas})",
        "",
        "| Banco | Grupo | Morosidad | Cambio 3 meses | Puntaje |",
        "|---|---|---:|---:|---:|",
    ]
    lineas += [f"| {b} | {g} | {m:.2f}% | {c:+.2f} | {p:.2f} |" for b, g, m, c, p in alertas]
    texto = "\n".join(lineas) + "\n"
    REGISTRO.mkdir(parents=True, exist_ok=True)
    (REGISTRO / "ultima_ejecucion.md").write_text(texto, encoding="utf-8")
    create_markdown_artifact(key="informe-mensual", markdown=texto,
                             description="Resumen de la ejecución y alertas del mes")
    return mes_sbs, alertas


def registrar_fallo(flujo, ejecucion, estado):
    anotar({"inicio": datetime.now().isoformat(timespec="seconds"), "estado": "falló",
            "segundos": "", "archivos_sbs": "", "series_bcrp": "", "mes_sbs": "",
            "alertas": "", "detalle": estado.message})


# --- Flujo -------------------------------------------------------------------------
@flow(name="monitor-morosidad-mensual", log_prints=True, on_failure=[registrar_fallo])
def flujo_mensual(forzar: bool = False):
    inicio = datetime.now()
    reloj = time.monotonic()

    sbs, bcrp = tarea_descargar_sbs.submit(), tarea_descargar_bcrp.submit()
    nuevos_sbs, cambiadas_bcrp = sbs.result() or [], bcrp.result() or []

    hay_novedades = bool(nuevos_sbs or cambiadas_bcrp)
    if hay_novedades or forzar or not BODEGA.exists():
        limpieza = [tarea_limpiar_sbs.submit(), tarea_limpiar_bcrp.submit()]
        for paso in limpieza:
            paso.result()
        tarea_bodega()
        tarea_entrenamiento()
        tarea_modelo()
        tarea_resultados()
        estado = "actualizado"
    else:
        print("Sin datos nuevos: se mantiene la bodega y el modelo del mes anterior.")
        estado = "sin cambios"

    segundos = time.monotonic() - reloj
    mes_sbs, alertas = informe(estado, nuevos_sbs, cambiadas_bcrp, segundos)
    anotar({"inicio": inicio.isoformat(timespec="seconds"), "estado": estado,
            "segundos": round(segundos), "archivos_sbs": len(nuevos_sbs),
            "series_bcrp": len(cambiadas_bcrp), "mes_sbs": mes_sbs,
            "alertas": "; ".join(f"{b} ({g})" for b, g, *_ in alertas), "detalle": ""})
    return estado


if __name__ == "__main__":
    opciones = argparse.ArgumentParser(description=__doc__,
                                       formatter_class=argparse.RawDescriptionHelpFormatter)
    opciones.add_argument("--forzar", action="store_true",
                          help="procesar todo aunque no haya datos nuevos")
    flujo_mensual(forzar=opciones.parse_args().forzar)
