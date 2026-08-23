"""
Generación del PDF profesional.

Se construye como HTML y se convierte con wkhtmltopdf. Motivo: control total
del diseño con CSS, que es lo que hace que el entregable se vea comprado y no
improvisado. Si wkhtmltopdf no está disponible, se cae a un PDF de respaldo
con ReportLab para que el proceso nunca falle del todo.
"""
from __future__ import annotations

import base64
import io
import shutil
import subprocess
import tempfile
from pathlib import Path

import pandas as pd

from .config import InformeConfig
from .pipeline import Resultado

MAX_FILAS_PDF = 25   # el PDF es el resumen ejecutivo; el detalle completo va en el Excel


def _formatear(valor, formato: str) -> str:
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return "—"
    if isinstance(valor, (int, float)):
        if "$" in formato:
            return f"${valor:,.0f}".replace(",", ".")
        if "%" in formato:
            return f"{valor:.1%}".replace(".", ",")
        if valor == int(valor):
            return f"{int(valor):,}".replace(",", ".")
        return f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    if isinstance(valor, pd.Timestamp):
        return valor.strftime("%d-%m-%Y")
    return str(valor)


def _grafico_barras(tabla: pd.DataFrame, cfg: InformeConfig) -> str | None:
    """Devuelve un gráfico de barras horizontales como data URI, o None."""
    png = _grafico_png(tabla, cfg)
    if png is None:
        return None
    return "data:image/png;base64," + base64.b64encode(png).decode()


