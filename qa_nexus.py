#!/usr/bin/env python3
"""
QA de NEXUS — comprueba que los defectos detectados en la prueba real
siguen corregidos. No modifica nada: crea sus datos en una carpeta temporal.

    python qa_nexus.py
"""
from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

import pandas as pd

from engine import cargar_config, ejecutar
from engine.limpieza import razon_social, titulo, aplicar_sinonimos

FALLOS: list[str] = []


def verificar(nombre: str, condicion: bool, detalle: str = "") -> None:
    marca = "OK  " if condicion else "FALLA"
    print(f"  [{marca}] {nombre}" + (f"  → {detalle}" if detalle else ""))
    if not condicion:
        FALLOS.append(nombre)


CSV_SUCIO = """Documento,Fecha,Cliente,Vendedor,Region,Monto
1001,01-08-2026,COMERCIAL EL ARRAYAN SPA,Juan de la Cruz,Región Metropolitana,$ 120.000
1002,02/08/26,constructora los robles ltda.,JUAN DE LA CRUZ,Metropolitana,80000
1003,2026-08-03,,Ana Pérez,RM,45.000
1004,04-8-26,Industrias Mapocho SpA,,Biobío,12500
1005,05-08-2026,Industrias  Mapocho  SpA,Ana  Perez,,30000
1005,05-08-2026,Industrias  Mapocho  SpA,Ana  Perez,,30000
1006,06-08-2026,Ferreteria Central S.A.,Ana Pérez,Maule,sin dato
TOTAL,,,,,
,,,,,
"""

