# Estados financieros con Flask

Aplicación para registrar estados financieros, leerlos (captura o importación de Excel/CSV),
interpretarlos con razones financieras y generar diagramas de Sankey interactivos.

## Instalación

```bash
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # macOS / Linux
pip install -r requirements.txt
python app.py
```

Abre http://127.0.0.1:5000. En la primera pantalla puedes pulsar **Cargar empresa de ejemplo**.

## Qué hace

- **Empresas y periodos**: varias empresas, cada una con periodos anuales, trimestrales o mensuales.
  El giro (comercio, restaurante, producción, servicios) ajusta las referencias de márgenes.
- **Captura** del estado de resultados y del balance general, con aviso en vivo si el balance no cuadra.
- **Importación** desde `.xlsx` o `.csv`: reconoce nombres de cuenta comunes («Caja y bancos»,
  «Costo de lo vendido», «ISR»…) y muestra qué renglones reconoció y cuáles ignoró.
  Descarga la plantilla desde el menú.
- **Interpretación**: razones de rentabilidad, liquidez, endeudamiento y eficiencia, cada una con
  semáforo, fórmula y explicación en lenguaje claro; lectura general con fortalezas y alertas.
- **Análisis vertical y horizontal** contra el periodo anterior del mismo tipo.
- **Diagramas de Sankey** (Plotly):
  - *Resultados*: Ventas → costo de ventas / utilidad bruta → gastos / utilidad de operación →
    intereses, otros gastos, ISR / utilidad neta. Las pérdidas aparecen como un nodo rojo que entra al flujo.
  - *Balance*: pasivos y capital (de dónde viene el dinero) → activo total → en qué está invertido.
  Se pueden descargar como PNG con el botón de la cámara.
- **Tendencia** entre periodos y **exportación a Excel** del análisis.

## Estructura

```
app.py          Rutas, modelos (SQLite) e importación/exportación
finanzas.py     Catálogo de cuentas, totales, razones, interpretación y Sankey (sin Flask)
templates/      Vistas HTML (Jinja)
static/         Estilos
```

## Personalizar

- **Cuentas**: edita la lista `CUENTAS` en `finanzas.py`. Agregar alias mejora la importación.
  Si agregas una cuenta nueva, borra `finanzas.db` (o migra la tabla) para que se cree la columna.
- **Referencias de semáforos**: `GIROS` (márgenes) y los umbrales en la función `razones()`.
- **Producción**: define la variable de entorno `SECRET_KEY` y ejecuta con un servidor WSGI
  (por ejemplo `waitress-serve --port=8000 app:app`). La app no tiene usuarios ni contraseñas;
  no la expongas a internet sin agregar autenticación.

Las referencias son orientativas y no sustituyen la opinión de un contador público.
