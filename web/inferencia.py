"""
Inferencia de configuración para archivos sin .yml.

En la línea de comandos, un técnico escribe el .yml del cliente. En la web, el
visitante llega con un archivo y nada más: no sabe qué es un YAML ni tiene por
qué saberlo. Este módulo mira el archivo y construye un InformeConfig en
memoria — la misma dataclass que produce cargar_config() — que se entrega al
motor sin modificarlo.

PRINCIPIO: se infiere solo lo que se puede comprobar mirando los datos.
No se inventan indicadores de negocio. Sumar una columna numérica es un hecho;
decidir que esa columna es "la venta" sería una suposición, y una suposición
equivocada en un informe destruye la confianza que el producto quiere ganar.

MODO DIAGNÓSTICO: no se aplican reglas de negocio (nada de filtrar anulados ni
exigir columnas obligatorias), porque dependen del negocio del cliente. Solo
limpieza y estructura, que son universales.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from engine.config import AgrupacionConfig, ColumnaConfig, InformeConfig, KPIConfig
from engine.limpieza import a_fecha, a_numero

# Umbral para aceptar un tipo: si 4 de cada 5 valores con dato se interpretan
# como fecha o número, la columna es de ese tipo y el resto son errores que la
# bitácora reportará. Más exigente descartaría columnas realmente sucias, que
# son justo las que el producto existe para arreglar.
UMBRAL_TIPO = 0.80
MUESTRA = 3000

# Una columna con muchos valores distintos no es una categoría: aplicarle
# 'titulo' o 'unificar_variantes' sería lento y arriesgado (texto libre).
MAX_CARDINALIDAD_CATEGORIA = 200
MAX_PROPORCION_CATEGORIA = 0.6

MAX_KPIS_SUMA = 3
MAX_AGRUPACIONES = 3
MIN_GRUPOS, MAX_GRUPOS = 2, 30

# Nombres que delatan un identificador: sumarlos no significa nada.
_PALABRAS_IDENTIFICADOR = (
    "id", "rut", "run", "dni", "nif", "folio", "documento", "doc", "boleta",
    "factura", "guia", "orden", "codigo", "cod", "sku", "numero", "nro", "num",
    "serie", "patente", "telefono", "fono", "celular", "anio", "ano", "year",
    "mes", "month", "dia", "day",
)


class InferenciaError(Exception):
    """El archivo no tiene una forma que se pueda diagnosticar."""


@dataclass
class Diagnostico:
    """Lo que se dedujo del archivo, para poder mostrarlo y auditarlo."""
    config: InformeConfig
    columnas_detectadas: int
    columnas_descartadas: list[str]
    tipos: dict[str, str]
    filas_leidas: int


def _sin_acentos_min(texto: str) -> str:
    base = "".join(
        c for c in unicodedata.normalize("NFD", str(texto))
        if unicodedata.category(c) != "Mn"
    )
    return base.lower()


def detectar_separador(ruta: Path, encoding: str = "utf-8-sig") -> str:
    """
    Un export chileno de Excel suele usar ';' porque la coma es el separador
    decimal local. Adivinarlo mal parte todas las columnas en una sola.
    """
    try:
        with open(ruta, "r", encoding=encoding, errors="replace") as f:
            cabecera = f.readline()
    except OSError:
        return ","
    candidatos = {
        ";": cabecera.count(";"),
        ",": cabecera.count(","),
        "\t": cabecera.count("\t"),
        "|": cabecera.count("|"),
    }
    mejor, cuenta = max(candidatos.items(), key=lambda kv: kv[1])
    return mejor if cuenta > 0 else ","


def _con_dato(serie: pd.Series) -> pd.Series:
    return serie[serie.notna() & serie.astype(str).str.strip().ne("")]


def _es_categoria(serie: pd.Series) -> bool:
    valores = _con_dato(serie)
    if valores.empty:
        return False
    distintos = valores.nunique()
    return (distintos <= MAX_CARDINALIDAD_CATEGORIA
            and distintos / len(valores) <= MAX_PROPORCION_CATEGORIA)


def _proporcion_convertible(muestra: pd.Series, conversor) -> float:
    if muestra.empty:
        return 0.0
    return float(conversor(muestra).notna().mean())


def _inferir_tipo(serie: pd.Series) -> str:
    valores = _con_dato(serie)
    if valores.empty:
        return "texto"
    muestra = valores.head(MUESTRA)

    # Fecha primero: '2026' se convertiría en número, pero '01-08-2026' no es
    # un número y sí una fecha, así que probar fecha antes evita confundirlas.
    if _proporcion_convertible(muestra, a_fecha) >= UMBRAL_TIPO:
        return "fecha"

    if _proporcion_convertible(muestra, a_numero) >= UMBRAL_TIPO:
        numeros = a_numero(muestra).dropna()
        if not numeros.empty and bool((numeros % 1 == 0).all()):
            return "entero"
        return "numero"

    return "texto"


def _parece_identificador(nombre: str, serie: pd.Series) -> bool:
    palabras = re.findall(r"[a-z0-9]+", _sin_acentos_min(nombre))
    if any(p in _PALABRAS_IDENTIFICADOR for p in palabras):
        return True
    valores = _con_dato(serie)
    if valores.empty:
        return False
    # Casi todos los valores distintos y todos enteros: es una numeración.
    numeros = a_numero(valores.head(MUESTRA)).dropna()
    if numeros.empty:
        return False
    return bool(numeros.nunique() / len(numeros) > 0.9
                and (numeros % 1 == 0).all())


def _nombre_hoja(base: str) -> str:
    """Excel rechaza estos caracteres y trunca a 31 en los nombres de hoja."""
    limpio = re.sub(r"[\[\]:*?/\\]", " ", base).strip()
    return limpio[:31] or "Resumen"


def _unico(nombre: str, usados: set[str]) -> str:
    candidato, n = nombre, 2
    while candidato.lower() in usados:
        candidato, n = f"{nombre} ({n})", n + 1
    usados.add(candidato.lower())
    return candidato


def inferir(bruto: pd.DataFrame, nombre_archivo: str, hoja=0,
            separador: str = ",", encoding: str = "utf-8-sig") -> Diagnostico:
    """Construye el InformeConfig a partir del DataFrame recién leído."""
    if bruto.empty or len(bruto.columns) == 0:
        raise InferenciaError("El archivo no contiene columnas legibles.")

    columnas: list[ColumnaConfig] = []
    descartadas: list[str] = []
    tipos: dict[str, str] = {}
    destinos_usados: set[str] = set()
    origenes_vistos: set[str] = set()

    numericas: list[str] = []                 # aptas para sumar
    categoricas: list[tuple[str, int]] = []   # (destino, nº de grupos)

    for original in bruto.columns:
        nombre = str(original).strip()
        clave = nombre.lower()

        if not nombre or clave.startswith("unnamed:"):
            descartadas.append(str(original) or "(sin nombre)")
            continue
        if clave in origenes_vistos:
            # El motor resuelve los encabezados sin distinguir mayúsculas: dos
            # columnas con el mismo nombre apuntarían al mismo dato.
            descartadas.append(f"{nombre} (encabezado repetido)")
            continue

        serie = bruto[original]
        if _con_dato(serie).empty:
            descartadas.append(f"{nombre} (columna vacía)")
            continue

        origenes_vistos.add(clave)
        tipo = _inferir_tipo(serie)
        destino = _unico(nombre, destinos_usados)
        tipos[destino] = tipo

        limpiar: list[str] = []
        if tipo == "texto":
            limpiar = ["espacios"]
            if _es_categoria(serie):
                # Solo en categorías: unificar variantes de un texto libre
                # sería lento y podría fusionar cosas que no son iguales.
                limpiar += ["titulo", "unificar_variantes"]
                categoricas.append((destino, int(_con_dato(serie).nunique())))
        elif tipo in ("numero", "entero") and not _parece_identificador(nombre, serie):
            # Solo numéricas: una fecha se almacena como número pero sumarla
            # no significa nada.
            numericas.append(destino)

        columnas.append(ColumnaConfig(
            origen=nombre,
            destino=destino,
            tipo=tipo,
            limpiar=limpiar,
            formato="#,##0" if tipo in ("numero", "entero") else None,
        ))

    if not columnas:
        raise InferenciaError(
            "No se reconoció ninguna columna con datos. Revisa que la primera "
            "fila del archivo contenga los encabezados."
        )

    # --- Indicadores -----------------------------------------------------
    # Solo hechos verificables: cuántos registros hay y cuánto suman las
    # columnas numéricas que no son identificadores.
    kpis = [KPIConfig(nombre="Registros procesados", tipo="conteo", formato="#,##0")]
    for col in numericas[:MAX_KPIS_SUMA]:
        kpis.append(KPIConfig(nombre=f"Suma de {col}", tipo="suma",
                              columna=col, formato="#,##0"))

    # --- Agrupaciones ----------------------------------------------------
    # Contar registros por categoría siempre es correcto. Sumar por categoría
    # solo se añade si hay una columna numérica que no sea un identificador.
    agrupaciones: list[AgrupacionConfig] = []
    candidatas = sorted(
        [(d, n) for d, n in categoricas if MIN_GRUPOS <= n <= MAX_GRUPOS],
        key=lambda dn: dn[1],
    )
    for destino, _ in candidatas[:MAX_AGRUPACIONES]:
        metricas = [{"columna": columnas[0].destino, "tipo": "conteo",
                     "nombre": "Registros"}]
        if numericas:
            metricas.append({"columna": numericas[0], "tipo": "suma",
                             "nombre": f"Suma de {numericas[0]}"})
        agrupaciones.append(AgrupacionConfig(
            nombre=_nombre_hoja(f"Por {destino}"),
            por=destino,
            metricas=metricas,
            orden_desc="Registros",
        ))

    config = InformeConfig(
        cliente="Diagnóstico automático",
        titulo=f"Diagnóstico de {Path(nombre_archivo).stem}"[:60],
        subtitulo="Informe generado por NEXUS sin configuración previa",
        archivo_entrada="",
        hoja=hoja,
        separador=separador,
        encoding=encoding,
        columnas=columnas,
        # Modo diagnóstico: limpieza y estructura, sin reglas de negocio.
        eliminar_filas_vacias=True,
        eliminar_duplicados=True,
        columnas_obligatorias=[],
        filtros=[],
        columnas_calculadas=[],
        kpis=kpis,
        agrupaciones=agrupaciones,
        generar_excel=True,
        generar_pdf=True,
        pie_pagina="Generado con NEXUS · Diagnóstico automático",
    )

    return Diagnostico(
        config=config,
        columnas_detectadas=len(columnas),
        columnas_descartadas=descartadas,
        tipos=tipos,
        filas_leidas=len(bruto),
    )
