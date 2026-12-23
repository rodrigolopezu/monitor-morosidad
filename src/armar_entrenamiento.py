"""Arma la tabla de entrenamiento: una fila por banco, grupo de crédito y mes.

    .venv/bin/python src/armar_entrenamiento.py

Cada fila tiene las pistas que ya se conocían y la respuesta: si la morosidad
se deterioró en los 3 meses siguientes. Escribe dos archivos en data/modelo:
- entrenamiento.csv: filas con respuesta conocida (para entrenar y evaluar).
- actual.csv: el último mes publicado, que aún no tiene respuesta (para alertar).
"""
import csv
import math
import random
import statistics
from collections import defaultdict
from pathlib import Path

import duckdb
import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
BODEGA = RAIZ / "data" / "bodega.duckdb"
SALIDA = RAIZ / "data" / "modelo"

HORIZONTE = 3             # meses hacia adelante
SUBE_PUNTOS = 0.5         # definición de deterioro: sube al menos estos puntos...
SUBE_RELATIVO = 0.20      # ...y además este porcentaje de lo que era
SALDO_MINIMO = 100_000    # miles de soles (S/ 100 millones)
EMPRESAS = ("corporativo y grandes", "mipyme")
PISTAS_BASE = ["morosidad_hoy", "cambio_3m", "magnitud_cambio_3m", "cambio_12m",
               "crecimiento_cartera_12m", "pct_refinanciado", "log_saldo", "cambio_sistema_3m",
               "tasa_referencia", "inflacion_12m", "pbi_var_12m", "tipo_cambio_var_12m"]
PISTAS_NUEVAS = ["volatilidad_12m", "subida_necesaria", "exigencia_relativa", "cambio_6m",
                 "pct_alto_riesgo", "cambio_refinanciado_3m", "crecimiento_cartera_3m",
                 "morosidad_vs_sistema"]
PISTAS = PISTAS_BASE + PISTAS_NUEVAS


def numero_mes(periodo):
    anio, mes = map(int, periodo.split("-"))
    return anio * 12 + mes - 1


def periodo(numero):
    return f"{numero // 12}-{numero % 12 + 1:02d}"


CORTE = numero_mes("2024-10")  # la SBS cambió cómo clasifica los créditos a empresas


def cargar():
    """Lee de la bodega DuckDB las carteras, la morosidad del sistema y la economía."""
    with duckdb.connect(str(BODEGA), read_only=True) as con:
        filas = con.execute("""
            select banco, segmento, periodo, vigente_miles_soles, refinanciado_miles_soles,
                   atrasado_miles_soles, saldo_miles_soles
            from fct_cartera_segmento
            where segmento <> 'empresas sin desglose'
        """).fetchall()
        eco = con.execute("select * from fct_economia").df()

    carteras = {}
    for banco, grupo, mes, vigente, refinanciado, atrasado, saldo in filas:
        carteras[banco, grupo, numero_mes(mes)] = {
            "vigente": vigente, "refinanciado": refinanciado, "atrasado": atrasado, "saldo": saldo}

    totales = defaultdict(lambda: [0.0, 0.0])  # (grupo, mes) -> [atrasado, saldo]
    for (_, grupo, t), cartera in carteras.items():
        totales[grupo, t][0] += cartera["atrasado"]
        totales[grupo, t][1] += cartera["saldo"]
    sistema = {k: 100 * a / s for k, (a, s) in totales.items() if s}

    economia = {numero_mes(f.pop("periodo")): {k: v for k, v in f.items() if pd.notna(v)}
                for f in eco.to_dict("records")}
    return carteras, sistema, economia


def morosidad(cartera):
    if cartera is None or not cartera["saldo"]:
        return None
    return 100 * cartera.get("atrasado", 0) / cartera["saldo"]


def cruza_corte(grupo, desde, hasta):
    return grupo in EMPRESAS and desde < CORTE <= hasta


def se_deteriora(antes, despues):
    return despues - antes >= SUBE_PUNTOS and despues >= antes * (1 + SUBE_RELATIVO)


