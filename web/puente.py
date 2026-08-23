"""
Puente entre Streamlit y el motor.

El motor trabaja con RUTAS de archivo. Streamlit entrega un UploadedFile que
vive en memoria. Este módulo traduce lo uno en lo otro mediante un archivo
temporal que SIEMPRE se borra, ocurra lo que ocurra.

Dos decisiones deliberadas:

1. NO se modifica engine/ para que acepte streams. El motor está validado con
   QA 18/18 y su contrato es "dame una ruta". La web se adapta al motor, no al
   revés.

2. NO se guarda ningún archivo de visitante de forma permanente. El temporal
   se elimina en un 'finally', de modo que se borra igual si el proceso falla,
   si el motor lanza una excepción o si el visitante cierra la pestaña.
"""
from __future__ import annotations

import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


@contextmanager
def archivo_temporal(datos: bytes, nombre_original: str) -> Iterator[Path]:
    """
    Escribe 'datos' en un archivo temporal con la misma extensión que el
    original —el motor decide cómo leer según el sufijo— y lo borra al salir.

        with archivo_temporal(subido.getvalue(), subido.name) as ruta:
            resultado = engine.ejecutar(cfg, ruta)
        # aquí el archivo ya no existe

    El borrado va en 'finally': se ejecuta también si el bloque lanza.
    """
    sufijo = Path(nombre_original).suffix.lower() or ".csv"
    temporal = tempfile.NamedTemporaryFile(suffix=sufijo, delete=False)
    ruta = Path(temporal.name)
    try:
        temporal.write(datos)
        temporal.close()          # en Windows hay que cerrarlo antes de releerlo
        yield ruta
    finally:
        temporal.close()
        ruta.unlink(missing_ok=True)


@contextmanager
def carpeta_temporal() -> Iterator[Path]:
    """
    Carpeta de trabajo para los entregables (Excel y PDF) que el motor escribe
    en disco. Se elimina completa al salir: los informes se leen a memoria para
    entregarlos al navegador y no queda rastro en el servidor.
    """
    carpeta = tempfile.TemporaryDirectory(prefix="nexus_web_")
    try:
        yield Path(carpeta.name)
    finally:
        carpeta.cleanup()
