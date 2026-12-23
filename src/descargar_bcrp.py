"""Descarga las series económicas de la API del BCRP.

    .venv/bin/python src/descargar_bcrp.py

El BCRP corrige cifras pasadas, así que se guarda una copia con fecha
cada vez que la respuesta cambia; si no cambió nada, no se guarda.
"""
import csv
import json
import urllib.request
from datetime import date, datetime
from pathlib import Path

API = "https://estadisticas.bcrp.gob.pe/estadisticas/series/api"
RAIZ = Path(__file__).resolve().parent.parent
DESTINO = RAIZ / "data" / "raw" / "bcrp"
INICIO = "2007-1"  # antes que la SBS, para poder calcular cambios anuales


def pedir(codigo):
    """Pide una serie mensual. De una en una: así no se confunde cuál es cuál."""
    hoy = date.today()
    url = f"{API}/{codigo}/json/{INICIO}/{hoy.year}-{hoy.month}"
    pedido = urllib.request.Request(url, headers={"User-Agent": "monitor-morosidad/0.1"})
    with urllib.request.urlopen(pedido, timeout=60) as respuesta:
        contenido = respuesta.read()
    datos = json.loads(contenido)  # falla aquí si llegó una página de error
    if not datos.get("periods"):
        raise SystemExit(f"{codigo}: la API respondió sin datos")
    return contenido, datos


def main():
    """Guarda las series que cambiaron y devuelve sus códigos."""
    with (RAIZ / "config" / "series_bcrp.csv").open(encoding="utf-8") as archivo:
        series = list(csv.DictReader(archivo))
    cambiadas = []

    for serie in series:
        codigo = serie["codigo"]
        contenido, datos = pedir(codigo)
        carpeta = DESTINO / codigo
        carpeta.mkdir(parents=True, exist_ok=True)

        anteriores = sorted(carpeta.glob("*.json"))
        if anteriores and json.loads(anteriores[-1].read_bytes())["periods"] == datos["periods"]:
            print(f"{codigo}: sin cambios")
            continue

        ruta = carpeta / f"{datetime.now():%Y-%m-%d_%H%M%S}.json"
        ruta.write_bytes(contenido)
        cambiadas.append(codigo)
        print(f"{codigo}: guardado, {len(datos['periods'])} meses, "
              f"último {datos['periods'][-1]['name']}")
    return cambiadas


if __name__ == "__main__":
    main()
