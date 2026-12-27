import { readFileSync as read, writeFileSync as write } from "node:fs";
import { chromium } from "playwright";
import { pathToFileURL } from "node:url";
const html = read("dist/index.html", "utf8")
  .replace(
    /<script .*?src="(.*?)"><\/script>/,
    (_, url) =>
      '<script type="module">' + read("dist" + url, "utf8") + "</script>",
  )
  .replace(
    /<link rel="stylesheet".*?href="(.*?)">/,
    (_, url) => "<style>" + read("dist" + url, "utf8") + "</style>",
  )
  .replaceAll("/icon.svg", "brand/launcher.svg");
write("design/colores.html", html);
const b = await chromium.launch(),
  p = await b.newPage();
p.setDefaultTimeout(2000);
await p.goto(pathToFileURL(process.cwd() + "/design/colores.html").href);
const click = (name) => p.getByRole("button", { name, exact: true }).click();
for (const [w, h, color, bg, tab, file] of [
  [2560, 1440, "Cabo", "Oscuro", "Ajustes", "ajustes-1440p"],
  [2560, 1440, "Cabo", "Oscuro", "Inicio", "cabo-1440p"],
  [960, 760, "Cabo", "Claro", "Inicio", "cabo-claro"],
  [390, 844, "Cabo", "Oscuro", "Ajustes", "cabo-paleta"],
  [390, 844, "Cabo", "True Black", "Inicio", "cabo-oled"],
  [2560, 1440, "Violeta", "True Black", "Inicio", "1440p"],
  [1920, 1080, "Menta", "Oscuro", "Inicio", "1080p"],
  [1280, 720, "Violeta", "Oscuro", "Inicio", "720p"],
  [390, 844, "Violeta", "True Black", "Inicio", "violeta"],
  [390, 844, "Violeta", "Oscuro", "Ajustes", "paleta"],
  [960, 760, "Azul", "Claro", "Inicio", "azul"],
  [844, 390, "Rosa", "Oscuro", "Inicio", "horizontal"],
  [320, 640, "Ámbar", "Oscuro", "Inicio", "mini"],
  [390, 844, "Menta", "True Black", "Inicio", "sesion"],
]) {
  await p.setViewportSize({ width: w, height: h });
  await click("Ajustes");
  await click(color);
  await click(bg);
  await click(tab);
  if (file === "sesion") await click("Iniciar sesión");
  console.log(
    file,
    await p.evaluate(() => [
      document.body.scrollWidth,
      document.body.scrollHeight,
    ]),
  );
  await p.screenshot({
    path: "design/previews/" + file + ".png",
    fullPage: true,
  });
}
await b.close();
