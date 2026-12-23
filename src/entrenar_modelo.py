"""Entrena los modelos de alerta temprana y los compara con la regla simple.

    .venv/bin/python src/entrenar_modelo.py

1. Validación año por año (2014 a 2019): cada año se predice con un modelo
   entrenado solo con datos anteriores. Con eso se elige la configuración.
2. Prueba: la configuración elegida se entrena con 2008-2019 y se mide una vez
   en 2021-2026. 2020 (pandemia) se mide aparte.
3. Producción: se entrena con todo lo conocido (sin 2020) y se ordena el último mes.

Escribe en data/modelo: validacion.csv, predicciones_prueba.csv,
alertas_actuales.csv y metricas.json.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from armar_entrenamiento import PISTAS, PISTAS_BASE

RAIZ = Path(__file__).resolve().parent.parent
MODELO = RAIZ / "data" / "modelo"
CATEGORICAS = ["grupo"]
ANIOS_VALIDACION = range(2014, 2020)
REMUESTREOS = 2000
CARTERA_GRANDE = 9  # log10 del saldo en soles: S/ 1,000 millones


def preparar(pistas, imputar, escalar):
    numericas = [SimpleImputer(strategy="median", add_indicator=True)] if imputar else []
    numericas += [StandardScaler()] if escalar else []
    return ColumnTransformer([
        ("num", make_pipeline(*numericas) if numericas else "passthrough", pistas),
        ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CATEGORICAS),
    ])


def logistica(pistas):
    return make_pipeline(preparar(pistas, imputar=True, escalar=True),
                         LogisticRegression(class_weight="balanced", C=0.3, max_iter=5000))


def bosque(pistas, hojas=20):
    return make_pipeline(
        preparar(pistas, imputar=True, escalar=False),
        RandomForestClassifier(n_estimators=500, min_samples_leaf=hojas, max_features=0.5,
                               class_weight="balanced_subsample", random_state=0, n_jobs=-1))


def boosting(pistas, profundidad=3, ritmo=0.05, rondas=300):
    return make_pipeline(
        preparar(pistas, imputar=False, escalar=False),  # maneja celdas vacías por sí solo
        HistGradientBoostingClassifier(max_depth=profundidad, learning_rate=ritmo,
                                       max_iter=rondas, min_samples_leaf=40,
                                       l2_regularization=1.0, class_weight="balanced",
                                       random_state=0))


# nombre -> (pistas, cómo construir el modelo)
CONFIGURACIONES = {
    "logística, pistas base": (PISTAS_BASE, logistica),
    "random forest, pistas base": (PISTAS_BASE, bosque),
    "gradient boosting, pistas base": (PISTAS_BASE, boosting),
    "logística, todas las pistas": (PISTAS, logistica),
    "random forest, todas las pistas": (PISTAS, bosque),
    "random forest de hojas grandes, todas": (PISTAS, lambda p: bosque(p, hojas=50)),
    "gradient boosting, todas las pistas": (PISTAS, boosting),
    "gradient boosting suave, todas": (PISTAS, lambda p: boosting(p, 2, 0.03, 400)),
}
COMBINACION = "combinación logística + random forest, todas"  # promedio de rankings
REFERENCIA = "random forest, pistas base"  # el modelo de la primera versión


def regla_simple(df):
    """Alerta si en los últimos 3 meses ya se cumplió la definición de deterioro."""
    antes = df["morosidad_hoy"] - df["cambio_3m"]
    return ((df["cambio_3m"] >= 0.5) & (df["morosidad_hoy"] >= antes * 1.2)).to_numpy()


def mejores(puntaje, n):
    """Marca las n filas con mayor puntaje."""
    marca = np.zeros(len(puntaje), dtype=bool)
    marca[np.argsort(-puntaje, kind="stable")[:n]] = True
    return marca


def ranking(prob):
    """Convierte probabilidades en posiciones de 0 a 1, para poder promediar modelos."""
    return pd.Series(prob).rank(pct=True).to_numpy()


def predecir_todas(train, evalua):
    """Probabilidad de cada configuración, más la combinación."""
    salida = {}
    for nombre, (pistas, construir) in CONFIGURACIONES.items():
        modelo = construir(pistas).fit(train[pistas + CATEGORICAS], train["deterioro"])
        salida[nombre] = modelo.predict_proba(evalua[pistas + CATEGORICAS])[:, 1]
    salida[COMBINACION] = (ranking(salida["logística, todas las pistas"])
                           + ranking(salida["random forest, todas las pistas"])) / 2
    return salida


def resumen(y, alerta):
    aciertos = int((y & alerta).sum())
    return {"alertas": int(alerta.sum()), "aciertos": aciertos,
            "precision": aciertos / max(alerta.sum(), 1), "cobertura": aciertos / max(y.sum(), 1)}


def medir(evalua, puntajes):
    """Cada método con el mismo número de alertas que la regla simple."""
    y = evalua["deterioro"].to_numpy().astype(bool)
    base = regla_simple(evalua)
    filas = {"regla simple": {**resumen(y, base), "ap": None}}
    for nombre, p in puntajes.items():
        filas[nombre] = {**resumen(y, mejores(p, int(base.sum()))),
                         "ap": average_precision_score(y, p)}
    return filas


def imprimir(titulo, filas, extra=None):
    print(f"\n{titulo}")
    print(f"  {'método':<46} {'precisión':>9} {'cobertura':>9} {'AP':>6}" + (f" {extra[0]:>9}" if extra else ""))
    for nombre, r in filas.items():
        ap = f"{r['ap']:.3f}" if r["ap"] is not None else "  -"
        fin = f" {extra[1][nombre]:>9.3f}" if extra and nombre in extra[1] else ""
        print(f"  {nombre:<46} {100 * r['precision']:>8.0f}% {100 * r['cobertura']:>8.0f}% {ap:>6}{fin}")


def validar(train):
    """Año por año: entrena con lo anterior (con 3 meses de margen) y predice ese año."""
    partes = []
    for anio in ANIOS_VALIDACION:
        anterior = train[train["mes"] <= f"{anio - 1}-09"]
        del_anio = train[train["mes"].str.startswith(str(anio))].reset_index(drop=True)
        puntajes = predecir_todas(anterior, del_anio)
        parte = del_anio[["banco", "grupo", "mes", "deterioro", "morosidad_hoy", "cambio_3m"]].copy()
        parte["anio"] = anio
        # dentro de cada año: alertas = las mismas que lanza la regla simple
        n = int(regla_simple(del_anio).sum())
        for nombre, p in puntajes.items():
            parte[f"alerta::{nombre}"] = mejores(p, n)
            parte[f"puntaje::{nombre}"] = p
        partes.append(parte)
    return pd.concat(partes, ignore_index=True)


def resumen_validacion(val):
    y = val["deterioro"].to_numpy().astype(bool)
    filas = {"regla simple": {**resumen(y, regla_simple(val)), "ap": None}}
    ap_por_anio = {}
    for nombre in [*CONFIGURACIONES, COMBINACION]:
        filas[nombre] = {**resumen(y, val[f"alerta::{nombre}"].to_numpy()), "ap": None}
        ap_por_anio[nombre] = float(np.mean([
            average_precision_score(g["deterioro"], g[f"puntaje::{nombre}"])
            for _, g in val.groupby("anio")]))
        filas[nombre]["ap"] = ap_por_anio[nombre]
    return filas, ap_por_anio


def intervalo(meses, y, base, modelo):
    """Remuestrea meses completos para ver cuán estable es la ventaja del modelo."""
    azar = np.random.default_rng(0)
    unicos = np.unique(meses)
    indices = {m: np.flatnonzero(meses == m) for m in unicos}
    diferencias = []
    for _ in range(REMUESTREOS):
        idx = np.concatenate([indices[m] for m in azar.choice(unicos, len(unicos))])
        p_modelo = (y[idx] & modelo[idx]).sum() / max(modelo[idx].sum(), 1)
        p_base = (y[idx] & base[idx]).sum() / max(base[idx].sum(), 1)
        diferencias.append(p_modelo - p_base)
    diferencias = np.array(diferencias)
    return [float(x) for x in np.percentile(diferencias, [5, 95])], float((diferencias > 0).mean())


def por_tamanio(evalua, alertas):
    """Precisión y cobertura separando carteras pequeñas y grandes."""
    salida = {}
    for etiqueta, mascara in (("pequeñas", evalua["log_saldo"] < CARTERA_GRANDE),
                              ("grandes", evalua["log_saldo"] >= CARTERA_GRANDE)):
        y = evalua.loc[mascara, "deterioro"].to_numpy().astype(bool)
        salida[etiqueta] = {nombre: resumen(y, a[mascara.to_numpy()])
                            for nombre, a in alertas.items()}
    return salida


def main():
    tabla = pd.read_csv(MODELO / "entrenamiento.csv", encoding="utf-8-sig")
    actual = pd.read_csv(MODELO / "actual.csv", encoding="utf-8-sig")
    train = tabla[tabla["conjunto"] == "entrenamiento"].reset_index(drop=True)
    prueba = tabla[tabla["conjunto"] == "prueba"].reset_index(drop=True)
    pandemia = tabla[tabla["conjunto"] == "pandemia"].reset_index(drop=True)

    # 1. Elegir con la validación, sin mirar la prueba
    val = validar(train)
    val.to_csv(MODELO / "validacion.csv", index=False, encoding="utf-8-sig")
    en_validacion, ap_validacion = resumen_validacion(val)
    imprimir(f"Validación año por año {ANIOS_VALIDACION[0]}-{ANIOS_VALIDACION[-1]} "
             f"({len(val):,} filas, {val['deterioro'].sum()} deterioros); AP = promedio por año",
             en_validacion)
    elegido = max(ap_validacion, key=ap_validacion.get)
    print(f"\nElegido en validación: {elegido}")

    # 2. Medir una vez en la prueba y en la pandemia
    puntajes = predecir_todas(train, prueba)
    en_prueba = medir(prueba, puntajes)
    imprimir(f"Prueba 2021-2026 ({len(prueba):,} filas, {prueba['deterioro'].sum()} deterioros)",
             en_prueba)
    en_pandemia = medir(pandemia, predecir_todas(train, pandemia))
    imprimir(f"Pandemia 2020, aparte ({len(pandemia)} filas)", en_pandemia)

    y = prueba["deterioro"].to_numpy().astype(bool)
    base = regla_simple(prueba)
    n = int(base.sum())
    alertas = {"regla simple": base, "primera versión": mejores(puntajes[REFERENCIA], n),
               "elegido": mejores(puntajes[elegido], n)}
    ventaja, positiva = intervalo(prueba["mes"].to_numpy(), y, base, alertas["elegido"])
    ganancia = en_prueba[elegido]["precision"] - en_prueba["regla simple"]["precision"]
    print(f"\nVentaja en precisión del elegido sobre la regla simple: {100 * ganancia:+.0f} puntos "
          f"(90% de los remuestreos entre {100 * ventaja[0]:+.0f} y {100 * ventaja[1]:+.0f}; "
          f"positiva en {100 * positiva:.0f}%)")
    tamanios = por_tamanio(prueba, alertas)
    for etiqueta, metodos in tamanios.items():
        print(f"  carteras {etiqueta:<9}", " | ".join(
            f"{m}: {100 * r['precision']:.0f}%/{100 * r['cobertura']:.0f}%" for m, r in metodos.items()))

    # Qué pistas pesan en la regresión logística con todas las pistas
    pistas_log, _ = CONFIGURACIONES["logística, todas las pistas"]
    reg = logistica(pistas_log).fit(train[pistas_log + CATEGORICAS], train["deterioro"])
    pesos = pd.Series(reg[-1].coef_[0], index=reg[0].get_feature_names_out())
    pesos.index = [i.split("__")[-1] for i in pesos.index]
    pesos = pesos.sort_values(key=abs, ascending=False)
    print("\nPesos de la regresión logística, todas las pistas (los más grandes):")
    for nombre, peso in pesos.head(8).items():
        print(f"  {nombre:<34} {peso:+.2f}")

    salida = prueba[["banco", "grupo", "mes", "morosidad_hoy", "morosidad_en_3m",
                     "deterioro", "log_saldo"]].copy()
    salida["alerta_regla_simple"] = base.astype(int)
    salida["puntaje_modelo"] = np.round(puntajes[elegido], 4)
    salida["alerta_modelo"] = alertas["elegido"].astype(int)
    salida.to_csv(MODELO / "predicciones_prueba.csv", index=False, encoding="utf-8-sig")

    # 3. Producción: todo lo conocido salvo la pandemia, y ranking del último mes
    conocido = tabla[tabla["conjunto"] != "pandemia"].reset_index(drop=True)
    actual["puntaje"] = np.round(predecir_todas(conocido, actual)[elegido], 4)
    alertas_por_mes = round(n / prueba["mes"].nunique())
    actual = actual.sort_values("puntaje", ascending=False).reset_index(drop=True)
    actual["alerta"] = (actual.index < alertas_por_mes).astype(int)
    actual.to_csv(MODELO / "alertas_actuales.csv", index=False, encoding="utf-8-sig")
    print(f"\nAlertas de {actual['mes'].iloc[0]} ({alertas_por_mes} por mes, como la regla simple):")
    for _, f in actual.head(alertas_por_mes + 3).iterrows():
        marca = "ALERTA" if f["alerta"] else "      "
        print(f"  {marca} {f['banco']:<24} {f['grupo']:<22} mora {f['morosidad_hoy']:5.2f}% "
              f"cambio 3m {f['cambio_3m']:+.2f}  exigencia {f['exigencia_relativa']:+.2f}  "
              f"puntaje {f['puntaje']:.2f}")

    metricas = {"modelo_elegido": elegido, "validacion": en_validacion, "prueba": en_prueba,
                "pandemia": en_pandemia, "por_tamanio_prueba": tamanios,
                "alertas_por_mes": alertas_por_mes,
                "ventaja_precision_intervalo_90": ventaja, "remuestreos_con_ventaja": positiva,
                "pesos_logistica": pesos.to_dict()}
    (MODELO / "metricas.json").write_text(json.dumps(metricas, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
