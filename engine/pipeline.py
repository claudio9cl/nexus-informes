"""
Orquestador: entrada -> limpieza -> transformación -> resultados.

Devuelve un objeto Resultado con los datos limpios, los KPIs, las agrupaciones
y — muy importante para vender — la BITÁCORA: el registro de qué se corrigió.
La bitácora es lo que el cliente ve y lo que justifica el precio.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from .config import InformeConfig
from .limpieza import CONVERSORES, REGLAS, aplicar_sinonimos


class PipelineError(Exception):
    """Error de proceso, redactado para que lo entienda un operador."""


@dataclass
class Resultado:
    datos: pd.DataFrame
    kpis: list[dict[str, Any]] = field(default_factory=list)
    agrupaciones: dict[str, pd.DataFrame] = field(default_factory=dict)
    bitacora: list[str] = field(default_factory=list)
    filas_entrada: int = 0
    filas_salida: int = 0
    ejecutado_en: str = ""

    @property
    def filas_corregidas(self) -> int:
        return self.filas_entrada - self.filas_salida


def _leer(cfg: InformeConfig, ruta: Path) -> pd.DataFrame:
    if not ruta.exists():
        raise PipelineError(f"No se encontró el archivo de entrada: {ruta}")

    sufijo = ruta.suffix.lower()
    try:
        if sufijo in {".xlsx", ".xlsm", ".xls"}:
            return pd.read_excel(ruta, sheet_name=cfg.hoja, dtype=str)
        if sufijo in {".csv", ".txt"}:
            return pd.read_csv(ruta, sep=cfg.separador, dtype=str,
                               encoding=cfg.encoding, keep_default_na=False)
    except Exception as e:
        raise PipelineError(f"No se pudo leer '{ruta.name}': {e}") from e

    raise PipelineError(
        f"Formato no soportado: '{sufijo}'. Se admite .xlsx, .xlsm, .xls, .csv y .txt."
    )


def _normalizar_encabezados(df: pd.DataFrame) -> dict[str, str]:
    """Mapa {encabezado_normalizado: encabezado_real} para tolerar espacios y mayúsculas."""
    return {str(c).strip().lower(): c for c in df.columns}


def ejecutar(cfg: InformeConfig, archivo: str | Path | None = None) -> Resultado:
    ruta = Path(archivo or cfg.archivo_entrada)
    bitacora: list[str] = []

    bruto = _leer(cfg, ruta)
    filas_entrada = len(bruto)
    bitacora.append(f"Archivo leído: {ruta.name} — {filas_entrada} filas, {len(bruto.columns)} columnas.")

    mapa = _normalizar_encabezados(bruto)
    df = pd.DataFrame(index=bruto.index)
    faltantes: list[str] = []

    for col in cfg.columnas:
        real = mapa.get(col.origen.strip().lower())
        if real is None:
            faltantes.append(col.origen)
            continue
        serie = bruto[real]
        # Una celda vacía en el origen debe seguir vacía en la salida.
        # Las reglas de texto hacen .astype(str), que convierte el vacío en
        # "nan" y, tras 'titulo', en "Nan": llegaba al informe como si fuera
        # un cliente o un vendedor real, y burlaba 'columnas_obligatorias'.
        # Excel entrega la celda vacía como NaN y el CSV como cadena vacía:
        # ambas son lo mismo y deben tratarse igual.
        vacios_origen = serie.isna() | serie.astype(str).str.strip().eq("")

        for regla in col.limpiar:
            fn = REGLAS.get(regla)
            if fn is None:
                raise PipelineError(
                    f"La regla de limpieza '{regla}' no existe. "
                    f"Disponibles: {', '.join(sorted(REGLAS))}"
                )
            antes = serie.astype(str)
            serie = fn(serie)
            # Solo cuenta como corrección lo que cambió en una celda con dato:
            # una celda vacía no es un valor "corregido" y no debe inflar la bitácora.
            cambios = int(((antes != serie.astype(str)) & ~vacios_origen).sum())
            if cambios:
                bitacora.append(f"Columna '{col.destino}': regla '{regla}' corrigió {cambios} valores.")

        if col.sinonimos:
            antes = serie.astype(str)
            serie = aplicar_sinonimos(serie, col.sinonimos)
            cambios = int(((antes != serie.astype(str)) & ~vacios_origen).sum())
            if cambios:
                bitacora.append(
                    f"Columna '{col.destino}': {cambios} valores unificados según los "
                    f"sinónimos declarados en la configuración."
                )

        conversor = CONVERSORES.get(col.tipo, CONVERSORES["texto"])
        convertido = conversor(serie)
        if col.tipo in {"numero", "entero", "fecha"}:
            fallidos = int(convertido.isna().sum() - vacios_origen.sum())
            if fallidos > 0:
                bitacora.append(
                    f"Columna '{col.destino}': {fallidos} valores no se pudieron "
                    f"interpretar como {col.tipo} y quedaron vacíos."
                )
        if vacios_origen.any():
            convertido = convertido.mask(vacios_origen)
        df[col.destino] = convertido

    if faltantes:
        raise PipelineError(
            "Faltan columnas en el archivo de entrada: "
            + ", ".join(f"'{f}'" for f in faltantes)
            + f".\nColumnas disponibles: {', '.join(str(c) for c in bruto.columns)}"
        )

    if cfg.eliminar_filas_vacias:
        antes = len(df)
        df = df.dropna(how="all")
        clave = df.columns[0]
        df = df[df[clave].astype(str).str.strip().ne("")]
        if antes - len(df):
            bitacora.append(f"Se eliminaron {antes - len(df)} filas vacías o sin identificador.")

    if cfg.columnas_obligatorias:
        # Descarta filas de subtotal, encabezados repetidos y registros incompletos:
        # el error clásico de un export que trae una fila "TOTAL" al final.
        for columna in cfg.columnas_obligatorias:
            if columna not in df.columns:
                raise PipelineError(
                    f"'{columna}' figura como columna obligatoria pero no existe en la salida."
                )
        antes = len(df)
        mascara = pd.Series(True, index=df.index)
        for columna in cfg.columnas_obligatorias:
            serie = df[columna]
            vacio = serie.isna() | serie.astype(str).str.strip().isin(["", "nan", "NaT", "<NA>"])
            mascara &= ~vacio
        df = df[mascara]
        if antes - len(df):
            bitacora.append(
                f"Se descartaron {antes - len(df)} filas incompletas "
                f"(sin valor en: {', '.join(cfg.columnas_obligatorias)}). "
                f"Suelen ser filas de subtotal o registros a medio cargar."
            )

    if cfg.eliminar_duplicados:
        antes = len(df)
        df = df.drop_duplicates()
        if antes - len(df):
            bitacora.append(f"Se eliminaron {antes - len(df)} filas duplicadas.")

    for f in cfg.filtros:
        columna, operador, valor = f.get("columna"), f.get("operador", "igual"), f.get("valor")
        if columna not in df.columns:
            raise PipelineError(f"El filtro apunta a la columna '{columna}', que no existe en la salida.")
        antes = len(df)
        serie = df[columna]
        if operador == "igual":
            df = df[serie.astype(str).str.lower() == str(valor).lower()]
        elif operador == "distinto":
            df = df[serie.astype(str).str.lower() != str(valor).lower()]
        elif operador == "en":
            objetivo = [str(v).lower() for v in valor]
            df = df[serie.astype(str).str.lower().isin(objetivo)]
        elif operador == "no_en":
            objetivo = [str(v).lower() for v in valor]
            df = df[~serie.astype(str).str.lower().isin(objetivo)]
        elif operador == "mayor":
            df = df[pd.to_numeric(serie, errors="coerce") > float(valor)]
        elif operador == "menor":
            df = df[pd.to_numeric(serie, errors="coerce") < float(valor)]
        else:
            raise PipelineError(f"Operador de filtro no reconocido: '{operador}'.")
        bitacora.append(f"Filtro {columna} {operador} {valor}: se excluyeron {antes - len(df)} filas.")

    for calc in cfg.columnas_calculadas:
        nombre, expresion = calc.get("nombre"), calc.get("expresion")
        try:
            df[nombre] = df.eval(expresion)
            if calc.get("redondear", True):
                df[nombre] = df[nombre].round(int(calc.get("decimales", 0)))
            bitacora.append(f"Columna calculada '{nombre}' = {expresion}")
        except Exception as e:
            raise PipelineError(f"No se pudo calcular la columna '{nombre}' ({expresion}): {e}") from e

    if cfg.orden.get("columna") in df.columns:
        df = df.sort_values(
            cfg.orden["columna"],
            ascending=not cfg.orden.get("descendente", False),
        )

    df = df.reset_index(drop=True)

    kpis = _calcular_kpis(cfg, df)
    agrupaciones = _calcular_agrupaciones(cfg, df)

    return Resultado(
        datos=df,
        kpis=kpis,
        agrupaciones=agrupaciones,
        bitacora=bitacora,
        filas_entrada=filas_entrada,
        filas_salida=len(df),
        ejecutado_en=datetime.now().strftime("%d-%m-%Y %H:%M"),
    )


def _calcular_kpis(cfg: InformeConfig, df: pd.DataFrame) -> list[dict[str, Any]]:
    salida = []
    for k in cfg.kpis:
        if k.tipo == "conteo":
            valor: float = len(df)
        else:
            if k.columna not in df.columns:
                raise PipelineError(f"El KPI '{k.nombre}' apunta a la columna '{k.columna}', que no existe.")
            serie = df[k.columna]
            if k.tipo == "conteo_unico":
                valor = int(serie.nunique())
            else:
                num = pd.to_numeric(serie, errors="coerce")
                valor = {
                    "suma": num.sum,
                    "promedio": num.mean,
                    "maximo": num.max,
                    "minimo": num.min,
                }[k.tipo]()
                valor = 0.0 if pd.isna(valor) else float(valor)
        salida.append({"nombre": k.nombre, "valor": valor, "formato": k.formato, "tipo": k.tipo})
    return salida


_AGG = {"suma": "sum", "promedio": "mean", "conteo": "count",
        "conteo_unico": "nunique", "maximo": "max", "minimo": "min"}


def _calcular_agrupaciones(cfg: InformeConfig, df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    salida: dict[str, pd.DataFrame] = {}
    for a in cfg.agrupaciones:
        if a.por not in df.columns:
            raise PipelineError(f"La agrupación '{a.nombre}' usa la columna '{a.por}', que no existe.")

        trabajo = df.copy()
        columnas_agg: dict[str, Any] = {}
        renombres: dict[str, str] = {}

        for m in a.metricas:
            col, tipo = m.get("columna"), m.get("tipo", "suma")
            etiqueta = m.get("nombre", f"{tipo} de {col}")
            if tipo not in _AGG:
                raise PipelineError(f"Métrica '{tipo}' no válida en la agrupación '{a.nombre}'.")
            if col not in trabajo.columns:
                raise PipelineError(f"La métrica de '{a.nombre}' usa '{col}', que no existe.")
            if tipo in {"suma", "promedio", "maximo", "minimo"}:
                trabajo[col] = pd.to_numeric(trabajo[col], errors="coerce")
            columnas_agg[col] = _AGG[tipo]
            renombres[col] = etiqueta

        agrupado = trabajo.groupby(a.por, dropna=False).agg(columnas_agg).rename(columns=renombres)
        agrupado = agrupado.reset_index()

        # groupby(dropna=False) conserva el vacío como NaN. En un informe eso
        # debe leerse ("(sin dato)") y además los gráficos exigen etiquetas de
        # texto: un NaN suelto rompía la generación del PDF.
        if agrupado[a.por].isna().any():
            agrupado[a.por] = agrupado[a.por].astype(object).fillna("(sin dato)")

        if a.orden_desc and a.orden_desc in agrupado.columns:
            agrupado = agrupado.sort_values(a.orden_desc, ascending=False)
        if a.top:
            agrupado = agrupado.head(a.top)

        salida[a.nombre] = agrupado.reset_index(drop=True)
    return salida
