"""Convierte los Excel de la SBS en tablas limpias y comprueba que cuadren.

    .venv/bin/python src/limpiar_sbs.py

Lee data/raw/sbs y escribe data/limpio/creditos.csv y morosidad.csv.
"""
import csv
import re
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from leer_excel import leer_hojas

RAIZ = Path(__file__).resolve().parent.parent
CRUDO = RAIZ / "data" / "raw" / "sbs"
LIMPIO = RAIZ / "data" / "limpio"

# encabezado en la SBS (en minúsculas) -> (tipo de crédito, segmento, familia)
TIPOS = {
    "comerciales": ("comercial", "empresas sin desglose", "empresas"),
    "a microempresas": ("microempresa (hasta 2010)", "empresas sin desglose", "empresas"),
    "actividades empresariales": ("empresarial", "empresas sin desglose", "empresas"),
    "corporativo": ("corporativo", "corporativo y grandes", "empresas"),
    "grandes empresas": ("gran empresa", "corporativo y grandes", "empresas"),
    "medianas empresas": ("mediana empresa", "mipyme", "empresas"),
    "pequeñas empresas": ("pequeña empresa", "mipyme", "empresas"),
    "microempresas": ("microempresa", "mipyme", "empresas"),
    "consumo": ("consumo", "consumo", "consumo"),
    "hipotecarios para vivienda": ("hipotecario", "hipotecario", "hipotecario"),
}
SITUACIONES = {"vig": "vigente", "ref": "refinanciado", "atr": "atrasado"}
# filas del reporte de porcentajes -> tipo de crédito
FILAS_PUBLICADAS = {
    "créditos corporativos": "corporativo",
    "créditos a grandes empresas": "gran empresa",
    "créditos a medianas empresas": "mediana empresa",
    "créditos pequeñas empresas": "pequeña empresa",
    "créditos a microempresas": "microempresa",
    "créditos de consumo": "consumo",
    "créditos hipotecarios para vivienda": "hipotecario",
    "total créditos directo": "total",
}
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "setiembre", "octubre", "noviembre", "diciembre"]
# Descuadres que la propia SBS explica en una nota al pie: se reportan, no se corrigen
CONOCIDOS = {"2024-04 Banco Pichincha:": "cifra de microempresa en dólares tomada de marzo"}


def texto(valor):
    return " ".join(str(valor).split()) if valor not in (None, "") else ""


def etiqueta(valor):
    """Texto sin asteriscos ni llamadas a notas, en minúsculas."""
    return re.sub(r"\*+|\b\d/", "", texto(valor)).strip().lower()


def nombre_banco(valor):
    nombre = re.sub(r"\*+|\b\d/", "", texto(valor))
    return re.sub(r"\(con ?sucursales en el exterior\)", "", nombre).strip()


def numero(valor):
    return float(valor) if isinstance(valor, (int, float)) else 0.0


def fecha_en_hoja(filas):
    for fila in filas[:5]:
        for celda in fila:
            if isinstance(celda, datetime):
                return celda.date()
            if isinstance(celda, float) and 39000 < celda < 60000:  # fecha de Excel
                return date(1899, 12, 30) + timedelta(days=int(celda))
            escrita = re.match(r"Al (\d+) de (\w+) de (\d{4})", texto(celda))
            if escrita:  # p. ej. "Al 31 de Marzo de 2013"
                dia, mes, anio = escrita.groups()
                return date(int(anio), MESES.index(mes.lower()) + 1, int(dia))
    return None


def cargar_catalogo():
    with (RAIZ / "config" / "bancos.csv").open(encoding="utf-8") as archivo:
        return {f["nombre_en_sbs"]: f["banco"] for f in csv.DictReader(archivo)}


def leer_montos(ruta, periodo, bancos, avisos):
    """Un archivo B-2334 -> {(banco, tipo): {situación: monto}} y los nombres originales."""
    filas = next(f for _, f in leer_hojas(ruta)
                 if any(texto(c).startswith("Vigentes") for x in f for c in x))
    fecha = fecha_en_hoja(filas)
    if fecha is None or f"{fecha:%Y-%m}" != periodo:
        avisos.append(f"{periodo}: la fecha dentro del archivo es {fecha}")

    g, col_banco = next((i, j) for i, f in enumerate(filas)
                        for j, c in enumerate(f) if texto(c) == "Empresas")
    s = next(i for i, f in enumerate(filas) if any(texto(c).startswith("Vigentes") for c in f))
    grupos = {j: etiqueta(c) for j, c in enumerate(filas[g]) if j > col_banco and texto(c)}
    col_total = next(j for j, n in grupos.items() if n.startswith("total"))

    columnas = {}  # columna -> (tipo, situación)
    for j, celda in enumerate(filas[s]):
        if not texto(celda):
            continue
        grupo = grupos[max(k for k in grupos if k <= j)]
        columnas[j] = (TIPOS[grupo][0], SITUACIONES[texto(celda)[:3].lower()])

    montos, originales, publicados_total = {}, {}, None
    for fila in filas[s + 1:]:
        original = texto(fila[col_banco])
        if not original:
            continue
        if original.upper().startswith("TOTAL BANCA"):
            publicados_total = fila
            break
        banco = bancos.get(nombre_banco(original))
        if banco is None:
            raise SystemExit(f"{periodo}: banco sin equivalencia: {original!r}. "
                             "Agrégalo en config/bancos.csv")
        originales[banco] = original
        for j, (tipo, situacion) in columnas.items():
            celda = montos.setdefault((banco, tipo), defaultdict(float))
            celda[situacion] += numero(fila[j])  # consumo revolvente + no revolvente
        suma = sum(numero(fila[j]) for j in columnas)
        if abs(suma - numero(fila[col_total])) > 2:
            avisos.append(f"{periodo} {banco}: las partes suman {suma:,.0f} "
                          f"y el total dice {numero(fila[col_total]):,.0f}")

    for j, (tipo, situacion) in columnas.items():
        suma = sum(numero(f[j]) for f in filas[s + 1:filas.index(publicados_total)]
                   if texto(f[col_banco]))
        if abs(suma - numero(publicados_total[j])) > 5:
            avisos.append(f"{periodo} {tipo}/{situacion}: los bancos suman {suma:,.0f} "
                          f"y el total publicado es {numero(publicados_total[j]):,.0f}")
    return montos, originales


