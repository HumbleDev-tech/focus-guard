# Cabo · Responsive Design

From the project root, run `npm run build` and `node design/theme-preview.mjs` with Playwright Chromium installed. Open `design/colores.html` to try the interface without modifying the service. Screenshots are saved in `design/previews`.

The timer and controls sit in two columns starting at 900 px and in short landscape windows. During a session, the timer centers. Navigation floats at the bottom across all sizes. In **Settings**, you can change the appearance, accent color, and language.

The app icon is generated with `npm run tauri icon design/brand/icons.json`. The primary source is `static/icon.svg`. Android assets include background, foreground, and monochrome layers. UI icons come from Lucide and keep their license in `design/icons`.

`index.html` and `previews.mjs` belong to the original historical prototype.
