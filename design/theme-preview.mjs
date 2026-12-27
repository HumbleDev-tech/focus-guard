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
  [2560, 1440, "Cabo", "Dark", "Settings", "ajustes-1440p"],
  [2560, 1440, "Cabo", "Dark", "Home", "cabo-1440p"],
  [960, 760, "Cabo", "Light", "Home", "cabo-claro"],
  [390, 844, "Cabo", "Dark", "Settings", "cabo-paleta"],
  [390, 844, "Cabo", "True Black", "Home", "cabo-oled"],
  [2560, 1440, "Violet", "True Black", "Home", "1440p"],
  [1920, 1080, "Mint", "Dark", "Home", "1080p"],
  [1280, 720, "Violet", "Dark", "Home", "720p"],
  [390, 844, "Violet", "True Black", "Home", "violeta"],
  [390, 844, "Violet", "Dark", "Settings", "paleta"],
  [960, 760, "Blue", "Light", "Home", "azul"],
  [844, 390, "Pink", "Dark", "Home", "horizontal"],
  [320, 640, "Amber", "Dark", "Home", "mini"],
  [390, 844, "Mint", "True Black", "Home", "sesion"],
]) {
  await p.setViewportSize({ width: w, height: h });
  await click("Settings");
  await click(color);
  await click(bg);
  await click(tab);
  if (file === "sesion") await click("Start session");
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
