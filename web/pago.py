"""
PUNTO DE INTEGRACIÓN DEL COBRO.

Hoy NEXUS está en validación: se procesa y se descarga gratis, porque lo que
se busca primero es saber si el problema le importa a alguien. Este módulo
existe para que, cuando llegue el momento de cobrar, el cambio ocurra AQUÍ y
en ningún otro sitio.

DÓNDE ENCAJA EL COBRO
---------------------
El flujo es: subir -> procesar -> ver diagnóstico GRATIS -> descargar.

El diagnóstico se regala siempre: es el argumento de venta. La bitácora le
demuestra al visitante que su archivo estaba mal y que NEXUS lo arregló. Lo
que se cobra es LLEVARSE el resultado.

Por eso la única puerta es puede_descargar(). La interfaz ya la consulta antes
de mostrar los botones de descarga; para activar el cobro basta con que esta
función devuelva un permiso denegado cuando no haya pago confirmado.

QUÉ HABRÁ QUE AÑADIR (decisión del propietario, no del código)
--------------------------------------------------------------
1. Elegir la pasarela y crear el producto con su precio.
2. Sustituir el cuerpo de puede_download() por: leer el identificador de pago
   que la pasarela devuelve en la URL de retorno, verificarlo CONTRA LA API DE
   LA PASARELA -nunca fiarse de un parámetro de la URL- y devolver el permiso.
3. Guardar el comprobante el tiempo mínimo necesario. Hoy la aplicación no
   tiene base de datos ni guarda nada de nadie; añadir cobro obliga a decidir
   qué se conserva y por cuánto tiempo, y eso toca privacidad.

NO se implementa nada de esto todavía por instrucción expresa del propietario.
"""
from __future__ import annotations

from dataclasses import dataclass

# Fase actual. Cambiar a False es lo que enciende el cobro.
FASE_VALIDACION_GRATUITA = True

MENSAJE_VALIDACION = (
    "Durante esta primera validación, el diagnóstico y las descargas son "
    "gratuitos."
)


@dataclass(frozen=True)
class Permiso:
    autorizado: bool
    motivo: str = ""


def puede_descargar(_sesion: dict | None = None) -> Permiso:
    """
    Única puerta entre el resultado y su descarga.

    Hoy siempre autoriza. Cuando se active el cobro, aquí se comprueba el pago
    y se devuelve Permiso(False, "...") si no lo hay; la interfaz ya sabe
    ocultar los botones y mostrar el motivo, sin cambiar una línea más.
    """
    if FASE_VALIDACION_GRATUITA:
        return Permiso(True, MENSAJE_VALIDACION)
    return Permiso(False, "Esta descarga requiere un pago confirmado.")
