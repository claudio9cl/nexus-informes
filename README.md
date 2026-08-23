# NEXUS — Motor de Informes Automatizados

Convierte un archivo Excel o CSV desordenado en un **Excel limpio y profesional + un PDF ejecutivo**, siguiendo una configuración escrita una sola vez.

**La idea completa en una frase:** el motor no se toca nunca; para cada cliente nuevo se escribe un archivo `.yml`.

---

## Instalación

```bash
pip install pandas openpyxl pyyaml matplotlib reportlab
```

Opcional pero recomendado: `wkhtmltopdf` para los PDF con diseño.
Si no está, el sistema genera igualmente un PDF simple con ReportLab — nunca falla del todo.

## Uso

```bash
python generar.py configs/ventas_mensual.yml
python generar.py configs/ventas_mensual.yml --archivo datos/septiembre.csv
python generar.py configs/ventas_mensual.yml --salida entregas/cliente_x
python generar.py configs/ventas_mensual.yml --solo-pdf
```

## Estructura

```
nexus-informes/
├── generar.py              punto de entrada
├── engine/
│   ├── config.py           carga y valida el .yml
│   ├── limpieza.py         reglas de normalización
│   ├── pipeline.py         orquestador: leer → limpiar → filtrar → calcular
│   ├── salida_excel.py     Excel profesional multi-hoja
│   └── salida_pdf.py       PDF ejecutivo con gráficos
├── configs/                una configuración por cliente/informe
├── demo/                   datos de demostración (ficticios)
└── salida/                 archivos generados
```

---

## Qué hace exactamente

**Limpieza automática**

| Regla | Qué corrige |
|---|---|
| `espacios` | espacios sobrantes al inicio, al final y repetidos |
| `titulo` | Formato Título castellano: respeta siglas (`SpA`, `EIRL`, `S.A.`), deja en minúscula artículos interiores (`del`, `la`), capitaliza tras apóstrofo (`O'Higgins`). **Para nombres de persona** |
| `razon_social` | Igual que `titulo`, pero **para nombres de empresa**: conserva el artículo que forma parte del nombre (`Comercial El Arrayán SpA`, no `Comercial el Arrayán`) y deja canónica la forma societaria. Solo baja preposiciones: `Inversiones del Sur SpA` |
| `mayusculas` / `minusculas` | forzar caja |
| `sin_acentos` | normaliza a ASCII |
| `unificar_variantes` | **la más valiosa.** Detecta que `CARLOS DIAZ `, `carlos díaz` y `Carlos Díaz` son la misma persona y los unifica. Prefiere la variante con acentos, porque conserva más información |

Y `sinonimos`, que no es una regla sino una opción de la columna: unifica lo que `unificar_variantes` no puede adivinar porque **no es la misma cadena escrita distinto, sino dos nombres para lo mismo** (`Región Metropolitana` / `RM` / `Metropolitana`). El diccionario vive en el `.yml` del cliente; la comparación ignora mayúsculas, acentos y puntuación.

**Conversión de tipos tolerante.** Interpreta `$ 142.400`, ` 8.900 `, `1,234.56` como números y `24-8-2026`, `06/08/26`, `2026-08-24` como fechas. Es el formato real de un export, no el ideal.

**Limpieza estructural.** Elimina filas vacías, duplicados y —importante— filas de subtotal tipo `TOTAL` al final del archivo, mediante `columnas_obligatorias`.

**Salidas.** Excel con hojas *Resumen*, *Datos*, una por agrupación y *Bitácora*; los totales van como **fórmulas `=SUM()`**, no como valores fijos, para que el archivo recalcule si el cliente edita. Y un PDF con portada de indicadores, gráficos y detalle.

**Bitácora.** Registro de todo lo que se corrigió. Es lo que se le muestra al cliente para justificar el precio: no ve un archivo bonito, ve *qué estaba mal en el suyo*.

---

## Configuración

```yaml
cliente: "Nombre del cliente"
titulo: "Informe Mensual de Ventas"

entrada:
  archivo: "datos/ventas.csv"

columnas:
  - origen: "Total Neto"        # nombre en el archivo del cliente
    destino: "Total Neto"       # nombre en el informe
    tipo: numero                # texto | numero | entero | fecha
    formato: "$#,##0"
    limpiar: [espacios, titulo, unificar_variantes]
                                # reglas: espacios | titulo | razon_social
                                #         mayusculas | minusculas | sin_acentos
                                #         unificar_variantes
    sinonimos:                  # opcional: dos nombres para lo mismo
      "Región Metropolitana": "Metropolitana"

columnas_obligatorias: ["Fecha", "Cliente"]

filtros:
  - {columna: "Estado", operador: distinto, valor: "Anulado"}
    # operadores: igual | distinto | en | no_en | mayor | menor

columnas_calculadas:
  - {nombre: "IVA", expresion: "`Total Neto` * 0.19", formato: "$#,##0"}

kpis:
  - {nombre: "Venta total", tipo: suma, columna: "Total Neto", formato: "$#,##0"}
    # tipos: suma | promedio | conteo | conteo_unico | maximo | minimo

agrupaciones:
  - nombre: "Ventas por Vendedor"
    por: "Vendedor"
    orden_desc: "Venta neta"
    top: 10
    metricas:
      - {columna: "Total Neto", tipo: suma, nombre: "Venta neta"}

marca:
  color_primario: "1F3864"
  color_secundario: "2E75B6"
```

Los nombres en `origen` toleran diferencias de espacios y mayúsculas: `"fecha "` encuentra la columna `"Fecha"`.

---

## Dos ejemplos incluidos

```bash
python generar.py configs/ventas_mensual.yml    # informe comercial
python generar.py configs/horas_obra.yml        # control de horas de obra
```

Datos distintos, informes distintos, **cero líneas de código diferentes**. Ese es el argumento de venta y también la razón por la que el segundo encargo de un cliente cuesta menos trabajo que el primero.

---

## Cómo se atiende a un cliente nuevo

1. Copiar el `.yml` más parecido.
2. Ajustar los nombres de `origen` a los del archivo del cliente.
3. Ejecutar y revisar la bitácora.
4. Entregar.

Sin tocar el motor. Si un cliente necesita algo que el motor no hace, se añade **una regla nueva en `limpieza.py`** y queda disponible para todos los clientes siguientes — el sistema mejora con cada encargo.

---

## Errores

Los mensajes están escritos para que los entienda quien opera, no solo quien programa:

```
ERROR DE PROCESO
Faltan columnas en el archivo de entrada: 'Total Neto'.
Columnas disponibles: N Documento, fecha, Cliente, Monto, Estado
```

Códigos de salida: `0` correcto · `2` error de configuración · `3` error de proceso. Útil para programar la ejecución automática.

---

## Límites conocidos (deliberados)

Sin interfaz web, sin multiusuario, sin login, sin pagos, sin scraping. La arquitectura los permite después —el motor es una biblioteca con una CLI encima, no un script— pero no forman parte de esta versión.

Los datos de `demo/` son ficticios y generados por `demo/generar_datos_demo.py`.
