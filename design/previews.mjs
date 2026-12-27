import { chromium } from "playwright";
import { pathToFileURL } from "node:url";
const browser = await chromium.launch();
const p = await browser.newPage();
await p.goto(pathToFileURL(process.cwd() + "/index.html").href);
for (const [width, height, theme, tab, name] of [
  [1060, 780, 0, 0, "linux"],
  [390, 844, 1, 0, "amoled"],
  [390, 844, 2, 1, "bloqueos"],
  [390, 844, 0, 2, "horarios"],
  [390, 844, 1, 3, "ajustes"],
  [320, 640, 1, 0, "compacto"],
]) {
  await p.setViewportSize({ width, height });
  await p.evaluate("theme=" + theme + ";tab=" + tab + ";render()");
  console.log(
    name,
    await p.evaluate(() => [
      document.body.scrollWidth,
      document.body.scrollHeight,
      document.querySelectorAll("button svg").length,
    ]),
  );
  await p.screenshot({ path: "previews/" + name + ".png", fullPage: true });
}
await p.setViewportSize({ width: 960, height: 610 });
await p.evaluate(
  `document.body.innerHTML='<section><header>Focus Guard · Identidad visual</header><div class="row" style="justify-content:start;gap:40px">'+['launcher','foreground','status'].map((n,i)=>'<div style="text-align:center"><img style="background:#101814;border-radius:24px" width="86" src="brand/'+n+'.svg"><p>'+['Aplicación','Capa Android','Estado'][i]+'</p></div>').join('')+'</div><div style="display:grid;grid-template-columns:repeat(6,1fr);gap:28px;padding-top:28px">'+Object.entries(icons).map(([name,svg])=>'<div style="text-align:center;color:var(--mint)">'+svg+'<br><span>'+name+'</span></div>').join('')+'</div></section>'`,
);
await p.screenshot({ path: "previews/iconos.png", fullPage: true });
await p.setViewportSize({ width: 1220, height: 924 });
await p.setContent(
  '<body style="margin:0;background:#26302c;display:flex;justify-content:space-evenly;align-items:center;height:100vh">' +
    ["amoled", "bloqueos", "horarios"]
      .map(
        (n) =>
          '<img width="366" style="border-radius:30px" src="' +
          pathToFileURL(process.cwd() + "/previews/" + n + ".png").href +
          '">',
      )
      .join(""),
);
await p.screenshot({ path: "previews/android.png" });
await browser.close();
