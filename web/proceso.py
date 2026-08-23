"""
Orquestador de la capa web: bytes subidos -> informes en memoria.

Aísla todo el trabajo de Streamlit para que se pueda probar sin navegador.
La interfaz solo pinta lo que este módulo devuelve.

Secuencia: límites -> temporal -> lectura -> inferencia -> MOTOR -> entregables.
El motor es el de siempre, sin un solo cambio: se le pasa un InformeConfig y
una ruta, exactamente como hace generar.py en la línea de comandos.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from engine import PipelineError, ejecutar, salida_excel, salida_pdf
from engine.config import InformeConfig
from engine.pipeline import Resultado
# Reutilizamos el lector del motor en lugar de reescribirlo: así la web
# interpreta el archivo EXACTAMENTE igual que la línea de comandos. Es el
# único símbolo interno del motor del que depende la web; si algún día
# cambia, esta línea es el sitio a revisar.
from engine.pipeline import _leer as leer_con_el_motor

from . import limites
from .inferencia import Diagnostico, InferenciaError, detectar_separador, inferir
from .puente import archivo_temporal, carpeta_temporal


def motor_del_pdf(pdf: bytes) -> str:
    """
    Qué generador produjo realmente este PDF, leído de sus propios metadatos.

    El motor intenta primero wkhtmltopdf y cae a ReportLab si no está o si
    falla en ejecución. Preguntarle a shutil.which() solo diría si el binario
    existe, no cuál se usó. Los bytes no mienten: cada generador firma el PDF.

    Existe para responder, en el despliegue real, la única pregunta que no se
    puede verificar desde el entorno local.
    """
    cabecera = pdf[:4000] + pdf[-4000:]
    if b"wkhtmltopdf" in cabecera or b"Qt " in cabecera:
        return "wkhtmltopdf"
    if b"ReportLab" in cabecera:
        return "reportlab"
    return "desconocido"


@dataclass
class ResultadoWeb:
    """Todo lo que la interfaz necesita mostrar y entregar."""
    resultado: Resultado
    diagnostico: Diagnostico
    excel: bytes
    pdf: bytes
    nombre_base: str
    segundos: float
    avisos: list[str] = field(default_factory=list)

    @property
    def motor_pdf(self) -> str:
        return motor_del_pdf(self.pdf)

    @property
    def filas_entrada(self) -> int:
        return self.resultado.filas_entrada

    @property
    def filas_salida(self) -> int:
        return self.resultado.filas_salida

    @property
    def problemas_corregidos(self) -> int:
        """Líneas de bitácora que describen una corrección real, sin contar la
        primera, que solo dice qué archivo se leyó."""
        return max(0, len(self.resultado.bitacora) - 1)


def _filas_sospechosas(datos: pd.DataFrame, umbral: float = 0.7) -> int:
    """
    Cuenta filas con casi todo vacío: la firma de un subtotal o de un registro
    a medio cargar. En modo diagnóstico NO se borran —sin conocer el negocio,
    borrar datos del visitante sería presuntuoso— pero se avisan, que es
    justamente el valor que el producto vende.
    """
    if datos.empty or len(datos.columns) < 3:
        return 0
    vacias = datos.isna() | datos.astype(str).apply(
        lambda c: c.str.strip().isin(["", "nan", "NaT", "<NA>"])
    )
    return int((vacias.mean(axis=1) >= umbral).sum())


def _config_provisional(hoja, separador: str, encoding: str) -> InformeConfig:
    """Config mínima solo para que el lector del motor sepa cómo abrir el
    archivo. No describe columnas: eso lo decide la inferencia después."""
    return InformeConfig(
        cliente="", titulo="", hoja=hoja, separador=separador, encoding=encoding,
    )


def procesar(datos: bytes, nombre_archivo: str, hoja=0) -> ResultadoWeb:
    """
    Procesa un archivo subido y devuelve informes en memoria.

    Lanza limites.LimiteExcedido, InferenciaError o PipelineError con mensajes
    ya redactados para el visitante.
    """
    inicio = time.time()
    avisos: list[str] = []

    veredicto = limites.revisar_extension(nombre_archivo)
    if not veredicto.ok:
        raise limites.LimiteExcedido(veredicto.mensaje)
    veredicto = limites.revisar_tamano(len(datos), nombre_archivo)
    if not veredicto.ok:
        raise limites.LimiteExcedido(veredicto.mensaje)

    with archivo_temporal(datos, nombre_archivo) as ruta:
        es_csv = ruta.suffix.lower() in {".csv", ".txt"}
        separador = detectar_separador(ruta) if es_csv else ","
        if es_csv and separador != ",":
            visible = {"\t": "tabulador"}.get(separador, separador)
            avisos.append(f"Separador detectado en el CSV: «{visible}».")

        cfg_lectura = _config_provisional(hoja, separador, "utf-8-sig")
        # Los mensajes del motor citan el archivo que recibió, que aquí es un
        # temporal con nombre generado. Se sustituye por el nombre real para
        # que el visitante entienda de qué archivo le hablan.
        try:
            bruto: pd.DataFrame = leer_con_el_motor(cfg_lectura, ruta)
        except PipelineError as e:
            raise PipelineError(str(e).replace(ruta.name, nombre_archivo)) from e

        veredicto = limites.revisar_filas(len(bruto))
        if not veredicto.ok:
            raise limites.LimiteExcedido(veredicto.mensaje)

        veredicto = limites.revisar_tiempo(time.time() - inicio)
        if not veredicto.ok:
            raise limites.LimiteExcedido(veredicto.mensaje)

        diagnostico = inferir(bruto, nombre_archivo, hoja=hoja,
                              separador=separador, encoding="utf-8-sig")
        if diagnostico.columnas_descartadas:
            avisos.append(
                "Columnas ignoradas por estar vacías o repetidas: "
                + ", ".join(diagnostico.columnas_descartadas[:6])
            )

        # --- EL MOTOR, sin modificar -------------------------------------
        try:
            resultado = ejecutar(diagnostico.config, ruta)
        except PipelineError as e:
            raise PipelineError(str(e).replace(ruta.name, nombre_archivo)) from e

        sospechosas = _filas_sospechosas(resultado.datos)
        if sospechosas:
            avisos.append(
                f"{sospechosas} fila(s) tienen casi todas las celdas vacías: "
                f"suelen ser subtotales o registros a medio cargar. En el modo "
                f"diagnóstico se conservan; con una configuración a medida se "
                f"descartan automáticamente."
            )

        veredicto = limites.revisar_tiempo(time.time() - inicio)
        if not veredicto.ok:
            raise limites.LimiteExcedido(veredicto.mensaje)

        # Los entregables se escriben en una carpeta temporal, se leen a
        # memoria y la carpeta se destruye: nada del visitante queda en disco.
        with carpeta_temporal() as carpeta:
            base = diagnostico.config.nombre_base
            ruta_excel = salida_excel.generar(diagnostico.config, resultado,
                                              carpeta / f"{base}.xlsx")
            excel = ruta_excel.read_bytes()
            ruta_pdf = salida_pdf.generar(diagnostico.config, resultado,
                                          carpeta / f"{base}.pdf")
            pdf = ruta_pdf.read_bytes()

    return ResultadoWeb(
        resultado=resultado,
        diagnostico=diagnostico,
        excel=excel,
        pdf=pdf,
        nombre_base=Path(nombre_archivo).stem[:40] or "nexus",
        segundos=time.time() - inicio,
        avisos=avisos,
    )


__all__ = ["procesar", "ResultadoWeb", "InferenciaError", "PipelineError"]
