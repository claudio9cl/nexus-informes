# NEXUS — Instalación y ejecución en Windows

Instrucciones mínimas para dejar NEXUS funcionando en cualquier PC con Windows 10 u 11.

---

## 1. Requisito único

**Python 3.11 o superior** — https://www.python.org/downloads/

Durante la instalación marcar la casilla **"Add Python to PATH"**. Es el único paso que
suele olvidarse y el único que hace fallar todo lo demás.

Para comprobar que quedó instalado, abrir *Símbolo del sistema* y escribir:

```bash
python --version
```

---

## 2. Instalación (una sola vez)

Copiar la carpeta `nexus-informes` completa al PC de destino y hacer **doble clic** en:

```
EJECUTAR_DEMO.bat
```

La primera vez el archivo crea el entorno virtual (`venv`) e instala las dependencias
por su cuenta. Demora entre 1 y 3 minutos según la conexión. Las veces siguientes
arranca de inmediato.

> La carpeta `venv` **no se copia entre PCs**. Si viene incluida, borrarla antes:
> el `.bat` la vuelve a crear correctamente en la máquina nueva.

### Instalación manual (equivalente, si se prefiere la consola)

```bash
py -3.11 -m venv venv
```

```bash
venv\Scripts\python -m pip install -r requirements.txt
```

---

## 3. Ejecutar la demostración

**Doble clic en `EJECUTAR_DEMO.bat`.**

Genera los dos informes de ejemplo y abre la carpeta `salida` con los resultados:

| Archivo | Contenido |
|---|---|
| `informe_mensual_de_ventas.xlsx` | Excel limpio: resumen, datos, agrupaciones, bitácora |
| `informe_mensual_de_ventas.pdf` | PDF ejecutivo con KPIs, gráficos, detalle y bitácora |
| `control_de_horas_por_obra.xlsx` | Ídem, caso construcción |
| `control_de_horas_por_obra.pdf` | Ídem, caso construcción |

---

## 4. Ejecutar con datos de un cliente

```bash
venv\Scripts\python generar.py configs\ventas_mensual.yml --archivo "C:\ruta\export_del_cliente.csv"
```

Opciones disponibles:

| Opción | Para qué sirve |
|---|---|
| `--archivo RUTA` | Usa otro archivo de datos en vez del indicado en el `.yml` |
| `--salida CARPETA` | Deja los entregables en otra carpeta (por defecto `salida`) |
| `--solo-excel` | Genera únicamente el Excel |
| `--solo-pdf` | Genera únicamente el PDF |

Para un cliente nuevo se copia un `.yml` de `configs\`, se cambian los nombres de
columna por los que usa su export y se ejecuta. **El motor no se toca nunca.**

---

## 5. PDF: dos calidades posibles

El PDF se genera siempre, con o sin programas adicionales:

- **Sin nada extra** (situación por defecto): el PDF se arma con ReportLab e incluye
  portada, KPIs, gráficos de barras, tablas por agrupación, detalle y bitácora.
- **Con `wkhtmltopdf` instalado** y disponible en el PATH: el mismo informe se arma
  desde HTML + CSS. Es **opcional** — se descarga de https://wkhtmltopdf.org/downloads.html

No hace falta instalarlo para demostrar el producto.

---

## 6. Si algo falla

| Síntoma | Causa y solución |
|---|---|
| `'python' no se reconoce...` | Python no está en el PATH. Reinstalar marcando "Add Python to PATH". |
| El `.bat` se cierra al instante | Abrirlo desde *Símbolo del sistema* para leer el error. |
| `ModuleNotFoundError: No module named 'yaml'` | Se ejecutó con el Python del sistema en vez del `venv`. Usar siempre `venv\Scripts\python`. |
| Falla la instalación de dependencias | Sin conexión o proxy corporativo. Reintentar conectado. |
| `No se encontró el archivo de entrada` | La ruta de `--archivo` o la del `.yml` está mal escrita. |

---

## 7. Qué se puede borrar sin miedo

- `venv\` → se regenera con el `.bat`.
- `salida\` → se regenera en cada ejecución.
- `engine\__pycache__\` → caché de Python.

Lo que **no** se toca: `engine\`, `configs\`, `generar.py`, `requirements.txt`.