YML = """
cliente: "QA"
titulo: "QA NEXUS"
entrada: {archivo: "%(csv)s"}
columnas:
  - {origen: "Documento", destino: "Documento", tipo: texto, limpiar: [espacios, mayusculas]}
  - {origen: "Fecha", destino: "Fecha", tipo: fecha}
  - origen: "Cliente"
    destino: "Cliente"
    tipo: texto
    limpiar: [espacios, razon_social, unificar_variantes]
  - {origen: "Vendedor", destino: "Vendedor", tipo: texto, limpiar: [espacios, titulo, unificar_variantes]}
  - origen: "Region"
    destino: "Región"
    tipo: texto
    limpiar: [espacios, titulo, unificar_variantes]
    sinonimos: {"Región Metropolitana": "Metropolitana", "RM": "Metropolitana"}
  - {origen: "Monto", destino: "Monto", tipo: numero}
columnas_obligatorias: ["Fecha", "Cliente", "Monto"]
kpis:
  - {nombre: "Total", tipo: suma, columna: "Monto"}
agrupaciones:
  - nombre: "Por Región"
    por: "Región"
    metricas: [{columna: "Monto", tipo: suma, nombre: "Monto"}]
salida: {excel: true, pdf: true}
"""


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="nexus_qa_"))
    try:
        csv = tmp / "sucio.csv"
        csv.write_text(CSV_SUCIO, encoding="utf-8")
        yml = tmp / "qa.yml"
        yml.write_text(YML % {"csv": csv.as_posix()}, encoding="utf-8")

        res = ejecutar(cargar_config(yml))
        d = res.datos

        print("\n1. SINÓNIMOS (regiones)")
        regiones = sorted(d["Región"].dropna().unique())
        verificar("'Región Metropolitana' y 'RM' se unifican con 'Metropolitana'",
                  "Metropolitana" in regiones and "Región Metropolitana" not in regiones,
                  f"regiones = {regiones}")
        verificar("el sinónimo queda registrado en la bitácora",
                  any("sinónimos" in b for b in res.bitacora))
        s = pd.Series(["Región Metropolitana", "region metropolitana", "REGIÓN METROPOLITANA", "Maule"])
        verificar("la comparación ignora mayúsculas y acentos",
                  list(aplicar_sinonimos(s, {"Región Metropolitana": "Metropolitana"}))
                  == ["Metropolitana"] * 3 + ["Maule"])

        print("\n2. RAZONES SOCIALES")
        emp = pd.Series(["COMERCIAL EL ARRAYAN SPA", "constructora los robles ltda.",
                         "inversiones del sur spa", "ferreteria central s.a.", "servicios y cia eirl"])
        obtenido = list(razon_social(emp))
        esperado = ["Comercial El Arrayan SpA", "Constructora Los Robles Ltda.",
                    "Inversiones del Sur SpA", "Ferreteria Central S.A.", "Servicios y Cía. EIRL"]
        verificar("los artículos del nombre se conservan en mayúscula",
                  obtenido == esperado, f"{obtenido}")
        verificar("las formas societarias quedan canónicas (SpA/Ltda./S.A./EIRL)",
                  all(any(sig in v for sig in ("SpA", "Ltda.", "S.A.", "EIRL")) for v in obtenido))
        verificar("'titulo' NO cambió: sigue sirviendo para nombres de persona",
                  list(titulo(pd.Series(["JUAN DE LA CRUZ"]))) == ["Juan de la Cruz"])
        verificar("el cliente sale con su identidad intacta",
                  "Comercial El Arrayán SpA" in list(d["Cliente"])
                  or "Comercial El Arrayan SpA" in list(d["Cliente"]),
                  f"{sorted(d['Cliente'].unique())}")

        print("\n3. BUG 1 — el vacío ya no se convierte en el texto 'Nan'")
        restos = int(d.apply(lambda c: c.astype(str).str.strip().str.lower()
                             .isin(["nan", "nat", "<na>", "none"]).sum()).sum())
        verificar("cero literales 'Nan' en la salida", restos == 0, f"{restos} encontrados")
        verificar("la fila sin Cliente se descarta (columnas_obligatorias funciona)",
                  "1003" not in list(d["Documento"]))
        verificar("la fila sin Vendedor se conserva con la celda vacía",
                  "1004" in list(d["Documento"]) and bool(d.loc[d["Documento"] == "1004", "Vendedor"].isna().all()))
        verificar("la fila TOTAL y la fila vacía se descartan",
                  "TOTAL" not in list(d["Documento"]))
        verificar("el duplicado exacto se elimina",
                  list(d["Documento"]).count("1005") == 1)
        verificar("la bitácora no infla correcciones con celdas vacías",
                  not any("'Documento': regla" in b for b in res.bitacora))
        verificar("una celda vacía NO se reporta como valor ilegible",
                  not any("Fecha': 1 valores no se pudieron" in b for b in res.bitacora))
        verificar("un valor realmente ilegible SÍ se reporta ('sin dato' en Monto)",
                  any("Monto" in b and "no se pudieron interpretar" in b for b in res.bitacora),
                  next((b for b in res.bitacora if "no se pudieron interpretar" in b), "—"))

        print("\n4. BUG 2 — el PDF resiste datos incompletos")
        g = res.agrupaciones["Por Región"]
        verificar("el grupo vacío se etiqueta '(sin dato)'",
                  "(sin dato)" in list(g["Región"]), f"{list(g['Región'])}")
        verificar("ninguna etiqueta de grupo es NaN",
                  not g["Región"].isna().any())
        from engine import salida_excel, salida_pdf
        cfg = cargar_config(yml)
        x = salida_excel.generar(cfg, res, tmp / "qa.xlsx")
        p = salida_pdf.generar(cfg, res, tmp / "qa.pdf")
        verificar("el Excel se genera con datos incompletos", x.exists() and x.stat().st_size > 5000)
        verificar("el PDF se genera con datos incompletos (antes: TypeError)",
                  p.exists() and p.read_bytes().startswith(b"%PDF"))

        print("\n" + "-" * 62)
        if FALLOS:
            print(f"  QA CON FALLOS: {len(FALLOS)}")
            for f in FALLOS:
                print(f"    · {f}")
            return 1
        print("  QA COMPLETO: todas las comprobaciones pasaron.")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
