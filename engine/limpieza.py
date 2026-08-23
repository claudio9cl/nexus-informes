"""
Reglas de limpieza y normalización.

Cada regla es una función pura sobre una Serie de pandas. Se aplican en el orden
declarado en la configuración. Añadir una regla nueva = añadir una función aquí
y registrarla en REGLAS. No requiere tocar el resto del motor.
"""
from __future__ import annotations

import re
import unicodedata

import pandas as pd

# --- Reglas de texto -------------------------------------------------------


def espacios(s: pd.Series) -> pd.Series:
    """Quita espacios al inicio/fin y colapsa espacios internos repetidos."""
    return s.astype(str).str.strip().str.replace(r"\s+", " ", regex=True)


# Artículos y preposiciones que en castellano van en minúscula dentro de un nombre,
# salvo que abran la frase. Sin esto "FERRETERIA EL ROBLE" queda como
# "Ferretería EL Roble", que es justo el detalle que delata un informe mal hecho.
_MINUSCULAS = {
    "de", "del", "la", "las", "el", "los", "y", "e", "o", "u",
    "en", "a", "al", "con", "por", "para", "un", "una",
}

# En una RAZÓN SOCIAL el artículo forma parte del nombre y va en mayúscula:
# "Comercial El Arrayán SpA", "Constructora Los Robles Ltda.". Bajarlo a
# minúscula altera la identidad de la empresa. Solo las preposiciones y
# conjunciones se mantienen en minúscula: "Inversiones del Sur SpA".
_MINUSCULAS_RAZON_SOCIAL = {
    "de", "del", "y", "e", "o", "u", "en", "a", "al", "con", "por", "para",
}

# Siglas societarias y técnicas, con su forma canónica.
# La clave es la versión en mayúscula sin puntuación; el valor es cómo debe verse.
_SIGLAS = {
    "SA": "S.A.", "SPA": "SpA", "EIRL": "EIRL", "LTDA": "Ltda.",
    "SAC": "SAC", "SRL": "SRL", "SL": "S.L.", "SAS": "SAS", "CIA": "Cía.",
    "RUT": "RUT", "IVA": "IVA", "SII": "SII", "SEC": "SEC",
    "OT": "OT", "OC": "OC", "NC": "NC",
}


def _formato_titulo(s: pd.Series, minusculas: set[str]) -> pd.Series:
    """Motor común de 'titulo' y 'razon_social'. Solo cambia qué palabras
    interiores se dejan en minúscula."""
    def _t(v: str) -> str:
        palabras = str(v).split()
        salida = []
        for i, p in enumerate(palabras):
            # Se quitan también los puntos interiores para que 's.a.' se
            # reconozca como la sigla SA; si no, quedaba como 'S.a.'.
            desnudo = p.strip(".,;:").replace(".", "")
            if desnudo.upper() in _SIGLAS:
                salida.append(_SIGLAS[desnudo.upper()])
            elif i > 0 and desnudo.lower() in minusculas:
                salida.append(p.lower())
            else:
                # Capitaliza también tras apóstrofo o guion: o'higgins -> O'Higgins
                pieza = p.lower()
                for sep in ("'", "’", "-"):
                    if sep in pieza:
                        pieza = sep.join(
                            t[:1].upper() + t[1:] if t else t for t in pieza.split(sep)
                        )
                salida.append(pieza[:1].upper() + pieza[1:])
        return " ".join(salida)
    return s.astype(str).map(_t)


def titulo(s: pd.Series) -> pd.Series:
    """
    Convierte a Formato Título castellano: respeta siglas societarias,
    mantiene en minúscula los artículos y preposiciones interiores, y
    siempre capitaliza la primera palabra.
    """
    return _formato_titulo(s, _MINUSCULAS)


def razon_social(s: pd.Series) -> pd.Series:
    """
    Formato Título para NOMBRES DE EMPRESA. Igual que 'titulo', pero conserva
    en mayúscula los artículos que forman parte del nombre y deja intactas las
    formas societarias (SpA, Ltda., S.A., EIRL).

    'COMERCIAL EL ARRAYAN SPA' -> 'Comercial El Arrayán SpA' (con acentos vía
    unificar_variantes), no 'Comercial el Arrayán Spa'.

    Úsala en la columna del cliente; 'titulo' sigue siendo la correcta para
    nombres de persona ('Juan de la Cruz').
    """
    return _formato_titulo(s, _MINUSCULAS_RAZON_SOCIAL)


def mayusculas(s: pd.Series) -> pd.Series:
    return s.astype(str).str.upper()


def minusculas(s: pd.Series) -> pd.Series:
    return s.astype(str).str.lower()


def sin_acentos(s: pd.Series) -> pd.Series:
    def _sa(v: str) -> str:
        return "".join(
            c for c in unicodedata.normalize("NFD", str(v))
            if unicodedata.category(c) != "Mn"
        )
    return s.astype(str).map(_sa)


