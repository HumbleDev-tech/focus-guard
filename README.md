# Focus Guard

Prototipo de concentración local con Tauri 2, Svelte 5, Vite y Rust.
La sesión estricta impide cancelar desde la interfaz y editar los dominios hasta el vencimiento.
La lista de sitios es preparatoria. Aún no se filtra tráfico ni se restringen aplicaciones.
Los horarios y la integración nativa de Android están pendientes.

## Desarrollo

Con Node, Rust estable y las dependencias de Tauri para Linux, ejecuta
`npm ci` y `npm run tauri dev`. Para probar solo la interfaz usa `npm run dev`.
El navegador simula las sesiones en almacenamiento local. La aplicación nativa guarda la sesión en un archivo JSON del directorio de datos de la app.

Si Rust se instaló dentro del proyecto, activa el entorno en Bash antes de usar Tauri.

```bash
export RUSTUP_HOME="$PWD/.tools/rustup" CARGO_HOME="$PWD/.tools/cargo" PATH="$PWD/.tools/cargo/bin:$PATH"
```

## Pruebas

```bash
npm run check
npm run build
npx playwright install chromium --only-shell
npm test
cargo test --manifest-path src-tauri/Cargo.toml --lib
```

La implementación anterior de Linux está en [legacy-python](https://github.com/HumbleDev-tech/focus-guard/tree/legacy-python).
