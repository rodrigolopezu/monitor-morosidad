"""Junta las series del BCRP en una sola tabla, una fila por mes.

    .venv/bin/python src/limpiar_bcrp.py

Lee la copia más reciente de cada serie y escribe data/limpio/economia.csv.
"""
import csv
import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CRUDO = RAIZ / "data" / "raw" / "bcrp"
SALIDA = RAIZ / "data" / "limpio" / "economia.csv"
MESES = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]


def periodo(nombre):
    """'Ene.2026' -> '2026-01', el mismo formato que las tablas de la SBS."""
    mes, anio = nombre.split(".")
    mes = "Sep" if mes == "Set" else mes
    return f"{anio}-{MESES.index(mes) + 1:02d}"


def leer_serie(serie):
    copias = sorted((CRUDO / serie["codigo"]).glob("*.json"))
    if not copias:
        raise SystemExit(f"Falta {serie['codigo']}: corre primero descargar_bcrp.py")
    datos = json.loads(copias[-1].read_bytes())

    titulo = datos["config"]["series"][0]["name"]
    if serie["debe_decir"].lower() not in titulo.lower():
        raise SystemExit(f"{serie['codigo']} no es lo esperado: {titulo}")

    valores = {}
    for fila in datos["periods"]:
        clave = periodo(fila["name"])
        if clave in valores:
            raise SystemExit(f"{serie['codigo']}: mes repetido {clave}")
        texto = fila["values"][0]
        valores[clave] = None if texto in ("n.d.", "") else float(texto)
    return valores


def meses_entre(primero, ultimo):
    anio, mes = map(int, primero.split("-"))
    while f"{anio}-{mes:02d}" <= ultimo:
        yield f"{anio}-{mes:02d}"
        anio, mes = (anio + 1, 1) if mes == 12 else (anio, mes + 1)


def main():
    with (RAIZ / "config" / "series_bcrp.csv").open(encoding="utf-8") as archivo:
        series = list(csv.DictReader(archivo))
    datos = {s["columna"]: leer_serie(s) for s in series}

    todos = sorted({p for valores in datos.values() for p in valores})
    filas = list(meses_entre(todos[0], todos[-1]))

    for columna, valores in datos.items():
        con_dato = [p for p in filas if valores.get(p) is not None]
        huecos = [p for p in meses_entre(con_dato[0], con_dato[-1]) if valores.get(p) is None]
        print(f"{columna:<16} {con_dato[0]} a {con_dato[-1]} | huecos: {len(huecos)} {huecos[:5]}")

    def pbi_anual(p):
        """Cuánto creció el PBI respecto del mismo mes del año anterior (%)."""
        anio, mes = p.split("-")
        ahora = datos["pbi_indice"].get(p)
        antes = datos["pbi_indice"].get(f"{int(anio) - 1}-{mes}")
        return 100 * (ahora / antes - 1) if ahora and antes else None

    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    with SALIDA.open("w", newline="", encoding="utf-8-sig") as archivo:
        escritor = csv.writer(archivo)
        escritor.writerow(["periodo", *datos, "pbi_var_12m"])
        for p in filas:
            fila = [datos[c].get(p) for c in datos] + [pbi_anual(p)]
            escritor.writerow([p] + ["" if v is None else round(v, 4) for v in fila])
    print(f"economia.csv: {len(filas)} meses")


if __name__ == "__main__":
    main()