def volatilidad(carteras, banco, grupo, t):
    """Desviación de los cambios mes a mes de la morosidad en los últimos 12 meses."""
    cambios = []
    for k in range(t - 11, t + 1):
        antes = morosidad(carteras.get((banco, grupo, k - 1)))
        ahora = morosidad(carteras.get((banco, grupo, k)))
        if antes is not None and ahora is not None and not cruza_corte(grupo, k - 1, k):
            cambios.append(ahora - antes)
    return statistics.pstdev(cambios) if len(cambios) >= 6 else None


def pistas(carteras, sistema, economia, banco, grupo, t):
    """Lo que se sabía del mes t cuando la SBS lo publicó. Nunca mira después de t."""
    actual = carteras.get((banco, grupo, t))
    hoy = morosidad(actual)
    antes = morosidad(carteras.get((banco, grupo, t - 3)))
    if hoy is None or antes is None or actual["saldo"] < SALDO_MINIMO:
        return None
    if cruza_corte(grupo, t - 3, t):
        return None

    # Comparaciones a un año: solo si la cartera ya tenía un tamaño razonable
    # (evita "crecimientos" de miles por ciento en bancos que recién empezaban)
    hace_un_anio = carteras.get((banco, grupo, t - 12))
    crecimiento = cambio_12m = None
    if (hace_un_anio and hace_un_anio["saldo"] >= SALDO_MINIMO
            and not cruza_corte(grupo, t - 12, t)):
        crecimiento = 100 * (actual["saldo"] / hace_un_anio["saldo"] - 1)
        cambio_12m = hoy - morosidad(hace_un_anio)

    sistema_hoy, sistema_antes = sistema.get((grupo, t)), sistema.get((grupo, t - 3))
    hace_tres = carteras[banco, grupo, t - 3]
    refinanciado_hoy = 100 * actual.get("refinanciado", 0) / actual["saldo"]
    refinanciado_antes = 100 * hace_tres.get("refinanciado", 0) / hace_tres["saldo"]
    cambio_6m = None
    seis = morosidad(carteras.get((banco, grupo, t - 6)))
    if seis is not None and not cruza_corte(grupo, t - 6, t):
        cambio_6m = hoy - seis

    # Cuánto tendría que subir para contar como deterioro, frente a lo que suele moverse
    subida = max(SUBE_PUNTOS, SUBE_RELATIVO * hoy)
    vol = volatilidad(carteras, banco, grupo, t)
    exigencia = math.log10(subida / (vol * math.sqrt(HORIZONTE) + 0.01)) if vol is not None else None
    eco = economia[t]
    return {
        "morosidad_hoy": hoy,
        "cambio_3m": hoy - antes,
        "magnitud_cambio_3m": abs(hoy - antes),
        "cambio_12m": cambio_12m,
        "crecimiento_cartera_12m": crecimiento,
        "pct_refinanciado": 100 * actual.get("refinanciado", 0) / actual["saldo"],
        "log_saldo": math.log10(actual["saldo"] * 1000),  # tamaño de la cartera en soles
        # cómo se movió el mismo grupo en todos los bancos juntos
        "cambio_sistema_3m": (sistema_hoy - sistema_antes
                              if sistema_antes is not None else None),
        "tasa_referencia": eco["tasa_referencia"],
        "inflacion_12m": eco["inflacion_12m"],
        # el PBI del mes t aún no se publica cuando sale la SBS: se usa el anterior
        "pbi_var_12m": economia[t - 1]["pbi_var_12m"],
        "tipo_cambio_var_12m": 100 * (eco["tipo_cambio"] / economia[t - 12]["tipo_cambio"] - 1),
        "volatilidad_12m": vol,
        "subida_necesaria": subida,
        "exigencia_relativa": exigencia,
        "cambio_6m": cambio_6m,
        "pct_alto_riesgo": hoy + refinanciado_hoy,  # atrasados + refinanciados
        "cambio_refinanciado_3m": refinanciado_hoy - refinanciado_antes,
        "crecimiento_cartera_3m": 100 * (actual["saldo"] / hace_tres["saldo"] - 1),
        "morosidad_vs_sistema": hoy - sistema_hoy,
    }


