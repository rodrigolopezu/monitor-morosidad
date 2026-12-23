"""Lee un Excel de la SBS, sea del formato antiguo o del nuevo, como listas de filas."""
from pathlib import Path

import openpyxl
import xlrd


def leer_hojas(ruta: Path):
    """Devuelve [(nombre de hoja, filas)]; cada fila es una lista de celdas."""
    # La extensión engaña (hay .xlsx llamados .XLS): se mira el contenido
    with ruta.open("rb") as archivo:
        es_nuevo = archivo.read(2) == b"PK"
    if es_nuevo:
        with ruta.open("rb") as archivo:  # openpyxl rechaza la ruta por su extensión
            libro = openpyxl.load_workbook(archivo, data_only=True)
            return [(h.title, [list(f) for f in h.iter_rows(values_only=True)])
                    for h in libro.worksheets]
    libro = xlrd.open_workbook(ruta)
    return [(h.name, [h.row_values(i) for i in range(h.nrows)]) for h in libro.sheets()]
