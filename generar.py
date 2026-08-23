#!/usr/bin/env python3
"""
NEXUS — Generador de informes automatizados.

Uso:
    python generar.py configs/ventas_mensual.yml
    python generar.py configs/ventas_mensual.yml --archivo datos/otro_mes.csv
    python generar.py configs/ventas_mensual.yml --salida entregas/cliente_x

El mismo motor sirve a cualquier cliente. Lo único que cambia es el .yml.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from engine import ConfigError, PipelineError, cargar_config, ejecutar
from engine import salida_excel, salida_pdf


def main() -> int:
    p = argparse.ArgumentParser(description="Genera un informe automatizado desde una configuración.")
    p.add_argument("config", help="Ruta al archivo .yml de configuración")
    p.add_argument("--archivo", help="Archivo de datos (sobrescribe el de la configuración)")
    p.add_argument("--salida", default="salida", help="Carpeta de salida (por defecto: salida)")
    p.add_argument("--solo-excel", action="store_true")
    p.add_argument("--solo-pdf", action="store_true")
    args = p.parse_args()

    inicio = time.time()

    try:
        cfg = cargar_config(args.config)
    except ConfigError as e:
        print(f"\n  ERROR DE CONFIGURACIÓN\n  {e}\n", file=sys.stderr)
        return 2

    print(f"\n  {cfg.titulo}")
    print(f"  Cliente: {cfg.cliente}")
    print("  " + "-" * 58)

    try:
        res = ejecutar(cfg, args.archivo)
    except PipelineError as e:
        print(f"\n  ERROR DE PROCESO\n  {e}\n", file=sys.stderr)
        return 3

    for linea in res.bitacora:
        print(f"  · {linea}")

    print("  " + "-" * 58)
    for k in res.kpis:
        print(f"  {k['nombre']:.<40} {k['valor']:>16,.0f}".replace(",", "."))

    carpeta = Path(args.salida)
    generados: list[Path] = []

    hacer_excel = cfg.generar_excel and not args.solo_pdf
    hacer_pdf = cfg.generar_pdf and not args.solo_excel

    if hacer_excel:
        destino = carpeta / f"{cfg.nombre_base}.xlsx"
        generados.append(salida_excel.generar(cfg, res, destino))
    if hacer_pdf:
        destino = carpeta / f"{cfg.nombre_base}.pdf"
        generados.append(salida_pdf.generar(cfg, res, destino))

    print("  " + "-" * 58)
    for g in generados:
        kb = g.stat().st_size / 1024
        print(f"  Generado: {g}  ({kb:,.0f} KB)".replace(",", "."))
    print(f"  Tiempo: {time.time() - inicio:.1f} s\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
