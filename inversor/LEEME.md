# Sistema de análisis fundamental automático

Descarga cada semana los datos financieros de unas 900 empresas de EE. UU. y Europa (más algunas del resto del
mundo), los puntúa con un criterio fundamental y los muestra en un dashboard donde puedes cambiar los pesos y
filtrar. Todo con servicios gratuitos y sin instalar nada en tu ordenador.

## Cómo ponerlo en marcha (unos 20 minutos, una sola vez)

### Paso 1. Cuenta de GitHub
1. Entra en https://github.com y pulsa **Sign up**. Crea la cuenta gratuita.

### Paso 2. Crear el repositorio y subir los archivos
1. Pulsa el **+** de arriba a la derecha → **New repository**.
2. Nombre: `inversor-fundamental`. Márcalo como **Public** (es lo más sencillo para el paso 4; los datos
   son públicos de todas formas). Pulsa **Create repository**.
3. Pulsa **uploading an existing file**. Descomprime el .zip que te he dado y arrastra **todo su contenido**
   (carpetas `core`, `pipeline`, `data`, `tests`, `tools` y los archivos sueltos) a la ventana. Pulsa **Commit changes**.

### Paso 3. Activar la actualización automática
GitHub no siempre sube las carpetas que empiezan por punto, así que este archivo se crea a mano:
1. En tu repositorio pulsa **Add file → Create new file**.
2. En el nombre escribe exactamente: `.github/workflows/actualizar.yml` (al escribir las barras se crean las carpetas).
3. Abre en tu ordenador el archivo `workflow_actualizar.yml` del .zip, copia todo su contenido y pégalo.
4. Pulsa **Commit changes**.
5. Ve a la pestaña **Actions**. Si te pide activarlas, acepta. Pulsa **Actualizar datos → Run workflow**
   (botón verde). La primera ejecución tarda entre 30 y 90 minutos.
   Cuando termine con un ✓ verde, los datos reales estarán en la carpeta `data`.
   A partir de ahí se repetirá sola cada lunes.

### Paso 4. Publicar el dashboard
1. Entra en https://share.streamlit.io y pulsa **Continue with GitHub**.
2. Pulsa **Create app** → **Deploy a public app from GitHub**.
3. Repositorio: `tu-usuario/inversor-fundamental`. Rama: `main`. Archivo principal: `app.py`.
4. En **Advanced settings** elige Python 3.12. Pulsa **Deploy**.
5. Guarda el enlace que te da: es tu dashboard. Si lleva días sin usarse, Streamlit lo "duerme"; pulsa el botón
   para despertarlo (tarda un minuto).

Mientras no se haya ejecutado la actualización, el dashboard muestra empresas **ficticias de demostración** con un
aviso amarillo. Se sustituyen solas por las reales.

## Usar el dashboard
- **Barra lateral:** cambia los pesos de los cinco bloques y filtra por región, país, sector, tamaño, número de analistas…
- **Ranking:** pincha en el título de cualquier columna para reordenar.
- **Ficha de empresa:** ratios, evolución de ingresos, beneficio y caja, y consenso de analistas.
- **Cómo funciona:** explicación del cálculo dentro del propio dashboard.

## Personalizar
- **Más empresas:** edita `universo_extra.csv` en GitHub (lápiz ✏️), una línea por empresa: `ticker,nombre,grupo`.
  El ticker es el de Yahoo Finance (por ejemplo `SPOT`, `SAN.MC`, `SAP.DE`).
- **Pesos y tramos por defecto:** `config.json`.
- **Frecuencia:** en `actualizar.yml`, la línea `cron`. Para diario usa `"0 5 * * *"`.
- **Datos obtenidos:** en la carpeta `data` tienes `ranking.xlsx` (Excel), `errores.txt` (empresas que no se
  pudieron descargar) y `latest.csv`.

## Límites que debes conocer
- Los datos vienen de Yahoo Finance (gratuito, no oficial). Pueden tener errores o huecos, sobre todo en
  empresas pequeñas y fuera de EE. UU. Mira `errores.txt` y la columna *Datos %*.
- Yahoo a veces limita las peticiones desde los servidores de GitHub. Si la ejecución falla por ese motivo,
  vuelve a lanzarla horas después.
- La lista de Europa es la suma de los índices nacionales principales (DAX, CAC 40, FTSE 100, IBEX 35, AEX, SMI,
  FTSE MIB, OMX 30) más `universo_semilla.csv`. No existe una lista gratuita oficial del STOXX 600 completo.
- El consenso de analistas es el de Yahoo (pocos analistas en Europa pequeña). Es un filtro más, no una señal de compra.
- Es una herramienta de cribado, **no una recomendación de inversión**.

## Para desarrolladores
`python -m pytest tests` ejecuta las pruebas sin internet (usa un simulador de Yahoo en `tests/fake_yahoo.py`).
`python tools/make_demo.py` regenera los datos ficticios. `streamlit run app.py` arranca el dashboard en local.
