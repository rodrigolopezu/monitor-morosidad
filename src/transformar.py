"""Construye la bodega DuckDB con dbt: modelos y pruebas de calidad.

    .venv/bin/python src/transformar.py           # datos de la SBS y el BCRP
    .venv/bin/python src/transformar.py modelo    # resultados del modelo (tras entrenar)

Escribe data/bodega.duckdb. Si alguna prueba falla, termina con error.
"""
import os
import subprocess
import sys
from pathlib import Path

PROYECTO = Path(__file__).resolve().parent.parent / "transform"
ETAPAS = {"datos": ["--exclude", "tag:modelo"], "modelo": ["--select", "tag:modelo"]}


def construir(etapa="datos"):
    dbt = Path(sys.executable).parent / "dbt"
    entorno = {**os.environ, "DBT_SEND_ANONYMOUS_USAGE_STATS": "False"}
    resultado = subprocess.run([str(dbt), "build", "--profiles-dir", ".", *ETAPAS[etapa]],
                               cwd=PROYECTO, env=entorno)
    if resultado.returncode:
        raise SystemExit(f"dbt falló en la etapa '{etapa}'")


if __name__ == "__main__":
    construir(sys.argv[1] if len(sys.argv) > 1 else "datos")
