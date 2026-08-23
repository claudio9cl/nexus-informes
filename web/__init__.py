"""
Capa web de NEXUS.

Envuelve el motor existente (engine/) para exponerlo por navegador.
El motor NO se modifica: esta capa solo traduce lo que la web entrega
(un archivo subido) a lo que el motor espera (una ruta en disco), y
construye la configuración cuando el visitante no trae ninguna.
"""
__all__ = ["puente", "limites", "inferencia", "pago"]
