"""
Genera datos de demostración realistas y SUCIOS.
Simula una exportación típica de un sistema de ventas: columnas inconsistentes,
fechas en varios formatos, montos como texto, duplicados, espacios, mayúsculas mezcladas.
Datos 100% ficticios.
"""
import csv
import random

random.seed(20260820)

VENDEDORES = ["  Ana Rojas", "ana rojas", "Carlos Díaz", "CARLOS DIAZ  ",
              "Marcela Soto", "marcela soto ", "Jorge Fuentes", "Pedro Alarcón"]
CATEGORIAS = ["Materiales  ", "materiales", "MATERIALES", "Herramientas",
              "herramientas ", "Servicios", "servicios", "Iluminación", "iluminacion"]
REGIONES = ["Metropolitana", "metropolitana", "Valparaíso", "VALPARAISO",
            "Biobío", "biobio", "Antofagasta", "O'Higgins"]
CLIENTES = ["Constructora Andes Ltda.", "constructora andes ltda",
            "Ferretería El Roble", "FERRETERIA EL ROBLE",
            "Servicios Eléctricos Norte SpA", "Inmobiliaria Cordillera",
            "Taller Mecánico Ruiz", "Comercial Pacífico Ltda.",
            "Instalaciones García EIRL", "Obras Civiles del Sur SA"]

def fecha_sucia(dia, mes, anio):
    formatos = [
        f"{dia:02d}/{mes:02d}/{anio}",
        f"{anio}-{mes:02d}-{dia:02d}",
        f"{dia}-{mes}-{anio}",
        f"{dia:02d}/{mes:02d}/{str(anio)[2:]}",
    ]
    return random.choice(formatos)

def monto_sucio(valor):
    formatos = [
        f"{valor}",
        f"$ {valor:,}".replace(",", "."),
        f"{valor:,}".replace(",", "."),
        f" {valor} ",
        f"$ {valor}",
    ]
    return random.choice(formatos)

filas = []
n_id = 1000
for _ in range(180):
    n_id += 1
    dia = random.randint(1, 31)
    mes = 8
    cantidad = random.randint(1, 40)
    precio = random.choice([4990, 12500, 8900, 34990, 156000, 2450, 89900, 19990, 7500, 245000])
    total = cantidad * precio
    filas.append({
        "N Documento": f"F-{n_id}",
        "fecha ": fecha_sucia(min(dia, 31), mes, 2026),
        "Cliente": random.choice(CLIENTES),
        "vendedor": random.choice(VENDEDORES),
        "Categoria": random.choice(CATEGORIAS),
        "REGION": random.choice(REGIONES),
        "Cantidad": random.choice([str(cantidad), f" {cantidad}", f"{cantidad} "]),
        "Precio Unitario": monto_sucio(precio),
        "Total Neto": monto_sucio(total),
        "Estado": random.choice(["Pagado", "pagado", "PAGADO", "Pendiente", "pendiente", "Anulado"]),
    })

# Duplicados exactos (error típico de exportación)
for _ in range(8):
    filas.append(dict(random.choice(filas)))

# Filas basura típicas de un export real
filas.append({k: "" for k in filas[0]})
filas.append({**{k: "" for k in filas[0]}, "N Documento": "TOTAL", "Total Neto": "999999"})

random.shuffle(filas)

ruta = "/home/claude/nexus-informes/demo/ventas_agosto_2026.csv"
with open(ruta, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=list(filas[0].keys()))
    w.writeheader()
    w.writerows(filas)

print(f"Generado: {ruta}  ({len(filas)} filas)")
