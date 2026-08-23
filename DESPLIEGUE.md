# NEXUS web — despliegue en Streamlit Community Cloud

Estado: **listo para desplegar**, con un punto abierto que debe decidir el
propietario (ver más abajo).

---

## Cómo desplegar

1. Subir la rama a GitHub (el repositorio ya es la fuente única de verdad).
2. En https://share.streamlit.io elegir el repositorio `claudio9cl/nexus-informes`.
3. Archivo principal: **`app.py`**.
4. Desplegar.

Streamlit Community Cloud instala solo:

| Archivo | Para qué |
|---|---|
| `requirements.txt` | dependencias de Python |
| `packages.txt` | paquetes del sistema vía apt |

> `packages.txt` contiene **solo** `wkhtmltopdf`, sin comentarios ni líneas en
> blanco de más. Cada línea de ese archivo se entrega tal cual a `apt-get`, y
> una línea de comentario puede hacer fallar la instalación entera. La
> explicación de para qué sirve está aquí, no en el archivo.
| `.streamlit/config.toml` | tope de subida coherente con los límites del código |

## Ejecutar en local

```bash
venv\Scripts\streamlit run app.py
```

---

## PUNTO ABIERTO — wkhtmltopdf

**Esto necesita una decisión del propietario. No lo resuelvo por mi cuenta.**

### El hecho

El motor genera el PDF por dos caminos, y ya elige solo:

- **Camino principal:** HTML + CSS convertido con `wkhtmltopdf`. Es la maqueta
  cuidada, la que hace que el entregable parezca comprado.
- **Camino de respaldo:** ReportLab, sin dependencias externas.

`engine/salida_pdf.py` comprueba `shutil.which("wkhtmltopdf")` y, si no está,
usa el respaldo. **La aplicación no se cae en ningún caso.**

### Lo que está verificado

- Todos los PDF generados hasta hoy —en el CLI y en la web— salieron por el
  **respaldo ReportLab**, porque `wkhtmltopdf` no está instalado en el equipo
  de desarrollo. Son PDF válidos, de 5 y 6 páginas, con gráficos y tablas.
- `packages.txt` pide `wkhtmltopdf`, que es la forma correcta de solicitarlo en
  Streamlit Community Cloud.

### PENDIENTE DE VERIFICAR DURANTE EL DESPLIEGUE REAL

**Si `wkhtmltopdf` funciona realmente en Streamlit Community Cloud.**
Comprobarlo exige un despliegue real: no hay forma honesta de simularlo en
local. El riesgo conocido es que la compilación de `wkhtmltopdf` que traen los
repositorios de Debian puede necesitar un servidor gráfico y fallar en un
contenedor sin pantalla. Puede funcionar o puede no funcionar; afirmar
cualquiera de las dos cosas sin desplegar sería inventar.

### Qué hacer después del primer despliegue

Abrir la aplicación, procesar cualquier archivo y desplegar **«Detalles
técnicos»** bajo los botones de descarga. Ahí aparece la línea
**Generador del PDF**, que no adivina nada: lee los metadatos del PDF recién
producido y dice cuál de los dos generadores lo firmó.

- **`wkhtmltopdf — maqueta HTML + CSS`** → funciona, no hay nada que hacer.
- **`ReportLab — diseño de respaldo`** → `wkhtmltopdf` no está operativo en esa
  plataforma. Entonces hay tres salidas posibles, y **la elección es del
  propietario**, porque afecta al hosting y al coste:
  1. Aceptar el PDF de respaldo. Coste cero, funciona hoy, estética inferior.
  2. Buscar una alternativa de generación de PDF que no necesite navegador.
     Implica trabajo y tocar `engine/salida_pdf.py`, que hoy está congelado.
  3. Mover el hosting a una plataforma donde se controle la imagen del
     contenedor. Implica coste mensual.

No implemento ninguna de las tres sin instrucción expresa.

---

## Segundo punto a vigilar: versión de Python

`requirements.txt` fija `pandas==3.0.5`, que es una versión reciente. Streamlit
Community Cloud permite elegir la versión de Python en la configuración
avanzada del despliegue. Si la instalación falla al construir pandas, hay que
fijar allí **Python 3.11**, que es la versión con la que todo está probado.

---

## Privacidad — cómo está resuelto hoy

- El archivo del visitante se escribe en un temporal y se borra en un `finally`
  (`web/puente.py`), de modo que desaparece incluso si el proceso falla.
- Los informes se generan en una carpeta temporal, se leen a memoria y la
  carpeta se destruye.
- No hay base de datos, ni cuentas, ni registro, ni analítica de uso
  (`gatherUsageStats = false`).
- Nada del visitante sobrevive a la petición.

Esto deja de ser cierto en cuanto se añada el cobro: un pago obliga a conservar
algún comprobante. Ver `web/pago.py`.

---

## Límites del servicio

| Límite | Valor | Dónde |
|---|---|---|
| Tamaño de archivo | 5 MB | `web/limites.py` y `.streamlit/config.toml` |
| Filas | 50.000 | `web/limites.py` |
| Tiempo | 60 s | `web/limites.py` |

El tiempo es una **guarda lógica**: se consulta entre etapas y aborta antes de
generar los informes. No interrumpe una operación de pandas ya iniciada; para
eso haría falta un proceso aparte, que es más complejidad de la que un MVP
justifica. Con el tope de 5 MB y 50.000 filas, el caso realista más lento
medido tarda unos 10 segundos.
