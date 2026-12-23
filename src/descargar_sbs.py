"""Descarga los reportes mensuales de la SBS (banca múltiple).

Se puede correr las veces que haga falta: solo baja lo que todavía no está.

    python3 src/descargar_sbs.py
    python3 src/descargar_sbs.py --desde 2026-08 --hasta 2026-10
"""
import argparse
import csv
import time
import urllib.error
import urllib.request
from datetime import date, datetime
from pathlib import Path

BASE = "https://intranet2.sbs.gob.pe/estadistica/financiera"
REPORTES = {
    "B-2362": "morosidad por tipo y modalidad (%)",
    "B-2334": "créditos por tipo y situación (miles de S/)",
}
# Nombre de la carpeta y abreviatura que usa la SBS para cada mes
MESES = [
    ("Enero", "en"), ("Febrero", "fe"), ("Marzo", "ma"), ("Abril", "ab"),
    ("Mayo", "my"), ("Junio", "jn"), ("Julio", "jl"), ("Agosto", "ag"),
    ("Setiembre", "se"), ("Octubre", "oc"), ("Noviembre", "no"), ("Diciembre", "di"),
]
RAIZ = Path(__file__).resolve().parent.parent
DESTINO = RAIZ / "data" / "raw" / "sbs"
REGISTRO = DESTINO / "registro_descargas.csv"
PAUSA = 0.5  # segundos entre pedidos, para no recargar el servidor
FIRMAS_EXCEL = (b"\xd0\xcf\x11\xe0", b"PK\x03\x04")  # .xls antiguo y .xlsx


def meses(desde, hasta):
    """Genera (año, mes) desde `desde` hasta `hasta`, ambos incluidos."""
    anio, mes = desde
    while (anio, mes) <= hasta:
        yield anio, mes
        anio, mes = (anio + 1, 1) if mes == 12 else (anio, mes + 1)


def pedir(url):
    """Devuelve (contenido, fecha de modificación) o None si no existe."""
    pedido = urllib.request.Request(url, headers={"User-Agent": "monitor-morosidad/0.1"})
    try:
        with urllib.request.urlopen(pedido, timeout=60) as respuesta:
            contenido = respuesta.read()
            modificado = respuesta.headers.get("Last-Modified", "")
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise
    if b"Incapsula" in contenido[:2000]:
        raise SystemExit("La SBS bloqueó el pedido. Se detiene la descarga.")
    # Un código 200 no basta: hay que comprobar que llegó un Excel
    if not contenido.startswith(FIRMAS_EXCEL):
        return None
    return contenido, modificado


def anotar(fila):
    nuevo = not REGISTRO.exists()
    with REGISTRO.open("a", newline="", encoding="utf-8") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=fila.keys())
        if nuevo:
            escritor.writeheader()
        escritor.writerow(fila)


def descargar(desde=(2008, 6), hasta=None):
    """Baja lo que falta y devuelve la lista de archivos nuevos."""
    hoy = date.today()
    hasta = hasta or (hoy.year, hoy.month)
    nuevos, existentes, faltantes = [], 0, []
    for anio, mes in meses(desde, hasta):
        carpeta_mes, abreviatura = MESES[mes - 1]
        for reporte in REPORTES:
            nombre = f"{reporte}-{abreviatura}{anio}.XLS"
            ruta = DESTINO / reporte / f"{anio}-{mes:02d}_{nombre}"
            if ruta.exists():
                existentes += 1
                continue

            url = f"{BASE}/{anio}/{carpeta_mes}/{nombre}"
            resultado = pedir(url)
            time.sleep(PAUSA)
            if resultado is None:
                faltantes.append(f"{reporte} {anio}-{mes:02d}")
                continue

            contenido, modificado = resultado
            ruta.parent.mkdir(parents=True, exist_ok=True)
            # Primero a un temporal: si se corta, no queda un archivo a medias
            temporal = ruta.with_suffix(".parcial")
            temporal.write_bytes(contenido)
            temporal.rename(ruta)
            anotar({
                "reporte": reporte,
                "periodo": f"{anio}-{mes:02d}",
                "descargado_el": datetime.now().isoformat(timespec="seconds"),
                "modificado_en_sbs": modificado,
                "bytes": len(contenido),
                "url": url,
            })
            nuevos.append(f"{reporte} {anio}-{mes:02d}")

    print(f"Nuevos: {len(nuevos)} | ya estaban: {existentes} | no disponibles: {len(faltantes)}")
    for faltante in faltantes:
        print("  sin archivo:", faltante)
    return nuevos


def main():
    leer_mes = lambda texto: tuple(map(int, texto.split("-")))
    hoy = date.today()
    opciones = argparse.ArgumentParser(description=__doc__)
    opciones.add_argument("--desde", type=leer_mes, default=(2008, 6))
    opciones.add_argument("--hasta", type=leer_mes, default=(hoy.year, hoy.month))
    args = opciones.parse_args()
    descargar(args.desde, args.hasta)


if __name__ == "__main__":
    main()
