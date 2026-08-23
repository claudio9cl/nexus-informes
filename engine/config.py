"""
Carga y validación de la configuración del informe.

PRINCIPIO ARQUITECTÓNICO CENTRAL:
La configuración vive separada de los datos y del código. Un cliente nuevo
NO requiere tocar el motor: se crea un archivo .yml y se ejecuta.
Esto es lo que permite que el mismo motor sirva a muchos clientes.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


class ConfigError(Exception):
    """Error de configuración legible para un operador no programador."""


@dataclass
class ColumnaConfig:
    origen: str                 # nombre de la columna en el archivo del cliente
    destino: str                # nombre limpio de salida
    tipo: str = "texto"         # texto | numero | fecha | entero
    limpiar: list[str] = field(default_factory=list)
    sinonimos: dict[str, str] = field(default_factory=dict)  # {valor del cliente: valor canónico}
    formato: str | None = None  # formato de número en Excel
    ancho: int | None = None


@dataclass
class KPIConfig:
    nombre: str
    tipo: str                   # suma | promedio | conteo | conteo_unico | maximo | minimo
    columna: str | None = None
    formato: str = "#,##0"


@dataclass
class AgrupacionConfig:
    nombre: str
    por: str
    metricas: list[dict[str, str]]
    orden_desc: str | None = None
    top: int | None = None


@dataclass
class InformeConfig:
    # Identidad comercial
    cliente: str
    titulo: str
    subtitulo: str = ""
    moneda: str = "CLP"

    # Entrada
    archivo_entrada: str = ""
    hoja: str | int = 0
    separador: str = ","
    encoding: str = "utf-8-sig"

    # Estructura
    columnas: list[ColumnaConfig] = field(default_factory=list)
    filtros: list[dict[str, Any]] = field(default_factory=list)
    eliminar_duplicados: bool = True
    eliminar_filas_vacias: bool = True
    columnas_obligatorias: list[str] = field(default_factory=list)
    columnas_calculadas: list[dict[str, str]] = field(default_factory=list)

    # Salida
    kpis: list[KPIConfig] = field(default_factory=list)
    agrupaciones: list[AgrupacionConfig] = field(default_factory=list)
    orden: dict[str, Any] = field(default_factory=dict)
    generar_excel: bool = True
    generar_pdf: bool = True

    # Marca
    color_primario: str = "1F3864"
    color_secundario: str = "2E75B6"
    pie_pagina: str = ""

    @property
    def nombre_base(self) -> str:
        seguro = "".join(c if c.isalnum() or c in "-_ " else "" for c in self.titulo)
        return seguro.strip().replace(" ", "_").lower() or "informe"


_TIPOS_VALIDOS = {"texto", "numero", "entero", "fecha"}
_TIPOS_KPI = {"suma", "promedio", "conteo", "conteo_unico", "maximo", "minimo"}


def cargar_config(ruta: str | Path) -> InformeConfig:
    ruta = Path(ruta)
    if not ruta.exists():
        raise ConfigError(f"No existe el archivo de configuración: {ruta}")

    try:
        crudo = yaml.safe_load(ruta.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        raise ConfigError(f"El archivo de configuración tiene un error de formato YAML:\n{e}") from e

    if not isinstance(crudo, dict):
        raise ConfigError("La configuración debe ser un diccionario de claves y valores.")

    for obligatorio in ("cliente", "titulo", "columnas"):
        if obligatorio not in crudo:
            raise ConfigError(f"Falta la clave obligatoria '{obligatorio}' en la configuración.")

    columnas = []
    for i, c in enumerate(crudo["columnas"], start=1):
        if "origen" not in c:
            raise ConfigError(f"La columna #{i} no tiene 'origen'.")
        tipo = c.get("tipo", "texto")
        if tipo not in _TIPOS_VALIDOS:
            raise ConfigError(
                f"La columna '{c['origen']}' tiene tipo '{tipo}', que no es válido. "
                f"Válidos: {', '.join(sorted(_TIPOS_VALIDOS))}"
            )
        sinonimos = c.get("sinonimos", {}) or {}
        if not isinstance(sinonimos, dict):
            raise ConfigError(
                f"Los 'sinonimos' de la columna '{c['origen']}' deben escribirse como "
                f"pares 'valor del cliente: valor correcto'."
            )
        columnas.append(ColumnaConfig(
            origen=c["origen"],
            destino=c.get("destino", c["origen"]).strip(),
            tipo=tipo,
            limpiar=c.get("limpiar", []) or [],
            sinonimos={str(k): str(v) for k, v in sinonimos.items()},
            formato=c.get("formato"),
            ancho=c.get("ancho"),
        ))

    kpis = []
    for k in crudo.get("kpis", []) or []:
        if k.get("tipo") not in _TIPOS_KPI:
            raise ConfigError(
                f"El KPI '{k.get('nombre','(sin nombre)')}' tiene tipo '{k.get('tipo')}' inválido. "
                f"Válidos: {', '.join(sorted(_TIPOS_KPI))}"
            )
        kpis.append(KPIConfig(
            nombre=k["nombre"],
            tipo=k["tipo"],
            columna=k.get("columna"),
            formato=k.get("formato", "#,##0"),
        ))

    agrupaciones = []
    for a in crudo.get("agrupaciones", []) or []:
        agrupaciones.append(AgrupacionConfig(
            nombre=a["nombre"],
            por=a["por"],
            metricas=a.get("metricas", []),
            orden_desc=a.get("orden_desc"),
            top=a.get("top"),
        ))

    entrada = crudo.get("entrada", {}) or {}
    salida = crudo.get("salida", {}) or {}
    marca = crudo.get("marca", {}) or {}

    return InformeConfig(
        cliente=crudo["cliente"],
        titulo=crudo["titulo"],
        subtitulo=crudo.get("subtitulo", ""),
        moneda=crudo.get("moneda", "CLP"),
        archivo_entrada=entrada.get("archivo", ""),
        hoja=entrada.get("hoja", 0),
        separador=entrada.get("separador", ","),
        encoding=entrada.get("encoding", "utf-8-sig"),
        columnas=columnas,
        filtros=crudo.get("filtros", []) or [],
        eliminar_duplicados=crudo.get("eliminar_duplicados", True),
        eliminar_filas_vacias=crudo.get("eliminar_filas_vacias", True),
        columnas_obligatorias=crudo.get("columnas_obligatorias", []) or [],
        columnas_calculadas=crudo.get("columnas_calculadas", []) or [],
        kpis=kpis,
        agrupaciones=agrupaciones,
        orden=crudo.get("orden", {}) or {},
        generar_excel=salida.get("excel", True),
        generar_pdf=salida.get("pdf", True),
        color_primario=marca.get("color_primario", "1F3864"),
        color_secundario=marca.get("color_secundario", "2E75B6"),
        pie_pagina=marca.get("pie_pagina", ""),
    )