def _grafico_png(tabla: pd.DataFrame, cfg: InformeConfig) -> bytes | None:
    """El mismo gráfico en PNG crudo, para incrustarlo en el PDF de respaldo."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        return None

    numericas = [c for c in tabla.columns if pd.api.types.is_numeric_dtype(tabla[c])]
    if not numericas or tabla.empty:
        return None

    etiquetas_col, valores_col = tabla.columns[0], numericas[0]
    datos = tabla.head(8).iloc[::-1]

    fig, ax = plt.subplots(figsize=(7.2, max(2.0, 0.42 * len(datos))), dpi=200)
    ax.barh(
        datos[etiquetas_col].astype(str),
        datos[valores_col].astype(float),
        color=f"#{cfg.color_secundario.replace('#', '')}",
        height=0.62,
    )
    # Eje legible para un lector de negocio: nunca notación científica.
    maximo = float(datos[valores_col].max() or 0)
    if maximo >= 1_000_000:
        divisor, unidad = 1_000_000, "millones"
    elif maximo >= 1_000:
        divisor, unidad = 1_000, "miles"
    else:
        divisor, unidad = 1, ""

    ax.xaxis.set_major_formatter(
        matplotlib.ticker.FuncFormatter(
            lambda v, _: f"{v / divisor:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".")
        )
    )
    etiqueta_x = f"{valores_col} ({unidad})" if unidad else str(valores_col)
    ax.set_xlabel(etiqueta_x, fontsize=8, color="#555555")
    ax.tick_params(labelsize=8, colors="#333333")
    for lado in ("top", "right", "left"):
        ax.spines[lado].set_visible(False)
    ax.spines["bottom"].set_color("#DDDDDD")
    ax.grid(axis="x", color="#EEEEEE", linewidth=0.8)
    ax.set_axisbelow(True)
    fig.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight", transparent=False)
    plt.close(fig)
    return buf.getvalue()


def _tabla_html(df: pd.DataFrame, cfg: InformeConfig, formatos: dict[str, str]) -> str:
    encabezados = "".join(
        f'<th class="num">{c}</th>' if pd.api.types.is_numeric_dtype(df[c]) else f"<th>{c}</th>"
        for c in df.columns
    )
    filas = []
    for _, fila in df.iterrows():
        celdas = []
        for col in df.columns:
            valor = _formatear(fila[col], formatos.get(col, ""))
            clase = ' class="num"' if pd.api.types.is_numeric_dtype(df[col]) else ""
            celdas.append(f"<td{clase}>{valor}</td>")
        filas.append("<tr>" + "".join(celdas) + "</tr>")
    return f"<table><thead><tr>{encabezados}</tr></thead><tbody>{''.join(filas)}</tbody></table>"


def _html(cfg: InformeConfig, res: Resultado) -> str:
    primario = f"#{cfg.color_primario.replace('#', '')}"
    secundario = f"#{cfg.color_secundario.replace('#', '')}"

    kpis_html = "".join(
        f'<div class="kpi"><div class="kpi-v">{_formatear(k["valor"], k["formato"])}</div>'
        f'<div class="kpi-l">{k["nombre"]}</div></div>'
        for k in res.kpis
    )

    formatos = {c.destino: (c.formato or "") for c in cfg.columnas}
    for calc in cfg.columnas_calculadas:
        if calc.get("formato"):
            formatos[calc["nombre"]] = calc["formato"]

    secciones = []
    for nombre, tabla in res.agrupaciones.items():
        grafico = _grafico_barras(tabla, cfg)
        img = f'<img class="chart" src="{grafico}"/>' if grafico else ""
        secciones.append(
            f'<div class="seccion"><h2>{nombre}</h2>{img}'
            f'{_tabla_html(tabla, cfg, formatos)}</div>'
        )

    detalle = res.datos.head(MAX_FILAS_PDF)
    nota = ""
    if len(res.datos) > MAX_FILAS_PDF:
        total_filas = f"{len(res.datos):,}".replace(",", ".")
        nota = (f'<p class="nota">Se muestran las primeras {MAX_FILAS_PDF} de '
                f'{total_filas} filas. El detalle completo está en el archivo Excel adjunto.</p>')

    bitacora = "".join(f"<li>{linea}</li>" for linea in res.bitacora)
    n_entrada = f"{res.filas_entrada:,}".replace(",", ".")
    n_salida = f"{res.filas_salida:,}".replace(",", ".")

    return f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><style>
  @page {{ size: A4; margin: 15mm 14mm 18mm 14mm; }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: Arial, Helvetica, sans-serif; color: #222; font-size: 10pt; margin: 0; }}
  .cab {{ border-bottom: 3px solid {primario}; padding-bottom: 10px; margin-bottom: 18px; }}
  .cab h1 {{ margin: 0; font-size: 20pt; color: {primario}; letter-spacing: -0.3px; }}
  .cab .sub {{ color: #666; font-size: 10.5pt; margin-top: 3px; }}
  .cab .fecha {{ color: #999; font-size: 8.5pt; margin-top: 6px; }}
  .kpis {{ width: 100%; margin: 0 0 20px 0; }}
  .kpi {{ display: inline-block; width: 31%; margin: 0 1% 8px 0; padding: 11px 13px;
          background: #F4F7FB; border-left: 4px solid {secundario}; vertical-align: top; }}
  .kpi-v {{ font-size: 15pt; font-weight: bold; color: {primario}; line-height: 1.1; }}
  .kpi-l {{ font-size: 8pt; color: #666; margin-top: 4px; text-transform: uppercase;
            letter-spacing: 0.4px; }}
  h2 {{ font-size: 12pt; color: {primario}; margin: 20px 0 9px 0;
        border-bottom: 1px solid #E3E8EF; padding-bottom: 5px; }}
  table {{ width: 100%; border-collapse: collapse; margin-bottom: 12px; }}
  th {{ background: {primario}; color: #fff; font-size: 8.5pt; padding: 7px 8px;
        text-align: left; font-weight: bold; }}
  td {{ font-size: 8.5pt; padding: 5px 8px; border-bottom: 1px solid #ECEFF3; }}
  td.num, th.num {{ text-align: right; }}
  tbody tr:nth-child(even) td {{ background: #FAFBFD; }}
  .chart {{ width: 100%; margin: 6px 0 10px 0; }}
  .seccion {{ page-break-inside: avoid; }}
  .nota {{ font-size: 8pt; color: #888; font-style: italic; }}
  .bitacora {{ margin-top: 6px; padding-left: 16px; }}
  .bitacora li {{ font-size: 8.5pt; color: #444; margin-bottom: 3px; }}
  .pie {{ margin-top: 22px; padding-top: 9px; border-top: 1px solid #E3E8EF;
          font-size: 7.5pt; color: #999; }}
  .salto {{ page-break-before: always; }}
</style></head><body>

<div class="cab">
  <h1>{cfg.titulo}</h1>
  <div class="sub">{cfg.subtitulo or cfg.cliente}</div>
  <div class="fecha">Generado automáticamente el {res.ejecutado_en}</div>
</div>

<div class="kpis">{kpis_html}</div>

{''.join(secciones)}

<div class="seccion salto">
  <h2>Detalle</h2>
  {_tabla_html(detalle, cfg, formatos)}
  {nota}
</div>

<div class="seccion">
  <h2>Bitácora del proceso</h2>
  <p class="nota">Registro de lo que el proceso detectó y corrigió en los datos originales.</p>
  <ul class="bitacora">{bitacora}</ul>
</div>

<div class="pie">
  {cfg.pie_pagina or 'Informe generado automáticamente.'} &nbsp;·&nbsp;
  {n_entrada} filas recibidas &nbsp;·&nbsp; {n_salida} filas válidas
</div>

</body></html>"""


