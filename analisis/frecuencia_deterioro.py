"""¿Cada cuánto se deteriora un banco en un grupo de crédito? Compara definiciones.

    python3 analisis/frecuencia_deterioro.py
"""
import csv
from collections import defaultdict
from pathlib import Path

DATOS = Path(__file__).resolve().parent.parent / "data" / "limpio" / "morosidad.csv"
SALDO_MINIMO = 100_000  # miles de soles (S/ 100 millones): ignora carteras diminutas
HORIZONTE = 3           # meses
EMPRESAS = ("corporativo y grandes", "mipyme")

# (puntos que debe subir, cuánto debe crecer respecto de lo que era)
REGLAS = {
    "sube 0.5 puntos o más": (0.5, 0.0),
    "sube 1 punto o más": (1.0, 0.0),
    "sube 0.5 puntos y además 20%": (0.5, 0.20),
}


def indice(periodo):
    anio, mes = map(int, periodo.split("-"))
    return anio * 12 + mes - 1


CORTE = indice("2024-10")  # cambió la clasificación de los créditos a empresas

sumas = defaultdict(lambda: [0.0, 0.0])  # (banco, segmento, mes) -> [atrasado, saldo]
with DATOS.open(encoding="utf-8-sig") as archivo:
    for fila in csv.DictReader(archivo):
        if fila["segmento"] == "empresas sin desglose":
            continue
        clave = fila["banco"], fila["segmento"], indice(fila["periodo"])
        sumas[clave][0] += float(fila["atrasado_miles_soles"])
        sumas[clave][1] += float(fila["saldo_miles_soles"])

mora = {k: 100 * a / s for k, (a, s) in sumas.items() if s > 0}


def cruza_corte(segmento, desde, hasta):
    return segmento in EMPRESAS and desde < CORTE <= hasta


def se_deteriora(antes, despues, puntos, relativo):
    return despues - antes >= puntos and despues >= antes * (1 + relativo)


casos = []  # (segmento, mora hace 3 meses, mora hoy, mora en 3 meses)
for (banco, segmento, t), hoy in mora.items():
    antes = mora.get((banco, segmento, t - HORIZONTE))
    despues = mora.get((banco, segmento, t + HORIZONTE))
    if sumas[banco, segmento, t][1] < SALDO_MINIMO or antes is None or despues is None:
        continue
    if cruza_corte(segmento, t - HORIZONTE, t + HORIZONTE):
        continue
    casos.append((segmento, antes, hoy, despues))

segmentos = sorted({c[0] for c in casos})
print(f"Casos (banco, grupo, mes): {len(casos):,}")
for nombre, (puntos, relativo) in REGLAS.items():
    reales = [se_deteriora(h, d, puntos, relativo) for _, _, h, d in casos]
    alertas = [se_deteriora(a, h, puntos, relativo) for _, a, h, _ in casos]
    aciertos = sum(r and al for r, al in zip(reales, alertas))
    print(f"\n{nombre}: ocurre en {sum(reales):,} casos ({100 * sum(reales) / len(casos):.1f}%)")
    for s in segmentos:
        del_grupo = [r for r, c in zip(reales, casos) if c[0] == s]
        print(f"   {s:<22} {100 * sum(del_grupo) / len(del_grupo):5.1f}%  de {len(del_grupo):,}")
    print(f"   regla simple 'si ya subió, seguirá': {sum(alertas):,} alertas, "
          f"acierta {100 * aciertos / sum(alertas):.0f}%, "
          f"detecta {100 * aciertos / sum(reales):.0f}% de los deterioros")
