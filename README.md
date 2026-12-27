# Focus Guard

<img src="static/icon.svg" alt="Faro de Cabo" width="84">

Sesiones manuales y programadas de concentración con Tauri 2, Svelte 5 y un servicio independiente en Rust para Linux con systemd. La interfaz se ejecuta sin privilegios. El servicio limita el control a la cuenta que lo instala y aplica las reglas a todo el equipo.

## Apariencia

En **Ajustes → Color de acento** puedes elegir **Cabo** o usar Marino, Marfil, Teja y Verde mar por separado. La paleta se adapta al modo claro u oscuro y conserva el negro puro en True Black. Si actualizas, tu elección anterior se mantiene.

[Ver Cabo en pantalla ancha](design/previews/cabo-1440p.png) · [Modo claro](design/previews/cabo-claro.png) · [True Black](design/previews/cabo-oled.png)

## Instalación en Arch Linux y CachyOS x86_64

Descarga el [instalador de la última versión](https://github.com/HumbleDev-tech/focus-guard/releases/latest/download/install-arch.sh), revísalo y ejecuta desde la carpeta de descarga como usuario de escritorio.

```bash
bash install-arch.sh
```

Requiere permisos administrativos. Registra la clave de firma en el llavero de pacman, añade el repositorio focusguard al final de /etc/pacman.conf e instala la aplicación y el servicio. La huella de la clave es `74CD 22F9 B3C0 F443 2844 B544 9B84 747E 93C4 A56A`. La confianza de pacman en la clave es global. Verifica la huella por un canal independiente antes de instalar.

Las actualizaciones se aplican con el gestor de actualizaciones habitual o mediante `sudo pacman -Syu`. Sal desde la bandeja y abre la interfaz de nuevo para cargar el nuevo ejecutable. No se programan actualizaciones desatendidas. Para desinstalar ejecuta `sudo pacman -R focus-guard`. Para retirar también el repositorio elimina su sección de /etc/pacman.conf y ejecuta `sudo pacman-key --delete 74CD22F9B3C0F4432844B5449B84747E93C4A56A`.

En la versión Python termina los bloqueos antes de migrar. No se importan sus reglas. Si instalaste el lanzador de desarrollo, retíralo de ~/.local/share/applications antes de abrir la nueva versión.

## Publicación de Arch

Desde Arch x86_64 con base-devel, las herramientas de compilación, GnuPG y GitHub CLI, actualiza la versión en package.json, los archivos de Tauri y PKGBUILD. Usa `packaging/arch/build.sh` para construir y firmar con la clave local del mantenedor. Prueba el paquete, sube el commit a main y ejecuta `packaging/arch/publish.sh`. Cada nueva release marcada como latest debe incluir el paquete y las bases firmadas. Para Android usa versiones separadas sin marcar como latest. Conserva una copia privada cifrada de la clave fuera del repositorio.

## Compilación manual en Linux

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

Se incluyen el dominio y las variantes www, m, mobile, music y app. Añade otros subdominios explícitamente. La caché, conexiones abiertas o resolutores que ignoran hosts pueden evitar el bloqueo. No protege contra un administrador. Android sigue pendiente.

Consulta el servicio con `systemctl status focus-guard-rs`. Si se interrumpe, ejecuta `sudo systemctl restart focus-guard-rs` para reconciliar los bloqueos. Espera al final de la sesión antes de deshabilitarlo. En caso de fallo permanente, detén el servicio y elimina con sudoedit únicamente el bloque entre las líneas BEGIN Focus Guard Rust y END Focus Guard Rust en /etc/hosts, incluidos ambos marcadores.

## Horario y bandeja en Linux

En Horarios puedes guardar una franja semanal, elegir días de inicio y terminar al día siguiente. Se usa la hora local. Al guardar se copia la lista de sitios actual. Vuelve a guardar el horario para actualizar esa copia. Si la franja ya empezó, la sesión puede comenzar de inmediato. No se sustituye una sesión en curso. Al terminar, se aplica el tiempo restante de la franja si corresponde. Una sesión flexible cancelada no se repite dentro de la misma franja.

El servicio ejecuta el horario aunque la interfaz esté cerrada. En KDE, cerrar la ventana deja la aplicación en la bandeja. Para recibir avisos instala notify-send (libnotify), deja abierta la aplicación o su icono y activa los avisos en Ajustes. Salir desde la bandeja detiene los avisos. Para compilar con bandeja se necesita la biblioteca de desarrollo de Ayatana AppIndicator.

## Desarrollo y pruebas

El navegador simula el temporizador sin cambiar el sistema. Las pruebas de Rust usan archivos temporales.

```bash
npm run check
npm run build
npx playwright install chromium --only-shell
npm test
cargo test --manifest-path linux/Cargo.toml
```

## Bloqueos indefinidos desde la versión 2.1

En **Bloqueos → Siempre → Añadir sitio** busca entre 36 dominios o escribe uno nuevo. Cada selección se aplica inmediatamente en todo el equipo y se guarda en `/var/lib/focus-guard-rs/permanent.json`. No hay sitios seleccionados por defecto. El servicio de systemd vuelve a aplicar la lista durante el arranque sin necesidad de iniciar sesión en el escritorio. Quita un dominio de la lista para cancelar su bloqueo indefinido.

La lista **Por sesión** se mantiene separada. Si un dominio aparece en ambas listas, el bloqueo continúa mientras cualquiera de ellas lo requiera. Una sesión estricta deshabilita la edición de las dos listas hasta que termine. Los horarios solo copian los sitios de la lista por sesión. El catálogo y los dominios personalizados funcionan sin consultas a servicios externos.