def leer_porcentajes(ruta, bancos):
    """Un archivo B-2362 -> {(banco, tipo): morosidad publicada}."""
    for _, filas in leer_hojas(ruta):
        for i, fila in enumerate(filas):
            columna = next((j for j, c in enumerate(fila) if texto(c) == "Concepto"), None)
            if columna is None:
                continue
            cabecera = {j: bancos[nombre_banco(c)] for j, c in enumerate(fila)
                        if nombre_banco(c) in bancos}
            publicado = {}
            for datos in filas[i + 1:]:
                nombre = etiqueta(datos[columna])
                tipo = next((t for k, t in FILAS_PUBLICADAS.items() if nombre.startswith(k)), None)
                if tipo is None:
                    continue
                for j, banco in cabecera.items():
                    if isinstance(datos[j], (int, float)):
                        publicado.setdefault((banco, tipo), float(datos[j]))
            return publicado
    return {}  # formato anterior a 2010, sin columna "Concepto"


def main():
    bancos = cargar_catalogo()
    avisos, creditos, morosidad = [], [], []
    comparadas, distintas, sin_comparar, publicados = 0, [], [], []

    for ruta in sorted((CRUDO / "B-2334").glob("*.XLS")):
        periodo = ruta.name[:7]
        montos, originales = leer_montos(ruta, periodo, bancos, avisos)
        calculado = defaultdict(lambda: [0.0, 0.0])  # (banco, tipo) -> [atrasado, saldo]
        for (banco, tipo), partes in montos.items():
            segmento, familia = next(v[1:] for v in TIPOS.values() if v[0] == tipo)
            for situacion, monto in partes.items():
                creditos.append([periodo, banco, originales[banco], tipo, segmento,
                                 familia, situacion, round(monto, 3)])
            saldo = sum(partes.values())
            morosidad.append([periodo, banco, tipo, segmento, familia,
                              round(saldo, 3), round(partes["atrasado"], 3),
                              round(100 * partes["atrasado"] / saldo, 4) if saldo else ""])
            for clave in ((banco, tipo), (banco, "total")):
                calculado[clave][0] += partes["atrasado"]
                calculado[clave][1] += saldo

        par = CRUDO / "B-2362" / ruta.name.replace("B-2334", "B-2362")
        publicado = leer_porcentajes(par, bancos) if par.exists() else {}
        if not publicado:
            sin_comparar.append(periodo)
        publicados.extend([periodo, b, t, round(v, 4)] for (b, t), v in publicado.items())
        for clave, valor in publicado.items():
            atrasado, saldo = calculado.get(clave, (0, 0))
            if not saldo:
                continue
            comparadas += 1
            if abs(100 * atrasado / saldo - valor) > 0.01:
                distintas.append((periodo, *clave, round(valor, 2),
                                  round(100 * atrasado / saldo, 2)))

    LIMPIO.mkdir(parents=True, exist_ok=True)
    for nombre, cabecera, filas in (
        ("creditos.csv", ["periodo", "banco", "nombre_en_sbs", "tipo_credito", "segmento",
                          "familia", "situacion", "monto_miles_soles"], creditos),
        ("morosidad.csv", ["periodo", "banco", "tipo_credito", "segmento", "familia",
                           "saldo_miles_soles", "atrasado_miles_soles", "morosidad_pct"], morosidad),
        ("morosidad_publicada.csv", ["periodo", "banco", "tipo_credito", "morosidad_pct"],
         publicados),
    ):
        with (LIMPIO / nombre).open("w", newline="", encoding="utf-8-sig") as archivo:
            escritor = csv.writer(archivo)
            escritor.writerow(cabecera)
            escritor.writerows(filas)
        print(f"{nombre}: {len(filas):,} filas")

    repetidas = len(creditos) - len({(f[0], f[1], f[3], f[6]) for f in creditos})
    print(f"Meses: {len({f[0] for f in creditos})} | bancos: {len({f[1] for f in creditos})} "
          f"| filas repetidas: {repetidas}")
    print(f"Contra lo publicado: {comparadas:,} comparadas, {len(distintas)} no cuadran; "
          f"{len(sin_comparar)} meses sin comparar")
    print("  sin comparar:", sin_comparar[:3], "...", sin_comparar[-4:])
    for clave, motivo in CONOCIDOS.items():
        for linea in [a for a in avisos if a.startswith(clave)]:
            avisos.remove(linea)
            print(f"Descuadre conocido: {clave} {motivo}")
    print(f"Avisos de suma o fecha: {len(avisos)}")
    for linea in avisos[:12]:
        print("  ", linea)
    meses_malos = sorted({d[0] for d in distintas})
    print(f"Diferencias en {len(meses_malos)} meses:", meses_malos[:30])
    for d in distintas[:15]:
        print("  ", d)


if __name__ == "__main__":
    main()
