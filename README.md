# Focus Guard

Sesiones manuales de concentración con Tauri 2, Svelte 5 y un servicio independiente en Rust para Linux con systemd. La interfaz se ejecuta sin privilegios. El servicio limita el control a la cuenta que lo instala y aplica las reglas a todo el equipo.

## Instalación en Linux

Necesitas Node, Rust estable, las dependencias de compilación de Tauri 2 y un archivo /etc/hosts regular. Desde la raíz del proyecto ejecuta como usuario normal:

```bash
npm ci
npm run tauri build -- --no-bundle
linux/install.sh
linux/launcher.sh
```

Si Rust está instalado dentro del proyecto, activa el entorno antes de compilar.

```bash
export RUSTUP_HOME="$PWD/.tools/rustup" CARGO_HOME="$PWD/.tools/cargo" PATH="$PWD/.tools/cargo/bin:$PATH"
```

Para sustituir la [versión anterior](https://github.com/HumbleDev-tech/focus-guard/tree/legacy-python) activa y habilitada, termina sus bloqueos y reemplaza el paso linux/install.sh por los dos comandos siguientes. Se conserva su configuración, sin importar listas ni horarios.

```bash
cargo build --locked --release --manifest-path linux/Cargo.toml
pkexec "$PWD/linux/switch.sh"
```

## Uso y recuperación

Abre Focus Guard, añade dominios en Bloqueos y empieza una sesión desde Inicio. Con la lista vacía solo corre el temporizador. En modo flexible puedes modificar sitios o terminar antes. El servicio rechaza cambios y cancelaciones durante una sesión estricta. La sesión continúa al cerrar la ventana y se recupera al reiniciar.

Se incluyen el dominio y las variantes www, m, mobile, music y app. Añade otros subdominios explícitamente. La caché, conexiones abiertas o resolutores que ignoran hosts pueden evitar el bloqueo. No protege contra un administrador. Los horarios y Android siguen pendientes.

Consulta el servicio con `systemctl status focus-guard-rs`. Si se interrumpe, ejecuta `sudo systemctl restart focus-guard-rs` para reconciliar los bloqueos. Espera al final de la sesión antes de deshabilitarlo. En caso de fallo permanente, detén el servicio y elimina con sudoedit únicamente el bloque entre las líneas BEGIN Focus Guard Rust y END Focus Guard Rust en /etc/hosts, incluidos ambos marcadores.

## Desarrollo y pruebas

El navegador simula el temporizador sin cambiar el sistema. Las pruebas de Rust usan archivos temporales.

```bash
npm run check
npm run build
npx playwright install chromium --only-shell
npm test
cargo test --manifest-path linux/Cargo.toml
```
