# Focus Guard · Diseño adaptable

Desde la raíz del proyecto ejecuta `npm run build` y `node design/theme-preview.mjs` con Chromium de Playwright instalado. Abre `design/colores.html` para probar la interfaz sin modificar el servicio. Las capturas se guardan en previews.

El temporizador y los controles se distribuyen en dos columnas a partir de 900 px y en ventanas horizontales de poca altura. Durante una sesión, el reloj se centra. La navegación flota abajo en todos los tamaños. En Ajustes puedes cambiar la apariencia y el acento.

El icono se genera con `npm run tauri icon design/brand/icons.json`. La fuente principal es static/icon.svg. Los recursos Android incluyen fondo, capa frontal y silueta monocromática. Los iconos de interfaz son de Lucide y conservan su licencia en icons.

index.html y previews.mjs corresponden al primer prototipo histórico.