def _clave_normalizada(v: str) -> str:
    """Clave interna para detectar variantes del mismo valor."""
    v = "".join(
        c for c in unicodedata.normalize("NFD", str(v))
        if unicodedata.category(c) != "Mn"
    )
    return re.sub(r"[^a-z0-9]", "", v.lower())


def unificar_variantes(s: pd.Series) -> pd.Series:
    """
    Unifica valores que son el mismo dato escrito distinto.
    'CARLOS DIAZ ', 'carlos díaz' y 'Carlos Díaz' pasan a ser un único valor:
    se adopta como canónica la variante más frecuente del grupo.

    Esta es la regla que más valor comercial aporta: es el error clásico que
    rompe cualquier informe hecho a mano.
    """
    s = s.astype(str)
    limpio = s.str.strip().str.replace(r"\s+", " ", regex=True)
    claves = limpio.map(_clave_normalizada)

    def _tiene_acentos(v: str) -> int:
        return sum(
            1 for c in unicodedata.normalize("NFD", str(v))
            if unicodedata.category(c) == "Mn"
        )

    canonico: dict[str, str] = {}
    for clave, grupo in limpio.groupby(claves):
        if not clave:
            continue
        conteos = grupo.value_counts()
        # Criterio: primero la variante con más acentos (conserva información
        # que las otras perdieron), y a igualdad de acentos, la más frecuente.
        canonico[clave] = max(
            conteos.index,
            key=lambda v: (_tiene_acentos(v), conteos[v]),
        )

    return pd.Series(
        [canonico.get(k, v) for k, v in zip(claves, limpio)],
        index=s.index,
    )


def aplicar_sinonimos(s: pd.Series, mapa: dict[str, str]) -> pd.Series:
    """
    Unifica valores que 'unificar_variantes' no puede adivinar porque no son
    la misma cadena escrita distinto, sino dos nombres distintos para lo mismo:
    'Región Metropolitana' y 'Metropolitana', 'VIII Región' y 'Biobío'.

    El diccionario vive en la configuración del cliente, no en el motor, así
    que cada cliente declara los suyos sin tocar código. La comparación ignora
    mayúsculas, acentos y puntuación: basta declarar el sinónimo una vez.
    """
    if not mapa:
        return s
    equivalencias = {_clave_normalizada(k): v for k, v in mapa.items()}

    def _r(v):
        if pd.isna(v):
            return v
        return equivalencias.get(_clave_normalizada(v), v)

    return s.map(_r)


# --- Conversión de tipos ---------------------------------------------------

_RE_NO_NUMERO = re.compile(r"[^\d,.\-]")


def a_numero(s: pd.Series) -> pd.Series:
    """
    Convierte texto a número tolerando los formatos reales de un export:
    '$ 142.400', ' 8.900 ', '1,234.56', '2450'.
    Interpreta correctamente el punto como separador de miles (formato chileno).
    """
    def _n(v):
        if pd.isna(v):
            return pd.NA
        t = _RE_NO_NUMERO.sub("", str(v)).strip()
        if not t or t in {"-", ".", ","}:
            return pd.NA

        tiene_coma, tiene_punto = "," in t, "." in t
        if tiene_coma and tiene_punto:
            # El separador decimal es el que aparece más a la derecha
            if t.rfind(",") > t.rfind("."):
                t = t.replace(".", "").replace(",", ".")
            else:
                t = t.replace(",", "")
        elif tiene_coma:
            # Coma con 1-2 decimales = decimal; si no, separador de miles
            t = t.replace(",", ".") if len(t.split(",")[-1]) <= 2 else t.replace(",", "")
        elif tiene_punto:
            partes = t.split(".")
            # '8.900' y '1.234.567' son miles; '12.5' es decimal
            if len(partes) > 2 or len(partes[-1]) == 3:
                t = t.replace(".", "")
        try:
            return float(t)
        except ValueError:
            return pd.NA

    return pd.to_numeric(s.map(_n), errors="coerce")


def a_entero(s: pd.Series) -> pd.Series:
    return a_numero(s).round().astype("Int64")


def a_fecha(s: pd.Series) -> pd.Series:
    """
    Convierte a fecha probando los formatos habituales de un export chileno.
    Prioriza día/mes/año, que es el formato local.
    """
    limpio = s.astype(str).str.strip()
    formatos = ["%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%y", "%d-%m-%y", "%m/%d/%Y"]

    resultado = pd.Series(pd.NaT, index=s.index, dtype="datetime64[ns]")
    for fmt in formatos:
        faltan = resultado.isna()
        if not faltan.any():
            break
        intento = pd.to_datetime(limpio[faltan], format=fmt, errors="coerce")
        resultado.loc[faltan] = intento
    return resultado


REGLAS = {
    "espacios": espacios,
    "titulo": titulo,
    "razon_social": razon_social,
    "mayusculas": mayusculas,
    "minusculas": minusculas,
    "sin_acentos": sin_acentos,
    "unificar_variantes": unificar_variantes,
}

CONVERSORES = {
    "numero": a_numero,
    "entero": a_entero,
    "fecha": a_fecha,
    "texto": lambda s: s.astype(str).str.strip(),
}
