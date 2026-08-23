"""
Límites conservadores para Streamlit Community Cloud.

El servicio es gratuito y comparte recursos: una entrada grande no debe
derribar la aplicación para todos. Los límites se comprueban ANTES de
procesar, de modo que un archivo excesivo se rechaza con un mensaje claro
en lugar de agotar la memoria del contenedor.
"""
from __future__ import annotations

from dataclasses import dataclass

MAX_MB = 5
MAX_BYTES = MAX_MB * 1024 * 1024
MAX_FILAS = 50_000
SEGUNDOS_MAXIMO = 60

EXTENSIONES_ACEPTADAS = ("xlsx", "xlsm", "xls", "csv", "txt")


class LimiteExcedido(Exception):
    """Entrada fuera de los límites del servicio. El mensaje va dirigido al
    visitante, no al programador."""


@dataclass(frozen=True)
class Veredicto:
    ok: bool
    mensaje: str = ""


def revisar_tamano(bytes_archivo: int, nombre: str = "") -> Veredicto:
    if bytes_archivo > MAX_BYTES:
        mb = bytes_archivo / 1024 / 1024
        return Veredicto(False, (
            f"El archivo pesa {mb:.1f} MB y el límite de esta versión es {MAX_MB} MB. "
            f"Puedes probar con un mes en lugar del año completo."
        ))
    if bytes_archivo == 0:
        return Veredicto(False, "El archivo está vacío.")
    return Veredicto(True)


def revisar_extension(nombre: str) -> Veredicto:
    sufijo = nombre.rsplit(".", 1)[-1].lower() if "." in nombre else ""
    if sufijo not in EXTENSIONES_ACEPTADAS:
        return Veredicto(False, (
            f"No se admiten archivos .{sufijo}. "
            f"Formatos aceptados: {', '.join('.' + e for e in EXTENSIONES_ACEPTADAS)}."
        ))
    return Veredicto(True)


def revisar_filas(filas: int) -> Veredicto:
    if filas > MAX_FILAS:
        return Veredicto(False, (
            f"El archivo trae {filas:,} filas y el límite de esta versión es "
            f"{MAX_FILAS:,}. Divide el archivo por período y vuelve a subirlo."
        ).replace(",", "."))
    if filas == 0:
        return Veredicto(False, "El archivo no contiene filas de datos.")
    return Veredicto(True)


def revisar_tiempo(segundos: float) -> Veredicto:
    """
    Guarda lógica de tiempo: se consulta ENTRE etapas. No interrumpe una
    operación de pandas en curso — para eso haría falta otro proceso, que
    es más complejidad de la que un MVP justifica.
    """
    if segundos > SEGUNDOS_MAXIMO:
        return Veredicto(False, (
            f"El procesamiento superó los {SEGUNDOS_MAXIMO} segundos previstos "
            f"para esta versión. Prueba con un archivo más pequeño."
        ))
    return Veredicto(True)
