# DocScan AI

Aplicación de escritorio (Python 3.12+, PySide6, OpenCV) que convierte
fotografías de documentos tomadas con un teléfono en documentos que
parecen escaneados profesionalmente, mediante **procesamiento por lotes**
de carpetas completas (cientos o miles de imágenes), sin intervención
manual imagen por imagen.

## Estado del proyecto

Todos los módulos planeados están completos y probados de extremo a extremo:

- [x] **Módulo 1** — Estructura base, `config/` (configuración tipada con
      persistencia JSON) y `utils/logger.py` (logging de app + registro
      CSV de resultados por imagen).
- [x] **Módulo 2** — Pipeline de procesamiento (`processing/`): detección
      de documento, corrección de perspectiva, recorte, eliminación de
      fondo, enderezado, reducción de ruido, corrección de sombras/brillo,
      contraste, nitidez.
- [x] **Módulo 3** — Motor de procesamiento por lotes: recorrido de
      carpetas, ejecución en segundo plano (`threading`), progreso,
      tiempo restante estimado, manejo de errores sin detener el lote.
- [x] **Módulo 4** — Interfaz gráfica (PySide6): carpetas, checkboxes de
      opciones, sliders de ajuste, botones Analizar/Procesar/Cancelar,
      barra de progreso, vista previa antes/después en vivo.
- [x] **Módulo 5** — Integración final (`app.py`), manejo global de
      errores, ícono, menú, script de arranque para Linux Mint.

## Estructura

```
docscan_ai/
├── app.py                # Orquestador: arranque de Qt, icono, manejo de errores
├── main.py               # Punto de entrada (python3 main.py)
├── run.sh                # Script de conveniencia para Linux/Mint (crea venv, instala, corre)
├── requirements.txt
├── config/
│   ├── settings.py        # ProcessingConfig, AppPaths, carga/guardado JSON
│   └── user_config.json   # Generado al usar la app (no versionar)
├── utils/
│   └── logger.py           # setup_logger, ProcessingLogger (CSV por lote)
├── processing/
│   ├── io_utils.py         # Lectura segura (EXIF, rutas con tildes/ñ) y escritura
│   ├── document_detector.py# Detección de los 4 bordes del documento
│   ├── perspective.py      # Corrección de perspectiva y recorte de bordes
│   ├── rotation.py         # Enderezado (deskew) de inclinación residual
│   ├── background.py       # Eliminación de fondo alrededor del documento
│   ├── enhancement.py      # Sombras, brillo, contraste, ruido, nitidez, B/N
│   ├── pipeline.py         # DocumentProcessor: orquesta todos los pasos
│   ├── batch_processor.py  # BatchProcessor: recorrido de carpetas + hilo en segundo plano
│   └── exceptions.py
├── gui/
│   ├── main_window.py       # Ventana principal
│   ├── worker.py            # Adaptador BatchProcessor -> señales Qt
│   ├── widgets.py           # StatCard (tarjetas de estadísticas)
│   ├── styles.py            # Tema visual (QSS)
│   └── image_utils.py       # NumPy/OpenCV -> QPixmap
├── assets/
│   └── icon.png (+ variantes de tamaño)
├── logs/                    # app.log + un CSV por cada lote procesado
└── output/                  # Carpeta de salida por defecto sugerida
```

## Instalación y ejecución (Linux Mint / Ubuntu / Debian)

Opción rápida:

```bash
./run.sh
```

Manual:

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python3 main.py
```

> **Nota:** se usa `opencv-python-headless` (no `opencv-python`) a propósito,
> porque la variante normal incluye sus propios plugins de Qt que entran
> en conflicto con PySide6 y pueden impedir que la interfaz arranque.

## Uso

1. **Carpetas** → selecciona la carpeta de origen (fotos) y la de destino.
2. **Opciones de procesamiento** → activa/desactiva los pasos que necesites.
3. **Ajustes** → nitidez, reducción de ruido, contraste, brillo (0-100) y
   formato de salida (JPG/PNG/TIFF).
4. **Analizar carpeta** → cuenta cuántas imágenes son compatibles.
5. **Procesar** → corre el lote en segundo plano; puedes seguir usando la
   ventana mientras procesa. **Cancelar** detiene el lote de forma segura.
6. Al terminar, verás un resumen y la ruta al registro CSV detallado en `logs/`.

Las preferencias (checkboxes, sliders, formato) se guardan automáticamente
en `config/user_config.json` y se recuerdan la próxima vez que abras la app.

## Rendimiento

Optimizado para equipos modestos (probado con hardware de referencia tipo
Ryzen 3 3250U + Vega integrada + 8 GB RAM): las imágenes se procesan **una
por una**, nunca se cargan todas en memoria a la vez.

## Extensibilidad (mejoras futuras previstas en la arquitectura)

- OCR y exportación a PDF con texto seleccionable.
- Super resolución (Real-ESRGAN) como paso opcional del pipeline.
- Detección de múltiples documentos por foto.
- Modo escáner profesional / interfaz multilenguaje / aceleración por GPU.

Gracias a que cada paso del pipeline (`processing/`) es una función
independiente y `ProcessingConfig` es fácilmente extensible, añadir
cualquiera de estos pasos no debería requerir tocar la GUI ni el motor
de lotes.

## Solución de problemas

- **La ventana no arranca / error de plugin de Qt**: asegúrate de tener
  `opencv-python-headless` instalado (no `opencv-python`), y que tu
  sistema tenga las librerías gráficas básicas de X11 (vienen instaladas
  por defecto en Linux Mint con entorno de escritorio).
- **Una imagen específica no se detecta bien**: el documento debe ocupar
  una porción significativa de la foto y tener sus 4 bordes visibles; si
  no se detecta, la app usa la foto completa en vez de fallar.
# docscan
