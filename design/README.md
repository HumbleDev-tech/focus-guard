# Focus Guard · Propuesta visual

Abre index.html en un navegador. Cambia de tema en la esquina superior derecha. El temporizador es una demostración y los datos son ejemplos. No se modifica el servicio.

Hasta 720 px se usa navegación inferior. En escritorio se usa barra lateral. Los controles tienen 48 px de alto como mínimo. La paleta está en theme.css.

Los SVG de icons proceden de Lucide. Se conserva su licencia. Para la interfaz Svelte se pueden importar desde @lucide/svelte. En brand se incluye el icono actual, una capa frontal para Android sobre fondo #101814 y una silueta de estado. Son originales vectoriales para exportar a los formatos nativos de Android.

Para regenerar las capturas con Playwright ejecuta node previews.mjs desde esta carpeta con las dependencias del proyecto instaladas.

## Vista previa de la versión 2.0.1

En la raíz del proyecto ejecuta `npm run build` y `node design/theme-preview.mjs` con Chromium de Playwright instalado. Abre `design/colores.html` para probar la interfaz actual. El archivo es generado y no se incluye en Git. Las capturas de la paleta y las variantes de pantalla están en previews.
