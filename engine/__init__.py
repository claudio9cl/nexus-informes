"""Motor de informes automatizados NEXUS."""
from .config import ConfigError, InformeConfig, cargar_config
from .pipeline import PipelineError, Resultado, ejecutar

__all__ = [
    "cargar_config", "InformeConfig", "ConfigError",
    "ejecutar", "Resultado", "PipelineError",
]
__version__ = "0.1.0"