def _escapar(texto: str) -> str:
    return (str(texto).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def _tabla_reportlab(df: pd.DataFrame, formatos: dict[str, str], ancho: float,
                     primario, fuente: float = 8.0):
    """Construye una tabla ReportLab con el mismo criterio visual que el HTML."""
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import Paragraph, Table, TableStyle

    est_th = ParagraphStyle("th", fontName="Helvetica-Bold", fontSize=fuente - 0.5,
                            leading=fuente + 1.5, textColor=colors.white)
    est_td = ParagraphStyle("td", fontName="Helvetica", fontSize=fuente,
                            leading=fuente + 2, textColor=colors.HexColor("#222222"))
    est_td_num = ParagraphStyle("tdn", parent=est_td, alignment=2)
    est_th_num = ParagraphStyle("thn", parent=est_th, alignment=2)

    numericas = [pd.api.types.is_numeric_dtype(df[c]) for c in df.columns]

    textos = [[_formatear(fila[col], formatos.get(col, "")) for _, fila in df.iterrows()]
              for col in df.columns]

    encabezado = [Paragraph(_escapar(c), est_th_num if num else est_th)
                  for c, num in zip(df.columns, numericas)]
    filas = [encabezado]
    for i in range(len(df)):
        filas.append([
            Paragraph(_escapar(textos[j][i]), est_td_num if num else est_td)
            for j, num in enumerate(numericas)
        ])

    # Reparto de ancho según lo que realmente ocupa cada columna: un importe
    # partido en dos líneas ("$245. / 000") arruina la lectura del informe.
    pesos = []
    for col, num, valores in zip(df.columns, numericas, textos):
        largo = max([len(str(col))] + [len(v) for v in valores]) if valores else len(str(col))
        largo = min(largo, 26)
        pesos.append(max(largo, 4) * (1.0 if num else 0.85))
    total = sum(pesos) or 1.0
    anchos = [ancho * p / total for p in pesos]

    tabla = Table(filas, colWidths=anchos, repeatRows=1, hAlign="LEFT")
    estilo = [
        ("BACKGROUND", (0, 0), (-1, 0), primario),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("LINEBELOW", (0, 1), (-1, -1), 0.4, colors.HexColor("#ECEFF3")),
    ]
    for i in range(2, len(filas), 2):
        estilo.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor("#FAFBFD")))
    tabla.setStyle(TableStyle(estilo))
    return tabla


