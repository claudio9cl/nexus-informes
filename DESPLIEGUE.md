# NEXUS web — despliegue en Streamlit Community Cloud

Estado: **desplegado** en https://nexus-informes.streamlit.app/
Repositorio `claudio9cl/nexus-informes`, rama `mvp-web`, módulo `app.py`.

---

## Configuración del despliegue

| Ajuste | Valor | Por qué |
|---|---|---|
| Rama | `mvp-web` | `master` queda en el baseline del motor |
| Main file path | `app.py` | entrada de Streamlit |
| Python | **3.11** | la plataforma ofrece 3.14 por defecto; todo está probado en 3.11 |
| `requirements.txt` | 6 pines exactos | mismo entorno que valida el QA |
| `.streamlit/config.toml` | `maxUploadSize = 5` | coherente con `web/limites.py` |

**No hay `packages.txt`, y no debe volver a haberlo con `wkhtmltopdf` dentro.**
El motivo está en la sección siguiente.

`requirements.txt` se mantiene en **solo ASCII**: `pip` puede leerlo con la
codificación del sistema, y un contenedor con locale ASCII fallaría al
decodificar acentos.

## Ejecutar en local

```bash
venv\Scripts\streamlit run app.py
```

---

## RESUELTO — `wkhtmltopdf` no existe en Streamlit Community Cloud

**Verificado en el despliegue real del 23-08-2026, no supuesto.** El log de
construcción dice:

```
Package wkhtmltopdf is not available, but is referred to by another package.
E: Package 'wkhtmltopdf' has no installation candidate
❗️ installer returned a non-zero exit code
```

La plataforma corre sobre **Debian trixie (Debian 13)**, de cuyos repositorios
se retiró `wkhtmltopdf`. No es un problema de configuración ni de sintaxis del
archivo: el paquete no se puede instalar ahí.

Y el fallo **abortaba el despliegue entero**. `apt` se ejecuta antes que `pip`,
así que su código de salida distinto de cero detenía la construcción antes de
instalar una sola dependencia de Python: la aplicación nunca llegaba a arrancar.
Un binario declarado OPCIONAL en el código resultaba obligatorio en el
despliegue. Por eso `packages.txt` se eliminó.

### Consecuencia

El motor comprueba `shutil.which("wkhtmltopdf")` y, al no encontrarlo, genera el
PDF con **ReportLab**. Es exactamente lo que venía ocurriendo en todas las
pruebas desde el principio —el equipo de desarrollo tampoco lo tiene—, y los
PDF resultantes son válidos, de 5 y 6 páginas, con gráficos y tablas.

Para confirmarlo en cualquier momento sin adivinar: procesar un archivo en la
aplicación y abrir **«Detalles técnicos»** bajo los botones de descarga. La
línea **Generador del PDF** lee los metadatos del PDF recién producido y dice
cuál de los dos lo firmó.

### Si algún día se quiere el PDF con maqueta HTML

Tres salidas posibles. **La elección es del propietario**, porque afectan a
trabajo, hosting y coste:

1. Quedarse con ReportLab. Coste cero. Es lo que hay hoy.
2. Cambiar a un generador de PDF que no necesite navegador. Implica tocar
   `engine/salida_pdf.py`, hoy congelado y validado con QA 18/18.
3. Mover el hosting a una plataforma donde se controle la imagen del contenedor
   y se pueda instalar el binario a mano. Implica coste mensual.

No se implementa ninguna sin instrucción expresa.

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