def conjunto(t):
    anio = t // 12
    return "entrenamiento" if anio <= 2019 else "pandemia" if anio == 2020 else "prueba"


def comprobar_sin_futuro(filas, carteras, sistema, economia):
    """Borra todo lo posterior a la fecha de cada fila: las pistas no deben cambiar."""
    muestra = random.Random(0).sample(filas, 300)
    for f in muestra:
        t = numero_mes(f["mes"])
        pasado = {k: v for k, v in carteras.items() if k[2] <= t}
        sis = {k: v for k, v in sistema.items() if k[1] <= t}
        eco = {m: v for m, v in economia.items() if m <= t}
        nuevas = pistas(pasado, sis, eco, f["banco"], f["grupo"], t)
        assert all(nuevas[p] == f[p] for p in PISTAS), f"usa datos del futuro: {f}"
    return len(muestra)


def escribir(nombre, filas):
    with (SALIDA / nombre).open("w", newline="", encoding="utf-8-sig") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=filas[0].keys())
        escritor.writeheader()
        for f in filas:
            escritor.writerow({k: "" if v is None else round(v, 4) if isinstance(v, float) else v
                               for k, v in f.items()})
    print(f"{nombre}: {len(filas):,} filas")


def main():
    carteras, sistema, economia = cargar()
    ultimo = max(t for _, _, t in carteras)
    filas, actuales = [], []
    for banco, grupo, t in sorted(carteras, key=lambda k: (k[2], k[0], k[1])):
        datos = pistas(carteras, sistema, economia, banco, grupo, t)
        if datos is None:
            continue
        quien = {"banco": banco, "grupo": grupo, "mes": periodo(t)}
        if t == ultimo:
            actuales.append({**quien, "conjunto": "actual", **datos})
        despues = morosidad(carteras.get((banco, grupo, t + HORIZONTE)))
        if despues is None or cruza_corte(grupo, t, t + HORIZONTE):
            continue  # todavía no hay respuesta, o no es comparable
        filas.append({**quien, "conjunto": conjunto(t), **datos,
                      "morosidad_en_3m": despues,
                      "deterioro": int(se_deteriora(datos["morosidad_hoy"], despues))})

    assert len(filas) == len({(f["banco"], f["grupo"], f["mes"]) for f in filas})
    print(f"Comprobación sin futuro: {comprobar_sin_futuro(filas, carteras, sistema, economia)}"
          " filas bien")

    SALIDA.mkdir(parents=True, exist_ok=True)
    escribir("entrenamiento.csv", filas)
    escribir("actual.csv", actuales)

    for nombre in ("entrenamiento", "pandemia", "prueba"):
        grupo = [f for f in filas if f["conjunto"] == nombre]
        reales = sum(f["deterioro"] for f in grupo)
        # regla simple: "si ya se deterioró en los últimos 3 meses, volverá a pasar"
        avisos = [f for f in grupo
                  if se_deteriora(f["morosidad_hoy"] - f["cambio_3m"], f["morosidad_hoy"])]
        aciertos = sum(f["deterioro"] for f in avisos)
        print(f"  {nombre:<13} {grupo[0]['mes']} a {grupo[-1]['mes']} | {len(grupo):>5,} filas | "
              f"{reales:>3} deterioros ({100 * reales / len(grupo):.1f}%) | regla simple: "
              f"precisión {100 * aciertos / len(avisos):.0f}%, "
              f"cobertura {100 * aciertos / reales:.0f}%")
    vacias = {p: sum(f[p] is None for f in filas) for p in PISTAS}
    print("Celdas vacías:", {p: n for p, n in vacias.items() if n})
    print("Crecimiento 12m, mínimo y máximo:",
          [round(g(f["crecimiento_cartera_12m"] for f in filas
                   if f["crecimiento_cartera_12m"] is not None), 1) for g in (min, max)])


if __name__ == "__main__":
    main()