def _respaldo_reportlab(cfg: InformeConfig, res: Resultado, destino: Path) -> Path:
    """PDF completo con ReportLab, para cuando no hay conversor HTML disponible.

    Mantiene el mismo contenido que la versión HTML: portada, KPIs, cada
    agrupación con su gráfico y su tabla, el detalle y la bitácora.
    """
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (BaseDocTemplate, Frame, HRFlowable, Image,
                                    KeepTogether, NextPageTemplate, PageBreak,
                                    PageTemplate, Paragraph, Spacer, Table,
                                    TableStyle)

    primario = colors.HexColor("#" + cfg.color_primario.replace("#", ""))
    secundario = colors.HexColor("#" + cfg.color_secundario.replace("#", ""))

    margen_l = margen_r = 14 * mm
    ancho = A4[0] - margen_l - margen_r

    est_titulo = ParagraphStyle("titulo", fontName="Helvetica-Bold", fontSize=20,
                                leading=23, textColor=primario)
    est_sub = ParagraphStyle("sub", fontName="Helvetica", fontSize=10.5, leading=13,
                             textColor=colors.HexColor("#666666"))
    est_fecha = ParagraphStyle("fecha", fontName="Helvetica", fontSize=8.5, leading=11,
                               textColor=colors.HexColor("#999999"))
    est_h2 = ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=12, leading=15,
                            textColor=primario, spaceBefore=14, spaceAfter=6)
    est_kpi_v = ParagraphStyle("kpiv", fontName="Helvetica-Bold", fontSize=14, leading=16,
                               textColor=primario)
    est_kpi_l = ParagraphStyle("kpil", fontName="Helvetica", fontSize=7.5, leading=9.5,
                               textColor=colors.HexColor("#666666"))
    est_nota = ParagraphStyle("nota", fontName="Helvetica-Oblique", fontSize=8, leading=10,
                              textColor=colors.HexColor("#888888"))
    est_bit = ParagraphStyle("bit", fontName="Helvetica", fontSize=8.5, leading=11,
                             textColor=colors.HexColor("#444444"), leftIndent=10,
                             bulletIndent=2, spaceAfter=2)

    formatos = {c.destino: (c.formato or "") for c in cfg.columnas}
    for calc in cfg.columnas_calculadas:
        if calc.get("formato"):
            formatos[calc["nombre"]] = calc["formato"]

    historia = [
        Paragraph(_escapar(cfg.titulo), est_titulo),
        Paragraph(_escapar(cfg.subtitulo or cfg.cliente), est_sub),
        Paragraph(f"Generado automáticamente el {_escapar(res.ejecutado_en)}", est_fecha),
        Spacer(1, 5),
        HRFlowable(width="100%", thickness=2.5, color=primario, spaceAfter=12),
    ]

    # KPIs en tarjetas de tres columnas.
    if res.kpis:
        tarjetas = [
            [Paragraph(_escapar(_formatear(k["valor"], k["formato"])), est_kpi_v),
             Paragraph(_escapar(str(k["nombre"]).upper()), est_kpi_l)]
            for k in res.kpis
        ]
        celdas = []
        for t in tarjetas:
            interna = Table([[t[0]], [t[1]]], colWidths=[ancho / 3 - 6])
            interna.setStyle(TableStyle([
                ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, 0), 8), ("BOTTOMPADDING", (0, -1), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, 0), 2), ("TOPPADDING", (0, -1), (-1, -1), 2),
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F4F7FB")),
                ("LINEBEFORE", (0, 0), (0, -1), 3, secundario),
            ]))
            celdas.append(interna)
        while len(celdas) % 3:
            celdas.append("")
        filas_kpi = [celdas[i:i + 3] for i in range(0, len(celdas), 3)]
        rejilla = Table(filas_kpi, colWidths=[ancho / 3] * 3, hAlign="LEFT")
        rejilla.setStyle(TableStyle([
            ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        historia.append(rejilla)

    # Una sección por agrupación: gráfico + tabla.
    for nombre, tabla in res.agrupaciones.items():
        bloque = [Paragraph(_escapar(nombre), est_h2)]
        png = _grafico_png(tabla, cfg)
        if png:
            img = Image(io.BytesIO(png))
            escala = ancho / img.imageWidth
            img.drawWidth, img.drawHeight = ancho, img.imageHeight * escala
            bloque += [img, Spacer(1, 6)]
        bloque.append(_tabla_reportlab(tabla, formatos, ancho, primario, fuente=8.0))
        historia.append(KeepTogether(bloque))

    # Detalle: el PDF es el resumen ejecutivo, el detalle completo va en el Excel.
    # Con muchas columnas la hoja se gira: los importes partidos en dos líneas
    # arruinan la lectura.
    detalle = res.datos.head(MAX_FILAS_PDF)
    apaisado = len(detalle.columns) > 8
    ancho_detalle = (A4[1] - margen_l - margen_r) if apaisado else ancho
    fuente_detalle = 7.0 if apaisado else 8.0

    if apaisado:
        historia.append(NextPageTemplate("apaisado"))
    historia += [PageBreak(), Paragraph("Detalle", est_h2)]
    historia.append(_tabla_reportlab(detalle, formatos, ancho_detalle, primario,
                                     fuente=fuente_detalle))
    if len(res.datos) > MAX_FILAS_PDF:
        total_filas = f"{len(res.datos):,}".replace(",", ".")
        historia += [Spacer(1, 4), Paragraph(
            f"Se muestran las primeras {MAX_FILAS_PDF} de {total_filas} filas. "
            f"El detalle completo está en el archivo Excel adjunto.", est_nota)]

    # Bitácora: es lo que el cliente ve y lo que justifica el precio.
    if apaisado:
        historia += [NextPageTemplate("retrato"), PageBreak()]
    historia += [Paragraph("Bitácora del proceso", est_h2),
                 Paragraph("Registro de lo que el proceso detectó y corrigió en los "
                           "datos originales.", est_nota), Spacer(1, 4)]
    for linea in res.bitacora:
        historia.append(Paragraph(_escapar(linea), est_bit, bulletText="•"))

    n_entrada = f"{res.filas_entrada:,}".replace(",", ".")
    n_salida = f"{res.filas_salida:,}".replace(",", ".")
    pie = (f"{cfg.pie_pagina or 'Informe generado automáticamente.'}  ·  "
           f"{n_entrada} filas recibidas  ·  {n_salida} filas válidas")

    def _pie_pagina(canvas, doc):
        ancho_pagina = getattr(canvas, "_pagesize", A4)[0]
        canvas.saveState()
        canvas.setStrokeColor(colors.HexColor("#E3E8EF"))
        canvas.setLineWidth(0.5)
        canvas.line(margen_l, 13 * mm, ancho_pagina - margen_r, 13 * mm)
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(colors.HexColor("#999999"))
        canvas.drawString(margen_l, 9.5 * mm, pie)
        canvas.drawRightString(ancho_pagina - margen_r, 9.5 * mm,
                               f"Página {canvas.getPageNumber()}")
        canvas.restoreState()

    margen_sup, margen_inf = 15 * mm, 18 * mm
    apaisada = (A4[1], A4[0])
    doc = BaseDocTemplate(
        str(destino), pagesize=A4,
        leftMargin=margen_l, rightMargin=margen_r,
        topMargin=margen_sup, bottomMargin=margen_inf,
        title=cfg.titulo, author=cfg.cliente,
    )
    doc.addPageTemplates([
        PageTemplate(
            id="retrato", pagesize=A4, onPage=_pie_pagina,
            frames=[Frame(margen_l, margen_inf, A4[0] - margen_l - margen_r,
                          A4[1] - margen_sup - margen_inf, id="f_retrato",
                          leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)],
        ),
        PageTemplate(
            id="apaisado", pagesize=apaisada, onPage=_pie_pagina,
            frames=[Frame(margen_l, margen_inf, apaisada[0] - margen_l - margen_r,
                          apaisada[1] - margen_sup - margen_inf, id="f_apaisado",
                          leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)],
        ),
    ])
    doc.build(historia)
    return destino


def generar(cfg: InformeConfig, res: Resultado, destino: Path) -> Path:
    destino.parent.mkdir(parents=True, exist_ok=True)
    binario = shutil.which("wkhtmltopdf")

    if not binario:
        return _respaldo_reportlab(cfg, res, destino)

    with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as f:
        f.write(_html(cfg, res))
        ruta_html = f.name

    try:
        subprocess.run(
            [binario, "--enable-local-file-access", "--quiet",
             "--page-size", "A4",
             "--footer-right", "[page] / [topage]",
             "--footer-font-size", "7", "--footer-font-name", "Arial",
             ruta_html, str(destino)],
            check=True, capture_output=True, timeout=120,
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return _respaldo_reportlab(cfg, res, destino)
    finally:
        Path(ruta_html).unlink(missing_ok=True)

    return destino
