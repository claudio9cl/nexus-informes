"""
Generación del Excel de salida.

Objetivo comercial: que al abrirlo el cliente vea de inmediato que esto no lo
hizo él a mano. Portada con KPIs, datos limpios en tabla con filtros,
resúmenes por categoría y una bitácora de lo corregido.

Los totales se escriben como FÓRMULAS, no como valores calculados en Python:
el archivo debe recalcularse solo cuando el cliente edite un dato.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from .config import InformeConfig
from .pipeline import Resultado

FUENTE = "Arial"


def _c(hex_color: str) -> str:
    return hex_color.replace("#", "").upper()


def _estilo_titulo(ws, celda, texto, cfg, tam=16):
    ws[celda] = texto
    ws[celda].font = Font(name=FUENTE, size=tam, bold=True, color=_c(cfg.color_primario))


def _borde_fino():
    lado = Side(style="thin", color="D9D9D9")
    return Border(left=lado, right=lado, top=lado, bottom=lado)


def _ancho_automatico(ws, df: pd.DataFrame, fila_encabezado: int, minimo=10, maximo=42):
    for i, col in enumerate(df.columns, start=1):
        muestra = df[col].astype(str).head(200)
        ancho = max(len(str(col)) + 4, (muestra.str.len().max() if len(muestra) else 0) + 3)
        ws.column_dimensions[get_column_letter(i)].width = max(minimo, min(maximo, int(ancho)))
    ws.freeze_panes = ws.cell(row=fila_encabezado + 1, column=1)


def _escribir_tabla(ws, df: pd.DataFrame, cfg: InformeConfig, fila_inicio: int,
                    formatos: dict[str, str] | None = None, nombre_tabla: str = "Tabla1"):
    formatos = formatos or {}
    encabezado_fill = PatternFill("solid", fgColor=_c(cfg.color_primario))
    borde = _borde_fino()

    for j, col in enumerate(df.columns, start=1):
        celda = ws.cell(row=fila_inicio, column=j, value=str(col))
        celda.font = Font(name=FUENTE, size=10, bold=True, color="FFFFFF")
        celda.fill = encabezado_fill
        celda.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        celda.border = borde

    for i, (_, fila) in enumerate(df.iterrows(), start=fila_inicio + 1):
        for j, col in enumerate(df.columns, start=1):
            valor = fila[col]
            if pd.isna(valor):
                valor = None
            elif isinstance(valor, pd.Timestamp):
                valor = valor.to_pydatetime()
            celda = ws.cell(row=i, column=j, value=valor)
            celda.font = Font(name=FUENTE, size=10)
            celda.border = borde
            if col in formatos:
                celda.number_format = formatos[col]
            if i % 2 == 0:
                celda.fill = PatternFill("solid", fgColor="F5F7FA")

    fila_fin = fila_inicio + len(df)
    if len(df) > 0:
        ref = f"A{fila_inicio}:{get_column_letter(len(df.columns))}{fila_fin}"
        tabla = Table(displayName=nombre_tabla, ref=ref)
        tabla.tableStyleInfo = TableStyleInfo(
            name="TableStyleLight1", showRowStripes=False, showColumnStripes=False
        )
        try:
            ws.add_table(tabla)
        except ValueError:
            pass  # nombre duplicado: no es crítico para el entregable
    return fila_fin


def generar(cfg: InformeConfig, res: Resultado, destino: Path) -> Path:
    wb = Workbook()

    # ---------------- Hoja 1: Resumen ----------------
    ws = wb.active
    ws.title = "Resumen"
    ws.sheet_view.showGridLines = False

    _estilo_titulo(ws, "B2", cfg.titulo, cfg, tam=18)
    ws["B3"] = cfg.subtitulo or cfg.cliente
    ws["B3"].font = Font(name=FUENTE, size=11, color="595959")
    ws["B4"] = f"Generado automáticamente el {res.ejecutado_en}"
    ws["B4"].font = Font(name=FUENTE, size=9, italic=True, color="808080")

    fila = 6
    ws[f"B{fila}"] = "INDICADORES"
    ws[f"B{fila}"].font = Font(name=FUENTE, size=11, bold=True, color=_c(cfg.color_secundario))
    fila += 1

    for k in res.kpis:
        etiqueta = ws.cell(row=fila, column=2, value=k["nombre"])
        etiqueta.font = Font(name=FUENTE, size=10, color="404040")
        etiqueta.fill = PatternFill("solid", fgColor="F2F5F9")
        etiqueta.border = _borde_fino()

        valor = ws.cell(row=fila, column=3, value=k["valor"])
        valor.font = Font(name=FUENTE, size=12, bold=True, color=_c(cfg.color_primario))
        valor.number_format = k["formato"]
        valor.alignment = Alignment(horizontal="right")
        valor.fill = PatternFill("solid", fgColor="F2F5F9")
        valor.border = _borde_fino()
        fila += 1

    fila += 1
    ws.cell(row=fila, column=2, value="PROCESO").font = Font(
        name=FUENTE, size=11, bold=True, color=_c(cfg.color_secundario))
    fila += 1
    for etiqueta, valor in (
        ("Filas recibidas", res.filas_entrada),
        ("Filas válidas procesadas", res.filas_salida),
        ("Filas descartadas o corregidas", res.filas_corregidas),
    ):
        ws.cell(row=fila, column=2, value=etiqueta).font = Font(name=FUENTE, size=10, color="404040")
        c = ws.cell(row=fila, column=3, value=valor)
        c.font = Font(name=FUENTE, size=10, bold=True)
        c.number_format = "#,##0"
        c.alignment = Alignment(horizontal="right")
        fila += 1

    ws.column_dimensions["A"].width = 3
    ws.column_dimensions["B"].width = 38
    ws.column_dimensions["C"].width = 22

    # ---------------- Hoja 2: Datos limpios ----------------
    ws_datos = wb.create_sheet("Datos")
    ws_datos.sheet_view.showGridLines = False
    _estilo_titulo(ws_datos, "A1", "Datos procesados y normalizados", cfg, tam=13)

    formatos = {c.destino: c.formato for c in cfg.columnas if c.formato}
    for c in cfg.columnas:
        if c.tipo == "fecha" and c.destino not in formatos:
            formatos[c.destino] = "DD-MM-YYYY"
    for calc in cfg.columnas_calculadas:
        if calc.get("formato"):
            formatos[calc["nombre"]] = calc["formato"]

    fila_encabezado = 3
    fila_fin = _escribir_tabla(ws_datos, res.datos, cfg, fila_encabezado,
                               formatos, nombre_tabla="TablaDatos")
    _ancho_automatico(ws_datos, res.datos, fila_encabezado)

    # Fila de totales — con FÓRMULAS reales, no valores precalculados
    if len(res.datos) > 0:
        fila_total = fila_fin + 1
        ws_datos.cell(row=fila_total, column=1, value="TOTAL").font = Font(
            name=FUENTE, size=10, bold=True, color=_c(cfg.color_primario))
        for j, col in enumerate(res.datos.columns, start=1):
            if pd.api.types.is_numeric_dtype(res.datos[col]):
                letra = get_column_letter(j)
                celda = ws_datos.cell(
                    row=fila_total, column=j,
                    value=f"=SUM({letra}{fila_encabezado + 1}:{letra}{fila_fin})",
                )
                celda.font = Font(name=FUENTE, size=10, bold=True, color=_c(cfg.color_primario))
                celda.number_format = formatos.get(col, "#,##0")
                celda.border = Border(top=Side(style="double", color=_c(cfg.color_primario)))

    # ---------------- Hojas de agrupación ----------------
    for idx, (nombre, tabla) in enumerate(res.agrupaciones.items(), start=1):
        hoja = wb.create_sheet(nombre[:31])
        hoja.sheet_view.showGridLines = False
        _estilo_titulo(hoja, "A1", nombre, cfg, tam=13)

        formatos_g = {c: "#,##0" for c in tabla.columns
                      if pd.api.types.is_numeric_dtype(tabla[c])}
        fin = _escribir_tabla(hoja, tabla, cfg, 3, formatos_g, nombre_tabla=f"TablaG{idx}")
        _ancho_automatico(hoja, tabla, 3)

        if len(tabla) > 0:
            fila_total = fin + 1
            hoja.cell(row=fila_total, column=1, value="TOTAL").font = Font(
                name=FUENTE, size=10, bold=True, color=_c(cfg.color_primario))
            for j, col in enumerate(tabla.columns, start=1):
                if pd.api.types.is_numeric_dtype(tabla[col]):
                    letra = get_column_letter(j)
                    celda = hoja.cell(row=fila_total, column=j,
                                      value=f"=SUM({letra}4:{letra}{fin})")
                    celda.font = Font(name=FUENTE, size=10, bold=True,
                                      color=_c(cfg.color_primario))
                    celda.number_format = "#,##0"
                    celda.border = Border(top=Side(style="double", color=_c(cfg.color_primario)))

    # ---------------- Hoja: Bitácora ----------------
    ws_log = wb.create_sheet("Bitacora")
    ws_log.sheet_view.showGridLines = False
    _estilo_titulo(ws_log, "A1", "Bitácora del proceso", cfg, tam=13)
    ws_log["A2"] = "Registro de todo lo que el proceso detectó y corrigió en los datos originales."
    ws_log["A2"].font = Font(name=FUENTE, size=9, italic=True, color="808080")

    for i, linea in enumerate(res.bitacora, start=4):
        ws_log.cell(row=i, column=1, value=f"{i - 3}.").font = Font(name=FUENTE, size=10, color="808080")
        c = ws_log.cell(row=i, column=2, value=linea)
        c.font = Font(name=FUENTE, size=10)
        c.alignment = Alignment(wrap_text=True, vertical="top")

    ws_log.column_dimensions["A"].width = 5
    ws_log.column_dimensions["B"].width = 110

    destino.parent.mkdir(parents=True, exist_ok=True)
    wb.save(destino)
    return destino
