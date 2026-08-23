"""
NEXUS — aplicación web.

Punto de entrada para Streamlit. Es deliberadamente delgada: toda la lógica
vive en web/ y todo el trabajo real lo hace engine/, que no se modifica.

Ejecutar en local:
    venv\\Scripts\\streamlit run app.py
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from engine import PipelineError
from web import limites, pago
from web.inferencia import InferenciaError
from web.proceso import procesar

FILAS_VISTA_PREVIA = 15

st.set_page_config(page_title="NEXUS — Limpieza de datos", page_icon="📊",
                   layout="wide")


def cabecera() -> None:
    st.title("NEXUS")
    st.subheader("Convierte una planilla desordenada en un informe presentable")
    st.write(
        "Sube tu Excel o CSV y NEXUS te dice **qué está mal en él** y te "
        "devuelve una versión limpia. Detecta nombres escritos de varias "
        "formas, fechas en formatos mezclados, montos guardados como texto, "
        "duplicados y filas incompletas."
    )
    formatos = " · ".join(e.upper() for e in limites.EXTENSIONES_ACEPTADAS)
    tope = f"{limites.MAX_FILAS:,}".replace(",", ".")
    st.caption(
        f"Formatos aceptados: {formatos}  |  "
        f"Máximo {limites.MAX_MB} MB y {tope} filas por archivo"
    )
    st.info(
        "**Privacidad.** Tu archivo se procesa en memoria y se borra en cuanto "
        "termina. No se guarda en ningún servidor, no se comparte y no se usa "
        "para nada más. No hace falta registrarse.",
        icon="🔒",
    )


def metricas(res) -> None:
    a, b, c, d = st.columns(4)
    a.metric("Filas recibidas", f"{res.filas_entrada:,}".replace(",", "."))
    b.metric("Filas válidas", f"{res.filas_salida:,}".replace(",", "."))
    descartadas = res.filas_entrada - res.filas_salida
    c.metric("Filas descartadas", f"{descartadas:,}".replace(",", "."),
             help="Vacías o duplicadas.")
    d.metric("Problemas corregidos", f"{res.problemas_corregidos:,}".replace(",", "."))


def bitacora(res) -> None:
    st.subheader("Qué encontró NEXUS en tu archivo")
    st.caption(
        "Esta es la bitácora completa: cada línea es un problema real "
        "detectado y corregido."
    )
    for linea in res.resultado.bitacora:
        st.markdown(f"- {linea}")
    for aviso in res.avisos:
        st.warning(aviso, icon="⚠️")


def vista_previa(res) -> None:
    st.subheader("Vista previa de los datos limpios")
    datos = res.resultado.datos
    st.caption(
        f"Primeras {min(FILAS_VISTA_PREVIA, len(datos))} de "
        f"{len(datos):,} filas · {len(datos.columns)} columnas".replace(",", ".")
    )
    st.dataframe(datos.head(FILAS_VISTA_PREVIA), width="stretch")

    tipos = res.diagnostico.tipos
    if tipos:
        with st.expander("Tipos de columna detectados automáticamente"):
            st.dataframe(
                pd.DataFrame({"Columna": list(tipos), "Tipo detectado": list(tipos.values())}),
                width="stretch", hide_index=True,
            )


def descargas(res) -> None:
    st.subheader("Descarga tu resultado")
    permiso = pago.puede_descargar()      # <-- única puerta del cobro futuro
    if not permiso.autorizado:
        st.warning(permiso.motivo)
        return
    st.caption(permiso.motivo)

    izquierda, derecha = st.columns(2)
    izquierda.download_button(
        "Excel limpio (.xlsx)", data=res.excel,
        file_name=f"{res.nombre_base}_limpio.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        width="stretch",
    )
    derecha.download_button(
        "Informe ejecutivo (.pdf)", data=res.pdf,
        file_name=f"{res.nombre_base}_informe.pdf",
        mime="application/pdf", width="stretch",
    )
    st.caption(
        "El Excel incluye los datos limpios, los resúmenes y la bitácora "
        "en hojas separadas."
    )

    # Diagnóstico de despliegue: deja por escrito qué generador produjo el PDF.
    # Es la única forma de saber, ya en producción, si wkhtmltopdf está
    # operativo en la plataforma. Se lee de los metadatos del propio archivo.
    with st.expander("Detalles técnicos", expanded=False):
        motor = res.motor_pdf
        etiqueta = {
            "wkhtmltopdf": "wkhtmltopdf — maqueta HTML + CSS (diseño principal)",
            "reportlab": "ReportLab — diseño de respaldo (wkhtmltopdf no disponible)",
        }.get(motor, "no identificado")
        st.write(f"**Generador del PDF:** {etiqueta}")
        st.write(f"**Tiempo de proceso:** {res.segundos:.1f} s")
        st.write(f"**Columnas analizadas:** {res.diagnostico.columnas_detectadas}")


def main() -> None:
    cabecera()
    st.divider()

    subido = st.file_uploader(
        "Sube tu archivo",
        type=list(limites.EXTENSIONES_ACEPTADAS),
        accept_multiple_files=False,
    )
    if subido is None:
        st.stop()

    datos = subido.getvalue()
    with st.spinner("Analizando y limpiando tu archivo…"):
        try:
            resultado = procesar(datos, subido.name)
        except limites.LimiteExcedido as e:
            st.error(str(e), icon="🚫")
            st.stop()
        except InferenciaError as e:
            st.error(str(e), icon="🚫")
            st.stop()
        except PipelineError as e:
            st.error(f"No se pudo procesar el archivo.\n\n{e}", icon="🚫")
            st.stop()
        except Exception:
            # Sin detalles técnicos hacia el visitante: no le sirven y pueden
            # revelar rutas del servidor.
            st.error(
                "Ocurrió un error inesperado al procesar el archivo. "
                "Si se repite, prueba con una versión más pequeña.",
                icon="🚫",
            )
            st.stop()

    st.success(
        f"Listo en {resultado.segundos:.1f} segundos · "
        f"{resultado.diagnostico.columnas_detectadas} columnas analizadas",
        icon="✅",
    )
    metricas(resultado)
    st.divider()
    bitacora(resultado)
    st.divider()
    vista_previa(resultado)
    st.divider()
    descargas(resultado)


if __name__ == "__main__":
    main()
